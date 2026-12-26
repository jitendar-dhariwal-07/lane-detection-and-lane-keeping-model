"""Tests for resolution-independent video processing, aspect ratios, formats, and overlays."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.video_utils import probe_video_metadata
from ml.datasets.row_anchor import ROW_ANCHORS
from ml.inference.predictor import LanePredictor
from ml.lane_keeping.pipeline import LaneKeepingPipeline


class _DummyModel:
    def __init__(self, num_grid: int = 100, num_lanes: int = 4):
        self.num_grid = num_grid
        self.num_lanes = num_lanes

    def __call__(self, x):
        import torch

        b = x.shape[0]
        rows = len(ROW_ANCHORS)
        loc = torch.zeros((b, self.num_grid, rows, self.num_lanes), device=x.device)
        exist = torch.zeros((b, 2, rows, self.num_lanes), device=x.device)
        exist[:, 0, :, :] = 10.0
        # Put lane 1 at 30% width, lane 2 at 70% width
        loc[:, int(self.num_grid * 0.30), :, 1] = 10.0
        loc[:, int(self.num_grid * 0.70), :, 2] = 10.0
        exist[:, 0, :, 1] = -10.0
        exist[:, 0, :, 2] = -10.0
        exist[:, 1, :, 1] = 10.0
        exist[:, 1, :, 2] = 10.0
        return {"loc_row": loc, "exist_row": exist}


def _make_predictor(monkeypatch, tmp_path: Path, *, mode: str = "in_lane") -> LanePredictor:
    import ml.inference.predictor as pred_mod

    dummy = _DummyModel()
    meta = {"config": {"input_width": 800, "input_height": 288, "num_grid": 100, "num_lanes": 4}}
    monkeypatch.setattr(pred_mod, "load_checkpoint", lambda *_a, **_kw: (dummy, meta))
    ckpt = tmp_path / "dummy.pt"
    ckpt.write_bytes(b"ok")
    predictor = LanePredictor(ckpt, device="cpu")
    if mode == "unavailable":
        predictor.predict_with_confidence = lambda img: ([], [], 1.0)
    elif mode == "breach":
        def _breach_pred(img):
            h, w = img.shape[:2]
            # Bracket center (0.50*w) with mid=0.70*w, width=0.50*w -> normalized_offset = -0.80 -> BREACH_LEFT
            left = [[int(w * 0.45), int(h * r)] for r in (0.5, 0.75, 0.9)]
            right = [[int(w * 0.95), int(h * r)] for r in (0.5, 0.75, 0.9)]
            return [left, right], [0.95, 0.95], 1.0
        predictor.predict_with_confidence = _breach_pred
    return predictor


def _write_synthetic_video(path: Path, width: int, height: int, fps: float = 24.0, frames: int = 4) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    assert writer.isOpened(), f"failed to open writer for {path}"
    try:
        for i in range(frames):
            frame = np.full((height, width, 3), 40, dtype=np.uint8)
            cv2.line(frame, (int(width * 0.3), height), (int(width * 0.4), int(height * 0.4)), (220, 220, 220), 3)
            cv2.line(frame, (int(width * 0.7), height), (int(width * 0.6), int(height * 0.4)), (220, 220, 220), 3)
            cv2.putText(frame, f"F{i}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
            writer.write(frame)
    finally:
        writer.release()


@pytest.mark.parametrize(
    "width,height",
    [
        (640, 480),     # 4:3
        (1280, 720),    # 16:9 HD
        (1920, 1080),   # 16:9 Full HD
        (2560, 1440),   # 16:9 2K
        (3840, 2160),   # 16:9 4K
        (720, 1280),    # 9:16 Portrait
        (720, 720),     # 1:1 Square
        (1680, 720),    # 21:9 Ultrawide
    ],
)
def test_predictor_resolution_and_coordinate_mapping(monkeypatch, tmp_path: Path, width: int, height: int):
    predictor = _make_predictor(monkeypatch, tmp_path)
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    tensor, meta = predictor.preprocess(frame)
    assert tuple(tensor.shape) == (1, 3, 288, 800)
    assert meta[0] == width and meta[1] == height

    lanes, confidences, _ = predictor.predict_with_confidence(frame)
    assert len(lanes) == 2
    assert all(c > 0.9 for c in confidences)
    for lane in lanes:
        for px, py in lane:
            if px >= 0:
                assert 0 <= px < width
                assert 0 <= py < height


def test_end_to_end_portrait_and_landscape_upload(monkeypatch, tmp_path: Path):
    predictor = _make_predictor(monkeypatch, tmp_path)
    app = create_app(predictor=predictor, settings={"storage_dir": tmp_path / "storage"})

    with TestClient(app) as client:
        for name, w, h, fps in [("portrait.mp4", 720, 1280, 24.0), ("square.mp4", 480, 480, 15.0)]:
            src = tmp_path / name
            _write_synthetic_video(src, w, h, fps=fps, frames=4)
            with src.open("rb") as fh:
                resp = client.post("/api/videos/analyze", files={"file": (name, fh, "video/mp4")})
            assert resp.status_code == 202, resp.text
            session_id = resp.json()["session_id"]

            for _ in range(100):
                st = client.get(f"/api/sessions/{session_id}").json()
                if st["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)
            assert st["status"] == "completed", st
            report = client.get(f"/api/sessions/{session_id}/report").json()
            assert report["video_metadata"]["width"] == w
            assert report["video_metadata"]["height"] == h
            assert report["original_video_url"] == f"/api/sessions/{session_id}/original"

            vid = client.get(f"/api/sessions/{session_id}/video")
            assert vid.status_code == 200
            out_file = tmp_path / f"out_{name}"
            out_file.write_bytes(vid.content)
            out_meta = probe_video_metadata(out_file)
            assert out_meta.width == w
            assert out_meta.height == h

            orig = client.get(f"/api/sessions/{session_id}/original")
            assert orig.status_code == 200


@pytest.mark.parametrize("ext", [".mp4", ".avi", ".mov", ".mkv", ".webm"])
def test_supported_container_formats_via_ffmpeg(monkeypatch, tmp_path: Path, ext: str):
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    base_mp4 = tmp_path / "base.mp4"
    _write_synthetic_video(base_mp4, 640, 360, fps=20.0, frames=4)
    target = tmp_path / f"sample{ext}"
    if ext == ".webm":
        cmd = [ffmpeg_exe, "-y", "-i", str(base_mp4), "-c:v", "libvpx", "-b:v", "400k", str(target)]
    else:
        cmd = [ffmpeg_exe, "-y", "-i", str(base_mp4), "-c:v", "libx264", str(target)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.returncode == 0, proc.stderr.decode(errors="ignore")

    predictor = _make_predictor(monkeypatch, tmp_path)
    app = create_app(predictor=predictor, settings={"storage_dir": tmp_path / "storage"})
    with TestClient(app) as client:
        with target.open("rb") as fh:
            resp = client.post("/api/videos/analyze", files={"file": (target.name, fh, "application/octet-stream")})
        assert resp.status_code == 202, resp.text
        session_id = resp.json()["session_id"]
        for _ in range(100):
            st = client.get(f"/api/sessions/{session_id}").json()
            if st["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)
        assert st["status"] == "completed", st


def test_corrupted_video_rejected_and_cleaned_up(monkeypatch, tmp_path: Path):
    predictor = _make_predictor(monkeypatch, tmp_path)
    storage = tmp_path / "storage"
    app = create_app(predictor=predictor, settings={"storage_dir": storage})
    with TestClient(app) as client:
        resp = client.post(
            "/api/videos/analyze",
            files={"file": ("corrupt.mp4", b"not a real video stream 1234567890", "video/mp4")},
        )
        assert resp.status_code == 400
    # Ensure failed upload folder was cleaned up
    assert list(storage.glob("sess_*")) == []


def test_green_red_and_uncertain_overlay_colors(monkeypatch, tmp_path: Path):
    img = np.zeros((360, 640, 3), dtype=np.uint8)

    in_lane_pipe = LaneKeepingPipeline(_make_predictor(monkeypatch, tmp_path, mode="in_lane"))
    res_green = in_lane_pipe.process(img, 0.0)
    assert res_green["status"] == "MAINTAINING"
    # Green channel should dominate in the banner/fill
    assert res_green["annotated"][:, :, 1].sum() > res_green["annotated"][:, :, 2].sum()

    breach_pipe = LaneKeepingPipeline(_make_predictor(monkeypatch, tmp_path, mode="breach"))
    initial = breach_pipe.process(img, 0.0)
    assert initial["status"] == "DRIFTING_LEFT"
    res_red = breach_pipe.process(img, 0.4)
    assert res_red["status"] == "BREACH_LEFT"
    # Red channel should dominate in BGR (index 2)
    assert res_red["annotated"][:, :, 2].sum() > res_red["annotated"][:, :, 1].sum()

    unavail_pipe = LaneKeepingPipeline(_make_predictor(monkeypatch, tmp_path, mode="unavailable"))
    res_unavail = unavail_pipe.process(img, 0.0)
    assert res_unavail["status"] == "UNAVAILABLE"
    assert res_unavail["normalized_offset"] is None
