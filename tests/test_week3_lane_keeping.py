import asyncio
import base64
import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.websockets import WebSocketDisconnect

from backend.app.main import _receive_file_part, _validate_video_frame_dimensions, create_app
from ml.lane_keeping.events import BreachEvents
from ml.lane_keeping.geometry import estimate_lane
from ml.lane_keeping.pipeline import LaneKeepingPipeline
from ml.lane_keeping.state import LaneState
from ml.lane_keeping.temporal import OffsetSmoother


def lane(x):
    return [[x, 100], [x, 200], [x, 300]]


def test_geometry_positive_offset_means_vehicle_right_of_lane_center():
    geometry = estimate_lane([lane(100), lane(280)], [.9, .8], 400, 400)
    assert geometry["lane_center_x"] == 190
    assert geometry["normalized_offset"] == pytest.approx(10 / 90)


def test_geometry_rejects_missing_low_confidence_or_non_bracketing_pairs():
    assert estimate_lane([], [], 400, 400) is None
    assert estimate_lane([lane(100), lane(280)], [.2, .9], 400, 400) is None
    assert estimate_lane([lane(230), lane(350)], [.9, .9], 400, 400) is None


def test_geometry_rejects_implausible_lane_width():
    assert estimate_lane([lane(170), lane(210)], [.9, .9], 400, 400) is None


def test_smoother_ema_and_missing_data_reset():
    smoother = OffsetSmoother(time_constant_sec=.2)
    assert smoother.update(.5, 0) == .5
    assert 0 < smoother.update(0, .2) < .5
    assert smoother.update(None, .3) is None
    assert smoother.update(-.2, .4) == -.2


def test_smoother_resets_after_long_gap():
    smoother = OffsetSmoother()
    smoother.update(.5, 0)
    assert smoother.update(-.5, 1) == -.5


def test_smoother_does_not_hold_stale_value_on_nonmonotonic_timestamps():
    smoother = OffsetSmoother()
    smoother.update(.5, 2)
    assert smoother.update(-.5, 1) == -.5


def test_state_hysteresis_and_unavailable():
    state = LaneState()
    assert state.update(.70) == "BREACH_RIGHT"
    assert state.update(.60) == "BREACH_RIGHT"
    assert state.update(.54) == "DRIFTING_RIGHT"
    assert state.update(None) == "UNAVAILABLE"


def test_event_grouping_and_close_on_unavailable():
    events = BreachEvents()
    events.update("BREACH_LEFT", -.7, 10, 1.0)
    events.update("BREACH_LEFT", -.9, 11, 1.1)
    events.update("UNAVAILABLE", None, 12, 1.2)
    assert len(events.snapshot()) == 1
    assert events.snapshot()[0]["start_frame"] == 10
    assert events.snapshot()[0]["end_frame"] == 11
    assert events.snapshot()[0]["peak_offset"] == -.9


def test_invalid_video_frame_rejected():
    pipeline = LaneKeepingPipeline(object())
    with pytest.raises(ValueError):
        pipeline.process(None)


class FakePredictor:
    def predict_with_confidence(self, image):
        # Lane center is left of the image center, so offset must be positive.
        return [lane(100), lane(280)], [.9, .9], 4.0


def test_pipeline_forward_shapes_overlay_and_state():
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    result = LaneKeepingPipeline(FakePredictor()).process(image, 0)
    assert result["annotated"].shape == image.shape
    assert result["normalized_offset"] == pytest.approx(1 / 9)
    assert result["status"] == "MAINTAINING"
    assert result["latency_ms"] == 4.0


def test_video_overlay_uses_lane_state_and_uncertainty_colours():
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    safe = LaneKeepingPipeline(FakePredictor()).process(image, 0)
    assert tuple(safe["annotated"][300, 100]) == (45, 190, 95)

    class OffLanePredictor:
        def predict_with_confidence(self, frame):
            return [lane(50), lane(230)], [.9, .9], 4.0

    breach = LaneKeepingPipeline(OffLanePredictor()).process(image, 0)
    assert breach["status"] == "BREACH_RIGHT"
    assert tuple(breach["annotated"][300, 50]) == (0, 0, 235)

    class PartialPredictor:
        def predict_with_confidence(self, frame):
            return [lane(100)], [.9], 4.0

    uncertain = LaneKeepingPipeline(PartialPredictor()).process(image, 0)
    assert uncertain["normalized_offset"] is None
    assert tuple(uncertain["annotated"][300, 100]) == (0, 190, 245)


def test_app_routes_include_upload_websocket_and_csv_report():
    app = create_app(predictor=FakePredictor())
    paths = {route.path for route in app.routes}
    assert "/ws/live" in paths
    assert "/api/videos/analyze" in paths
    assert "/api/sessions/{session_id}/report.csv" in paths


@pytest.mark.parametrize("width,height", [(3160, 2180), (3840, 2160), (4096, 3072)])
def test_video_analysis_accepts_high_resolution_frames(width, height):
    # The video pipeline resizes frames inside the predictor, so these source sizes
    # do not need an artificial resolution ceiling.
    assert _validate_video_frame_dimensions(width, height) == (width, height)


def test_video_analysis_rejects_invalid_frame_dimensions():
    with pytest.raises(ValueError, match="invalid frame dimensions"):
        _validate_video_frame_dimensions(0, 2180)


def test_live_websocket_runs_real_pipeline_and_returns_result():
    app = create_app(predictor=FakePredictor())
    route = next(route for route in app.routes if getattr(route, "path", None) == "/ws/live")
    ok, jpg = cv2.imencode(".jpg", np.zeros((400, 400, 3), dtype=np.uint8))
    assert ok

    class Socket:
        def __init__(self):
            self.packets = [{"type": "frame", "seq": 7, "image_b64": base64.b64encode(jpg).decode()}]
            self.sent = []
        async def accept(self):
            pass
        async def receive_json(self):
            if self.packets:
                return self.packets.pop()
            raise WebSocketDisconnect(code=1000)
        async def send_json(self, value):
            self.sent.append(value)
        async def close(self, **kwargs):
            pass

    socket = Socket()
    asyncio.run(route.endpoint(socket))
    assert socket.sent[0]["type"] == "result"
    assert socket.sent[0]["seq"] == 7
    assert socket.sent[0]["status"] == "MAINTAINING"
    assert socket.sent[0]["normalized_offset"] == pytest.approx(1 / 9)


def test_multipart_upload_streams_file_to_disk(tmp_path):
    boundary = b"demo-boundary"
    payload = (b"--" + boundary + b"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"drive.mp4\"\r\n"
               b"Content-Type: video/mp4\r\n\r\nabc123\r\n--" + boundary + b"--\r\n")
    messages = [{"type": "http.request", "body": payload, "more_body": False}]

    async def receive():
        return messages.pop(0)

    scope = {"type": "http", "method": "POST", "path": "/upload", "headers": [
        (b"content-type", b"multipart/form-data; boundary=demo-boundary")], "query_string": b""}
    request = Request(scope, receive)
    file_path, filename = asyncio.run(_receive_file_part(request, tmp_path, 20))
    assert filename == "drive.mp4"
    assert file_path.read_bytes() == b"abc123"


def test_multipart_upload_enforces_size_while_streaming(tmp_path):
    boundary = b"b"
    payload = (b"--b\r\nContent-Disposition: form-data; name=\"file\"; filename=\"x.mp4\"\r\n\r\n"
               + b"x" * 128 + b"\r\n--b--\r\n")
    messages = [{"type": "http.request", "body": payload, "more_body": False}]

    async def receive():
        return messages.pop(0)

    scope = {"type": "http", "method": "POST", "path": "/upload", "headers": [
        (b"content-type", b"multipart/form-data; boundary=b")], "query_string": b""}
    with pytest.raises(Exception) as err:
        asyncio.run(_receive_file_part(Request(scope, receive), tmp_path, 10))
    assert getattr(err.value, "status_code", None) == 413


def test_http_image_video_json_csv_and_video_endpoints(tmp_path):
    app = create_app(predictor=FakePredictor(), settings={"storage_dir": tmp_path, "max_upload_mb": 2})
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    ok, jpg = cv2.imencode(".jpg", image)
    assert ok
    video_path = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (400, 400))
    assert writer.isOpened()
    for _ in range(3):
        writer.write(image)
    writer.release()

    with TestClient(app) as client:
        image_response = client.post("/api/infer/image", files={"file": ("frame.jpg", jpg.tobytes(), "image/jpeg")})
        assert image_response.status_code == 200
        assert image_response.json()["status"] == "MAINTAINING"
        with video_path.open("rb") as video:
            queued = client.post("/api/videos/analyze", files={"file": ("drive.mp4", video, "video/mp4")})
        assert queued.status_code == 202
        session_id = queued.json()["session_id"]
        for _ in range(100):
            status = client.get(f"/api/sessions/{session_id}").json()
            if status["status"] in ("completed", "failed"):
                break
            time.sleep(.05)
        assert status["status"] == "completed", status
        report_response = client.get(f"/api/sessions/{session_id}/report")
        assert report_response.status_code == 200
        report = report_response.json()
        assert report["original_video_url"] == f"/api/sessions/{session_id}/original-video"
        assert report["frame_analysis_url"] == f"/api/sessions/{session_id}/frames"
        frame_response = client.get(f"/api/sessions/{session_id}/frames?start_frame=0&limit=10")
        assert frame_response.status_code == 200
        assert len(frame_response.json()["frames"]) == 3
        assert frame_response.json()["frames"][0]["left_lane"]
        assert frame_response.json()["frames"][0]["timestamp_sec"] == 0
        original_response = client.get(f"/api/sessions/{session_id}/original-video")
        assert original_response.status_code == 200
        assert original_response.headers["content-type"].startswith("video/mp4")
        assert original_response.content == video_path.read_bytes()
        csv_response = client.get(f"/api/sessions/{session_id}/report.csv")
        assert csv_response.status_code == 200
        assert "event_id,direction" in csv_response.text
        video_response = client.get(f"/api/sessions/{session_id}/video")
        assert video_response.status_code == 200
        assert video_response.headers["content-type"].startswith("video/mp4")
        assert video_response.headers["content-disposition"].startswith("inline;")
        assert len(video_response.content) > 0
        range_response = client.get(
            f"/api/sessions/{session_id}/video", headers={"Range": "bytes=0-15"}
        )
        assert range_response.status_code == 206
        assert range_response.headers["content-range"].startswith("bytes 0-15/")


def test_websocket_endpoint_handles_frame_packet():
    app = create_app(predictor=FakePredictor())
    ok, jpg = cv2.imencode(".jpg", np.zeros((400, 400, 3), dtype=np.uint8))
    assert ok
    with TestClient(app) as client:
        with client.websocket_connect("/ws/live") as ws:
            ws.send_json({"type": "frame", "seq": 9, "image_b64": base64.b64encode(jpg).decode()})
            result = ws.receive_json()
            assert result["type"] == "result"
            assert result["seq"] == 9
            assert result["status"] == "MAINTAINING"
