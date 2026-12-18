"""FastAPI lane keeping demo backed by the shared trained-model pipeline."""
from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import mmap
import mimetypes
import os
import struct
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from ml.inference.predictor import LanePredictor
from ml.lane_keeping.pipeline import LaneKeepingPipeline

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".webm"}
MAX_LIVE_FRAME_BYTES = 5 * 1024 * 1024


def _settings():
    return {"max_upload_mb": int(os.getenv("MAX_UPLOAD_MB", "200")),
            "storage_dir": Path(os.getenv("STORAGE_DIR", "storage")),
            "checkpoint": Path(os.getenv("MODEL_WEIGHTS_PATH", "models/ufldv2_resnet18_tusimple.pth")),
            "device": os.getenv("DEVICE", "auto"),
            "drift_threshold": float(os.getenv("DRIFT_THRESHOLD", ".20")),
            "breach_threshold": float(os.getenv("BREACH_THRESHOLD", ".65")),
            "breach_release": float(os.getenv("BREACH_RELEASE", ".55")),
            "smoothing_tau": float(os.getenv("SMOOTHING_TAU", ".20")),
            "reference_y_ratio": float(os.getenv("REFERENCE_Y_RATIO", ".75")),
            "min_confidence": float(os.getenv("LANE_MIN_CONFIDENCE", ".35"))}


def create_app(*, predictor=None, settings=None):
    cfg = {**_settings(), **(settings or {})}
    cfg["storage_dir"] = Path(cfg["storage_dir"])
    cfg["checkpoint"] = Path(cfg["checkpoint"])

    @asynccontextmanager
    async def lifespan(app):
        cfg["storage_dir"].mkdir(parents=True, exist_ok=True)
        if predictor is None:
            checkpoint = Path(cfg["checkpoint"])
            if not checkpoint.is_file():
                raise RuntimeError(f"model checkpoint not found: {checkpoint}")
            device = None if cfg["device"] == "auto" else cfg["device"]
            app.state.predictor = LanePredictor(checkpoint, device=device)
        yield
        app.state.executor.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="Lane Keeping Demo API", version="0.2.0", lifespan=lifespan)
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=[origin.strip() for origin in origins if origin.strip()],
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    app.state.predictor = predictor
    app.state.checkpoint_path = Path(cfg["checkpoint"])
    app.state.storage_dir = Path(cfg["storage_dir"])
    app.state.max_upload_mb = int(cfg["max_upload_mb"])
    app.state.lane_config = {key: cfg[key] for key in ("drift_threshold", "breach_threshold",
        "breach_release", "smoothing_tau", "reference_y_ratio", "min_confidence")}
    app.state.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lane-video")
    app.state.inference_lock = threading.Lock()
    app.state.jobs_lock = threading.Lock()
    app.state.sessions = {}
    app.state.upload_active = False
    app.state.live_slots = asyncio.Semaphore(1)

    def new_pipeline():
        return LaneKeepingPipeline(app.state.predictor, **app.state.lane_config)

    def session_or_404(session_id):
        session = app.state.sessions.get(session_id)
        if session is None:
            raise HTTPException(404, "session not found")
        return session

    @app.get("/api/health")
    async def health():
        model = app.state.predictor
        if model is None:
            return JSONResponse({"status": "starting", "model_loaded": False}, status_code=503)
        return {"status": "ok", "model_loaded": True, "runtime": "pytorch-" + model.device.type,
                "device": str(model.device)}

    @app.get("/api/model/info")
    async def model_info():
        model = app.state.predictor
        if model is None:
            raise HTTPException(503, "model is not loaded")
        metadata = getattr(model, "metadata", {}) or {}
        model_config = metadata.get("config", {})
        datasets = model_config.get("training_datasets", ["TuSimple"])
        domains = ["TuSimple highway" if name == "TuSimple" else name for name in datasets]
        checkpoint_metrics = metadata.get("metrics", {}) or {}
        validation = (checkpoint_metrics.get("val", {}) or {}) if isinstance(checkpoint_metrics, dict) else {}
        official = validation.get("tusimple_official")
        masks = validation.get("supplementary_mask_by_dataset", {}) or {}
        legacy_mask = validation.get("supplementary_mask")
        if not masks and legacy_mask:
            masks = {"TuSimple": legacy_mask}
        evaluations = {name: {"status": "evaluated" if name in masks else "not_evaluated",
                              "metrics": masks.get(name)}
                       for name in sorted(set(datasets) | set(masks))}
        if official:
            evaluations["TuSimple"] = {"status": "evaluated", "protocol": "official TuSimple",
                "metrics": {"accuracy": official.get("accuracy"), "fp": official.get("false_positives"),
                            "fn": official.get("false_negatives"),
                            **(masks.get("TuSimple", {}) if isinstance(masks, dict) else {})}}
        for name in datasets:
            evaluations.setdefault(name, {"status": "not_evaluated", "metrics": None})
        evaluations.setdefault("IndianRoads", {"status": "not_evaluated", "metrics": None})
        adaptation_status = ("baseline_only" if datasets == ["TuSimple"] else
                             "multi_dataset_checkpoint" if len(datasets) > 1 else "adapted_checkpoint")
        return {"name": "UFLDv2-ResNet18", "version": "0.1.0", "dataset": ", ".join(datasets),
                "training_domains": domains,
                "adaptation_status": adaptation_status,
                "evaluation_by_dataset": evaluations,
                "evaluation_by_condition": validation.get("supplementary_mask_by_condition", {}),
                "input_size": [model.config["input_height"], model.config["input_width"]],
                "runtime": "pytorch", "device": str(model.device),
                "metrics": {"tusimple_accuracy": official.get("accuracy") if official else None,
                            "tusimple_fp": official.get("false_positives") if official else None,
                            "tusimple_fn": official.get("false_negatives") if official else None,
                            "mask_f1": (masks.get("TuSimple") or {}).get("f1")},
                "limitations": ["Uncalibrated monocular image-space offset.",
                                "Infrastructure and road-environment classification are not configured.",
                                "Demo thresholds are not safety limits."]}

    @app.post("/api/infer/image")
    async def infer_image(request: Request):
        if app.state.predictor is None:
            raise HTTPException(503, "model is not loaded")
        temp_dir = app.state.storage_dir / "_image_requests"
        temp_dir.mkdir(parents=True, exist_ok=True)
        image_path = None
        try:
            image_path, _ = await _receive_file_part(request, temp_dir, MAX_LIVE_FRAME_BYTES)
            raw = image_path.read_bytes()
        finally:
            if image_path:
                image_path.unlink(missing_ok=True)
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise HTTPException(400, "invalid image")
        pipe = new_pipeline()
        with app.state.inference_lock:
            result = await asyncio.to_thread(pipe.process, image, 0.0)
        encoded_ok, encoded = cv2.imencode(".jpg", result.pop("annotated"))
        return {"lanes": result["lanes"], "geometry": result["geometry"],
                "normalized_offset": result["normalized_offset"], "confidence": result["confidence"],
                "lane_visibility": result["lane_visibility"],
                "analysis_available": result["analysis_available"],
                "unavailability_reason": result["unavailability_reason"],
                "observation_scope": result["observation_scope"],
                "environment_category": result["environment_category"],
                "infrastructure": result["infrastructure"],
                "lane_confidences": result["lane_confidences"],
                "left_lane_confidence": result["left_lane_confidence"],
                "right_lane_confidence": result["right_lane_confidence"],
                "status": result["status"], "breach_events": result["events"],
                "lane_keeping": ({"status": result["status"],
                                  "normalized_offset": result["normalized_offset"]}
                                 if result["analysis_available"] else None),
                "latency_ms": result["latency_ms"], "annotated_b64":
                    base64.b64encode(encoded).decode("ascii") if encoded_ok else None}

    @app.post("/api/videos/analyze", status_code=202)
    async def analyze_video(request: Request):
        if app.state.predictor is None:
            raise HTTPException(503, "model is not loaded")
        max_bytes = app.state.max_upload_mb * 1024 * 1024
        with app.state.jobs_lock:
            if app.state.upload_active:
                raise HTTPException(429, "one video job is already active; retry later")
            app.state.upload_active = True
        folder = None
        try:
            session_id = "sess_" + uuid.uuid4().hex
            _prune_sessions(app)
            folder = app.state.storage_dir / session_id
            folder.mkdir(parents=True, exist_ok=False)
            input_path, filename = await _receive_file_part(request, folder, max_bytes)
            ext = Path(filename).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise HTTPException(400, "allowed extensions: .mp4, .avi, .mov, .webm")
            if input_path.suffix.lower() != ext:
                renamed = folder / ("input" + ext)
                input_path.replace(renamed)
                input_path = renamed
            cap = cv2.VideoCapture(str(input_path))
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            cap.release()
            output_path = folder / "annotated.mp4"
            app.state.sessions[session_id] = {"session_id": session_id, "status": "queued",
                "progress_pct": 0.0, "frames_processed": 0, "total_frames": total_frames or None,
                "error": None, "input_path": input_path, "output_path": None, "report_path": None,
                "frame_analysis_path": folder / "frame_analysis.jsonl",
                "frame_index_path": folder / "frame_analysis.index"}
            app.state.executor.submit(_run_video_job, session_id, input_path, output_path,
                                      fps, total_frames, app)
            return {"session_id": session_id, "status": "queued", "filename": Path(filename).name}
        except Exception:
            if folder:
                import shutil
                shutil.rmtree(folder, ignore_errors=True)
            with app.state.jobs_lock:
                app.state.upload_active = False
            raise

    @app.get("/api/sessions/{session_id}")
    async def session_status(session_id: str):
        item = session_or_404(session_id)
        return {key: item[key] for key in ("session_id", "status", "progress_pct", "frames_processed", "total_frames", "error")}

    @app.get("/api/sessions/{session_id}/report")
    async def session_report(session_id: str):
        item = session_or_404(session_id)
        if item["status"] != "completed":
            raise HTTPException(409, "report is not ready")
        return json.loads(item["report_path"].read_text(encoding="utf-8"))

    @app.get("/api/sessions/{session_id}/report.csv")
    async def session_report_csv(session_id: str):
        item = session_or_404(session_id)
        if item["status"] != "completed":
            raise HTTPException(409, "report is not ready")
        report = json.loads(item["report_path"].read_text(encoding="utf-8"))
        output = io.StringIO()
        columns = ["event_id", "direction", "start_frame", "end_frame", "start_sec",
                   "end_sec", "duration_sec", "peak_offset"]
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader(); writer.writerows(report["breach_events"])
        return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={session_id}_events.csv"})

    @app.get("/api/sessions/{session_id}/video")
    async def session_video(session_id: str):
        item = session_or_404(session_id)
        if item["status"] != "completed":
            raise HTTPException(409, "video is not ready")
        return FileResponse(
            item["output_path"],
            media_type="video/mp4",
            filename=f"{session_id}_annotated.mp4",
            content_disposition_type="inline",
        )

    @app.get("/api/sessions/{session_id}/original-video")
    async def session_original_video(session_id: str):
        item = session_or_404(session_id)
        path = item.get("input_path")
        if not path or not Path(path).is_file():
            raise HTTPException(404, "original video is unavailable")
        media_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        return FileResponse(path, media_type=media_type, content_disposition_type="inline")

    @app.get("/api/sessions/{session_id}/frames")
    def session_frames(
        session_id: str,
        start_frame: int = Query(0, ge=0),
        limit: int = Query(300, ge=1, le=1000),
    ):
        item = session_or_404(session_id)
        if item["status"] != "completed":
            raise HTTPException(409, "frame analysis is not ready")
        data_path = item.get("frame_analysis_path")
        index_path = item.get("frame_index_path")
        if not data_path or not Path(data_path).is_file() or not index_path or not Path(index_path).is_file():
            raise HTTPException(404, "frame analysis is unavailable")
        frames = []
        with Path(index_path).open("rb") as index_file, Path(data_path).open("rb") as data_file:
            index_file.seek(start_frame * 8)
            offsets = index_file.read(limit * 8)
            for position in range(0, len(offsets), 8):
                data_file.seek(struct.unpack("<Q", offsets[position:position + 8])[0])
                frames.append(json.loads(data_file.readline()))
        return {"session_id": session_id, "start_frame": start_frame,
                "total_frames": item.get("total_frames", 0), "frames": frames}

    @app.websocket("/ws/live")
    async def live(websocket: WebSocket):
        if app.state.predictor is None:
            await websocket.close(code=1013, reason="model is not loaded")
            return
        try:
            await asyncio.wait_for(app.state.live_slots.acquire(), timeout=.01)
        except asyncio.TimeoutError:
            await websocket.close(code=1013, reason="live session limit reached")
            return
        await websocket.accept()
        pipeline = new_pipeline()
        clock = []
        try:
            while True:
                packet = await websocket.receive_json()
                if packet.get("type") != "frame":
                    await websocket.send_json({"type": "error", "error": "expected type=frame"})
                    continue
                encoded = packet.get("image_b64", "")
                if not isinstance(encoded, str) or len(encoded) > MAX_LIVE_FRAME_BYTES * 4 // 3 + 16:
                    await websocket.send_json({"type": "error", "seq": packet.get("seq"), "error": "frame exceeds 5 MB"})
                    continue
                try:
                    raw = base64.b64decode(encoded, validate=True)
                    if not raw or len(raw) > MAX_LIVE_FRAME_BYTES:
                        raise ValueError("frame exceeds 5 MB or is empty")
                    width, height = _encoded_dimensions(raw)
                    if width is not None and (width > 3840 or height > 2160 or width * height > 8_300_000):
                        raise ValueError("frame dimensions exceed 3840x2160 limit")
                    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if image is None:
                        raise ValueError("invalid encoded image")
                except (ValueError, base64.binascii.Error) as exc:
                    await websocket.send_json({"type": "error", "seq": packet.get("seq"), "error": str(exc)})
                    continue
                stamp = packet.get("timestamp_ms")
                try:
                    timestamp = float(stamp) / 1000 if stamp is not None else time.monotonic()
                    if not np.isfinite(timestamp):
                        raise ValueError("invalid timestamp_ms")
                except (TypeError, ValueError):
                    await websocket.send_json({"type": "error", "seq": packet.get("seq"), "error": "invalid timestamp_ms"})
                    continue
                started = time.perf_counter()
                result = await asyncio.to_thread(_process_locked, app.state.inference_lock,
                                                 pipeline, image, timestamp)
                elapsed = (time.perf_counter() - started) * 1000
                clock.append(time.perf_counter()); clock = clock[-30:]
                fps = ((len(clock) - 1) / (clock[-1] - clock[0])) if len(clock) > 1 else None
                ok, jpg = cv2.imencode(".jpg", result.pop("annotated"), [cv2.IMWRITE_JPEG_QUALITY, 80])
                geo = result["geometry"] or {}
                await websocket.send_json({"type": "result", "seq": packet.get("seq"),
                    "status": result["status"], "normalized_offset": result["normalized_offset"],
                    "confidence": result["confidence"], "left_lane": geo.get("left_lane"),
                    "right_lane": geo.get("right_lane"), "lane_center_x": geo.get("lane_center_x"),
                    "lane_visibility": result["lane_visibility"],
                    "analysis_available": result["analysis_available"],
                    "unavailability_reason": result["unavailability_reason"],
                    "observation_scope": result["observation_scope"],
                    "environment_category": result["environment_category"],
                    "infrastructure": result["infrastructure"],
                    "left_lane_confidence": result["left_lane_confidence"],
                    "right_lane_confidence": result["right_lane_confidence"],
                    "lane_keeping": ({"status": result["status"],
                                      "normalized_offset": result["normalized_offset"]}
                                     if result["analysis_available"] else None),
                    "breach_active": result["breach_active"], "breach_count": result["breach_count"],
                    "events": result["events"], "latency_ms": elapsed, "measured_fps": fps,
                    "annotated_b64": base64.b64encode(jpg).decode("ascii") if ok else None})
        except WebSocketDisconnect:
            pipeline.finish()
        finally:
            app.state.live_slots.release()

    return app


def _process_locked(lock, pipeline, image, timestamp):
    with lock:
        return pipeline.process(image, timestamp)


def _prune_sessions(app, keep=49):
    """Bound in-memory session metadata and remove old generated files."""
    while len(app.state.sessions) >= keep:
        candidate = next(((key, value) for key, value in app.state.sessions.items()
                          if value["status"] in ("completed", "failed")), None)
        if candidate is None:
            return
        key, value = candidate
        input_path = value.get("input_path")
        report_path = value.get("report_path")
        root = report_path.parent if report_path else (input_path.parent if input_path else None)
        if root:
            import shutil
            shutil.rmtree(root, ignore_errors=True)
        app.state.sessions.pop(key, None)


def _encoded_dimensions(raw):
    """Read dimensions from common image headers before decoding full-resolution data."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 24:
        return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    if not raw.startswith(b"\xff\xd8"):
        return None, None
    i = 2
    sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while i + 4 <= len(raw):
        if raw[i] != 0xFF:
            i += 1
            continue
        while i < len(raw) and raw[i] == 0xFF:
            i += 1
        if i >= len(raw):
            break
        marker = raw[i]; i += 1
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > len(raw):
            break
        length = int.from_bytes(raw[i:i + 2], "big")
        if length < 2 or i + length > len(raw):
            break
        if marker in sof and length >= 7:
            return int.from_bytes(raw[i + 5:i + 7], "big"), int.from_bytes(raw[i + 3:i + 5], "big")
        i += length
    return None, None


async def _receive_file_part(request, destination, max_file_bytes):
    """Stream a one-file multipart body to disk, enforcing a byte cap while receiving."""
    content_type = request.headers.get("content-type", "")
    marker = "boundary="
    lower_content_type = content_type.lower()
    if "multipart/form-data" not in lower_content_type or marker not in lower_content_type:
        raise HTTPException(415, "expected multipart/form-data with a boundary")
    marker_index = lower_content_type.index(marker)
    boundary_text = content_type[marker_index + len(marker):].split(";", 1)[0].strip().strip('"')
    if not boundary_text or len(boundary_text) > 200:
        raise HTTPException(400, "invalid multipart boundary")
    try:
        boundary = boundary_text.encode("ascii", "strict")
    except UnicodeEncodeError:
        raise HTTPException(400, "invalid multipart boundary encoding")
    destination.mkdir(parents=True, exist_ok=True)
    raw_path = destination / ("." + uuid.uuid4().hex + ".multipart")
    stored_path = None
    byte_count = 0
    try:
        with raw_path.open("wb") as out:
            async for chunk in request.stream():
                byte_count += len(chunk)
                if byte_count > max_file_bytes + 1024 * 1024:
                    raise HTTPException(413, "multipart request exceeds upload limit plus form overhead")
                out.write(chunk)
        if byte_count == 0:
            raise HTTPException(400, "empty multipart request")
        with raw_path.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
            first = b"--" + boundary + b"\r\n"
            if not data[:len(first)] == first:
                raise HTTPException(400, "malformed multipart body")
            header_start = len(first)
            header_end = data.find(b"\r\n\r\n", header_start)
            if header_end < 0 or header_end - header_start > 16384:
                raise HTTPException(400, "invalid multipart headers")
            headers = data[header_start:header_end].decode("latin-1")
            disposition = next((line.split(":", 1)[1].strip() for line in headers.split("\r\n")
                                if line.lower().startswith("content-disposition:")), "")
            if "name=\"file\"" not in disposition and "name=file" not in disposition:
                raise HTTPException(400, "multipart field 'file' is required")
            import email.message
            message = email.message.Message()
            message["content-disposition"] = disposition
            filename = message.get_param("filename", header="content-disposition")
            if not filename:
                raise HTTPException(400, "multipart file must include a filename")
            filename = Path(filename.replace("\\", "/")).name
            body_start = header_end + 4
            delimiter = b"\r\n--" + boundary
            body_end = data.find(delimiter, body_start)
            if body_end < 0:
                raise HTTPException(400, "multipart file terminator is missing")
            if data[body_end + len(delimiter):body_end + len(delimiter) + 2] != b"--":
                raise HTTPException(400, "expected a single-file multipart body")
            size = body_end - body_start
            if size <= 0:
                raise HTTPException(400, "empty file upload")
            if size > max_file_bytes:
                raise HTTPException(413, "file exceeds configured upload limit")
            stored_path = destination / ("upload" + Path(filename).suffix.lower())
            with stored_path.open("wb") as out:
                cursor = body_start
                while cursor < body_end:
                    stop = min(cursor + 1024 * 1024, body_end)
                    out.write(data[cursor:stop])
                    cursor = stop
        return stored_path, filename
    finally:
        raw_path.unlink(missing_ok=True)


def _run_video_job(session_id, input_path, output_path, fps, total_frames, app):
    session = app.state.sessions[session_id]
    session["status"] = "processing"
    try:
        _process_video(session_id, input_path, output_path, fps, total_frames, app)
    except Exception as exc:
        session.update(status="failed", error=str(exc))
    finally:
        with app.state.jobs_lock:
            app.state.upload_active = False


def _validate_video_frame_dimensions(width: int, height: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        raise ValueError("video decoder returned invalid frame dimensions")
    return width, height


def _process_video(session_id, input_path, output_path, fps, total_frames, app):
    session = app.state.sessions[session_id]
    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise ValueError("video decoder could not open input")
    try:
        width, height = _validate_video_frame_dimensions(
            int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )
    except ValueError:
        cap.release()
        raise
    fps = fps if np.isfinite(fps) and fps > 0 else 30.0
    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        cap.release(); raise ValueError("annotated video writer could not be opened")
    pipe = LaneKeepingPipeline(app.state.predictor, **app.state.lane_config)
    count = valid = outside = 0
    visibility_counts = {}
    unavailable_reasons = {}
    timeline_segments = []
    current_segment = None
    offset_sum = left_confidence_sum = right_confidence_sum = 0.0
    offset_count = left_confidence_count = right_confidence_count = 0
    model_ms = 0.0; started = time.perf_counter()
    frame_analysis_path = Path(session["frame_analysis_path"])
    frame_index_path = Path(session["frame_index_path"])
    try:
        with frame_analysis_path.open("wb") as frame_file, frame_index_path.open("wb") as index_file:
            try:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    timestamp = count / fps
                    with app.state.inference_lock:
                        result = pipe.process(frame, timestamp)
                    writer.write(result["annotated"])
                    geometry = result["geometry"]
                    frame_record = {
                        "frame": count, "timestamp_sec": timestamp,
                        "status": result["status"], "lane_visibility": result["lane_visibility"],
                        "analysis_available": result["analysis_available"],
                        "unavailability_reason": result["unavailability_reason"],
                        "normalized_offset": result["normalized_offset"],
                        "confidence": result["confidence"],
                        "left_lane_confidence": result["left_lane_confidence"],
                        "right_lane_confidence": result["right_lane_confidence"],
                        "left_lane": geometry["left_lane"] if geometry else None,
                        "right_lane": geometry["right_lane"] if geometry else None,
                        "lane_center_x": geometry["lane_center_x"] if geometry else None,
                        "reference_y": geometry["reference_y"] if geometry else None,
                        "latency_ms": result["latency_ms"],
                    }
                    index_file.write(struct.pack("<Q", frame_file.tell()))
                    frame_file.write(json.dumps(frame_record, separators=(",", ":")).encode("utf-8") + b"\n")

                    visibility = result["lane_visibility"]
                    state = result["status"]
                    segment_type = ("UNCERTAIN" if visibility != "LANES_VISIBLE" else
                                    "BREACH" if state.startswith("BREACH") else
                                    "DRIFTING" if state.startswith("DRIFTING") else "SAFE")
                    segment_key = (segment_type, visibility, state)
                    if current_segment is None or current_segment["_key"] != segment_key:
                        if current_segment is not None:
                            timeline_segments.append({k: v for k, v in current_segment.items() if k != "_key"})
                        current_segment = {"_key": segment_key, "type": segment_type,
                            "status": state, "lane_visibility": visibility,
                            "start_frame": count, "end_frame": count,
                            "start_sec": timestamp, "end_sec": timestamp}
                    else:
                        current_segment["end_frame"] = count
                        current_segment["end_sec"] = timestamp

                    model_ms += result["latency_ms"]
                    visibility_counts[visibility] = visibility_counts.get(visibility, 0) + 1
                    reason = result["unavailability_reason"]
                    if reason:
                        unavailable_reasons[reason] = unavailable_reasons.get(reason, 0) + 1
                    if result["normalized_offset"] is not None:
                        offset_sum += result["normalized_offset"]
                        offset_count += 1
                        valid += 1
                        outside += int(abs(result["normalized_offset"]) >= 1.0)
                    if result["left_lane_confidence"] is not None:
                        left_confidence_sum += result["left_lane_confidence"]
                        left_confidence_count += 1
                    if result["right_lane_confidence"] is not None:
                        right_confidence_sum += result["right_lane_confidence"]
                        right_confidence_count += 1
                    count += 1
                    session["frames_processed"] = count
                    session["progress_pct"] = min(99.9, count / total_frames * 100) if total_frames else 0
                pipe.finish()
            finally:
                cap.release(); writer.release()
    except Exception:
        frame_analysis_path.unlink(missing_ok=True)
        frame_index_path.unlink(missing_ok=True)
        raise
    if current_segment is not None:
        timeline_segments.append({k: v for k, v in current_segment.items() if k != "_key"})
    if count == 0:
        raise ValueError("video contains no readable frames")
    events = pipe.events.snapshot()
    metadata = getattr(app.state.predictor, "metadata", {}) or {}
    model_config = metadata.get("config", {})
    validation = (metadata.get("metrics", {}) or {}).get("val", {})
    official_validation = validation.get("tusimple_official")
    mask_validation = validation.get("supplementary_mask_by_dataset", {}) or {}
    legacy_mask = validation.get("supplementary_mask")
    if not mask_validation and legacy_mask:
        mask_validation = {"TuSimple": legacy_mask}
    report = {"session_id": session_id, "duration_sec": count / fps, "fps": fps,
        "total_frames": count, "frames_valid_lanes": valid,
        "analysis_available": valid > 0,
        "average_lane_offset": offset_sum / offset_count if offset_count else None,
        "average_left_lane_confidence": left_confidence_sum / left_confidence_count if left_confidence_count else None,
        "average_right_lane_confidence": right_confidence_sum / right_confidence_count if right_confidence_count else None,
        "original_video_url": f"/api/sessions/{session_id}/original-video",
        "frame_analysis_url": f"/api/sessions/{session_id}/frames",
        "timeline": timeline_segments,
        "lane_visibility_counts": visibility_counts,
        "unavailability_reason_counts": unavailable_reasons,
        "environment_category": "UNKNOWN",
        "infrastructure": {"classification": "NOT_EVALUATED", "confidence": None,
                           "reason": "no infrastructure model is configured"},
        "infrastructure_evaluation": "not performed; no infrastructure model is configured",
        "lane_keeping": ({"percentage": round(100 * (valid - outside) / valid, 2),
                          "available_frames": valid, "total_frames": count}
                         if valid else None),
        "lane_keeping_pct": round(100 * (valid - outside) / valid, 2) if valid else None,
        "time_in_lane_sec": max(0.0, (valid - outside) / fps) if valid else None,
        "time_outside_lane_sec": outside / fps if valid else None,
        "observation_scope": "lane_detector_output",
        "breach_count": len(events), "breach_events": events,
        "annotated_video_url": f"/api/sessions/{session_id}/video",
        "model_mean_latency_ms": model_ms / count,
        "end_to_end_fps": count / (time.perf_counter() - started),
        "offset_definition": "(image_center_x - lane_center_x) / (lane_width_px / 2); positive is right of lane center",
        "thresholds": {"drift": app.state.lane_config["drift_threshold"],
            "breach": app.state.lane_config["breach_threshold"],
            "release": app.state.lane_config["breach_release"],
            "reference_y_ratio": app.state.lane_config["reference_y_ratio"],
            "min_confidence": app.state.lane_config["min_confidence"],
            "smoothing_tau": app.state.lane_config["smoothing_tau"],
            "meaning": "engineering demo thresholds; not safety limits"},
        "checkpoint": str(app.state.checkpoint_path),
        "model_config": {key: app.state.predictor.config[key] for key in
            ("input_width", "input_height", "num_grid", "num_lanes")
            if key in getattr(app.state.predictor, "config", {})},
        "evaluation_split": "checkpoint validation data; dataset-separated metrics",
        "official_validation": ({"accuracy": official_validation.get("accuracy"),
                                 "fp": official_validation.get("false_positives"),
                                 "fn": official_validation.get("false_negatives")}
                                if official_validation else None),
        "supplementary_mask_validation_by_dataset": mask_validation,
        "supplementary_mask_validation_by_condition": validation.get("supplementary_mask_by_condition", {})}
    folder = app.state.storage_dir / session_id
    report_path = folder / "report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    session.update(status="completed", progress_pct=100.0, total_frames=count,
                   report_path=report_path, output_path=output_path,
                   frame_analysis_path=frame_analysis_path, frame_index_path=frame_index_path)


app = create_app()
