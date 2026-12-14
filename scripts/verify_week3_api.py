"""Exercise Week 3 REST and WebSocket routes with the real trained checkpoint."""
import argparse
import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
from fastapi.testclient import TestClient
from ml.inference.predictor import LanePredictor
from backend.app.main import create_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--frame", default="reports/week2/examples/strong_04.jpg")
    args = parser.parse_args()
    predictor = LanePredictor(args.checkpoint)
    app = create_app(predictor=predictor, settings={"storage_dir": Path("storage/week3_api_smoke"),
                                                    "checkpoint": Path(args.checkpoint)})
    image = cv2.imread(args.frame)
    if image is None:
        raise ValueError(f"cannot read integration frame: {args.frame}")
    ok, encoded = cv2.imencode(".jpg", image)
    if not ok:
        raise OSError("could not encode WebSocket frame")
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200, health.text
        with client.websocket_connect("/ws/live") as socket:
            socket.send_json({"type": "frame", "seq": 1,
                "timestamp_ms": int(time.time() * 1000),
                "image_b64": base64.b64encode(encoded).decode("ascii")})
            live_result = socket.receive_json()
        assert live_result["type"] == "result", live_result
        with Path(args.video).open("rb") as stream:
            queued = client.post("/api/videos/analyze",
                files={"file": (Path(args.video).name, stream, "video/mp4")})
        assert queued.status_code == 202, queued.text
        session_id = queued.json()["session_id"]
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            status = client.get(f"/api/sessions/{session_id}").json()
            if status["status"] in ("completed", "failed"):
                break
            time.sleep(.1)
        assert status["status"] == "completed", status
        report = client.get(f"/api/sessions/{session_id}/report").json()
        csv_response = client.get(f"/api/sessions/{session_id}/report.csv")
        video_response = client.get(f"/api/sessions/{session_id}/video")
        assert csv_response.status_code == video_response.status_code == 200
        print(json.dumps({"health": health.json(), "live_result": {
            "status": live_result["status"], "offset": live_result["normalized_offset"],
            "confidence": live_result["confidence"], "latency_ms": live_result["latency_ms"]},
            "video_report": report, "csv_header": csv_response.text.splitlines()[0],
            "annotated_video_bytes": len(video_response.content)}, indent=2))


if __name__ == "__main__":
    main()
