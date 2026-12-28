"""FastAPI lane keeping demo backed by the shared trained-model pipeline."""
from __future__ import annotations

import asyncio
import base64
import csv
import copy
import io
import json
import mmap
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from backend.app.activity import ActivityStore
from backend.app.weekly_reports import WeeklyReports, report_identity
from ml.lane_keeping.weekly_pdf import write_weekly_pdf
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from backend.app.video_utils import (
    VideoMetadata,
    apply_orientation,
    open_video_capture,
    probe_video_metadata,
    transcode_to_compatible_mp4,
    validate_output_video,
)
from ml.inference.predictor import LanePredictor
from ml.lane_keeping.pipeline import LaneKeepingPipeline
from ml.lane_keeping.visibility import LANE_VISIBILITY_STATES
from ml.lane_keeping.vehicle import VehicleProfile
from ml.lane_keeping.analytics import SessionAnalytics, DailyLiveAnalytics

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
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
            "min_confidence": float(os.getenv("LANE_MIN_CONFIDENCE", ".35")),
            "frame_sample_stride": max(1, int(os.getenv("FRAME_SAMPLE_STRIDE", "1"))),
            "processing_timeout_sec": max(10, int(os.getenv("PROCESSING_TIMEOUT_SEC", "600"))),
            "ffmpeg_preset": os.getenv("FFMPEG_PRESET", "veryfast"),
            "max_video_width": int(os.getenv("MAX_VIDEO_WIDTH", "3840")),
            "max_video_height": int(os.getenv("MAX_VIDEO_HEIGHT", "2160"))}


def create_app(*, predictor=None, settings=None):
    cfg = {**_settings(), **(settings or {})}
    cfg["storage_dir"] = Path(cfg["storage_dir"])
    cfg["checkpoint"] = Path(cfg["checkpoint"])

    @asynccontextmanager
    async def lifespan(app):
        cfg["storage_dir"].mkdir(parents=True, exist_ok=True)
        app.state.activity.import_existing()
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
    app.state.activity = ActivityStore(app.state.storage_dir)
    app.state.weekly_reports = WeeklyReports(app.state.storage_dir)
    app.state.minimum_day_seconds = float(os.getenv("MINIMUM_DAY_SECONDS", "60"))
    app.state.minimum_valid_fraction = float(os.getenv("MINIMUM_VALID_FRACTION", "0.5"))
    app.state.max_upload_mb = int(cfg["max_upload_mb"])
    app.state.video_config = {
        "frame_sample_stride": int(cfg["frame_sample_stride"]),
        "processing_timeout_sec": int(cfg["processing_timeout_sec"]),
        "ffmpeg_preset": str(cfg["ffmpeg_preset"]),
        "max_video_width": int(cfg["max_video_width"]),
        "max_video_height": int(cfg["max_video_height"]),
    }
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

    def weekly_data(week_start, zone):
        try:
            tz = ZoneInfo(zone)
            today = datetime.now(tz).date()
            start = date.fromisoformat(week_start) if week_start else today - timedelta(days=today.weekday())
            report = app.state.activity.weekly(start, zone, app.state.minimum_day_seconds, app.state.minimum_valid_fraction)
            report["display_name"] = os.getenv("DRIVER_DISPLAY_NAME", "Local driver")
            identity = report_identity(report)
            archive = app.state.weekly_reports.list(zone)
            existing = next((item for item in archive if item["report_id"] == identity), None)
            report.update(report_id=identity, report_status=("ready" if report["active_days"] else "preliminary" if report["sessions"] else "no_data"),
                          report_generated_at=existing["generated_at"] if existing else None,
                          report_archive=archive)
            return report
        except (ValueError, KeyError) as exc:
            raise HTTPException(422, "Use a Monday date and a valid IANA timezone") from exc

    @app.get("/api/analytics/weekly")
    async def weekly_analytics(week_start: str | None = None, timezone: str = "Asia/Kolkata"):
        return weekly_data(week_start, timezone)

    @app.get("/api/analytics/weekly.pdf")
    async def weekly_pdf(week_start: str | None = None, timezone: str = "Asia/Kolkata", report_id: str | None = None):
        report = weekly_data(week_start, timezone)
        if report_id:
            data = app.state.weekly_reports.read(report_id, report["start_date"], timezone)
            if data is None:
                raise HTTPException(404, "Historical report not found")
        else:
            if not report["sessions"]:
                raise HTTPException(409, "No recorded sessions in this week")
            data = app.state.weekly_reports.generate(report)
        return StreamingResponse(iter([data]), media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="laneguard-weekly.pdf"'})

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
                "lane_visibility_state": result["lane_visibility_state"],
                "confident_lane_count": result["confident_lane_count"],
                "analysis_available": result["analysis_available"],
                "lane_confidence_left": result["lane_confidence_left"],
                "lane_confidence_right": result["lane_confidence_right"],
                "uncertainty_reasons": result["uncertainty_reasons"],
                "road_environment_category": result["road_environment_category"],
                "infrastructure_detections": result["infrastructure_detections"],
                "road_scene_analysis_available": result["road_scene_analysis_available"],
                "road_scene_unavailable_reason": result["road_scene_unavailable_reason"],
                "lane_keeping": ({"status": result["status"],
                                  "normalized_offset": result["normalized_offset"]}
                                 if result["analysis_available"] else None),
                "latency_ms": result["latency_ms"], "annotated_b64":
                    base64.b64encode(encoded).decode("ascii") if encoded_ok else None}

    @app.post("/api/videos/analyze", status_code=202)
    async def analyze_video(request: Request, drive_side: Literal["RHD", "LHD"] = "LHD",
                            reference_x_ratio: float = Query(.5, gt=0, lt=1),
                            reference_y_ratio: float = Query(.75, gt=0, lt=1)):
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
                raise HTTPException(400, "allowed extensions: .mp4, .avi, .mov, .mkv, .webm")
            if input_path.suffix.lower() != ext:
                renamed = folder / ("input" + ext)
                input_path.replace(renamed)
                input_path = renamed
            decode_path = input_path
            try:
                meta = probe_video_metadata(
                    decode_path,
                    max_width=app.state.video_config["max_video_width"],
                    max_height=app.state.video_config["max_video_height"],
                )
            except ValueError:
                fallback_path = folder / "input_decoded.mp4"
                if transcode_to_compatible_mp4(input_path, fallback_path, preset=app.state.video_config["ffmpeg_preset"]):
                    decode_path = fallback_path
                    try:
                        meta = probe_video_metadata(
                            decode_path,
                            max_width=app.state.video_config["max_video_width"],
                            max_height=app.state.video_config["max_video_height"],
                        )
                    except ValueError as exc:
                        raise HTTPException(400, str(exc)) from exc
                else:
                    raise HTTPException(400, "unsupported, corrupted, or undecodable video file")
            output_path = folder / "annotated.mp4"
            app.state.sessions[session_id] = {
                "session_id": session_id,
                "status": "queued",
                "stage": "queued",
                "progress_pct": 0.0,
                "frames_processed": 0,
                "total_frames": meta.frame_count,
                "error": None,
                "input_path": input_path,
                "decode_path": decode_path,
                "output_path": None,
                "report_path": None,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "vehicle_profile": VehicleProfile(drive_side, reference_x_ratio, reference_y_ratio),
            }
            app.state.executor.submit(
                _run_video_job, session_id, decode_path, output_path, meta, app
            )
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
        return {key: item.get(key) for key in ("session_id", "status", "stage", "progress_pct", "frames_processed", "total_frames", "error")}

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
        return FileResponse(item["output_path"], media_type="video/mp4", filename=f"{session_id}_annotated.mp4")

    @app.get("/api/sessions/{session_id}/original")
    async def session_original_video(session_id: str):
        item = session_or_404(session_id)
        input_path = item.get("input_path")
        if not input_path or not Path(input_path).exists():
            raise HTTPException(404, "original video not available")
        ext = Path(input_path).suffix.lower()
        media_map = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".avi": "video/x-msvideo", ".mkv": "video/x-matroska"}
        return FileResponse(input_path, media_type=media_map.get(ext, "application/octet-stream"), filename=f"{session_id}_original{ext}")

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
        pipeline = None
        clock = []
        activity = SessionAnalytics()
        daily_activity = None
        daily_zone = 'UTC'
        activity_start = datetime.now(timezone.utc).isoformat()
        activity_id = "live_" + uuid.uuid4().hex
        previous = None
        last_saved = time.monotonic()
        try:
            while True:
                packet = await websocket.receive_json()
                if packet.get("type") != "frame":
                    await websocket.send_json({"type": "error", "error": "expected type=frame"})
                    continue
                if pipeline is None:
                    try:
                        daily_zone = packet.get("activity_timezone") or "UTC"
                        daily_activity = DailyLiveAnalytics(daily_zone)
                    except (KeyError, ValueError, TypeError):
                        daily_zone = "UTC"
                        daily_activity = DailyLiveAnalytics(daily_zone)
                    try:
                        profile = VehicleProfile(packet.get("drive_side", "LHD"),
                            float(packet.get("reference_x_ratio", .5)),
                            float(packet.get("reference_y_ratio", app.state.lane_config["reference_y_ratio"])))
                    except (ValueError, TypeError):
                        await websocket.send_json({"type": "error", "error": "invalid vehicle reference"})
                        continue
                    pipeline = LaneKeepingPipeline(app.state.predictor, **app.state.lane_config, vehicle_profile=profile)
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
                now = time.monotonic()
                if previous is not None:
                    prior_time, prior_result = previous
                    interval = now - prior_time
                    if 0 < interval <= 1.0:
                        activity.observe(prior_result, interval)
                        daily_activity.observe(prior_result, interval, datetime.now(timezone.utc))
                previous = (now, result)
                if now - last_saved >= 15:
                    profile = pipeline.vehicle_profile
                    app.state.activity.save(activity_id, activity_start, copy.deepcopy(activity).finish(),
                        {"drive_side": profile.drive_side, "reference_x_ratio": profile.reference_x_ratio,
                         "reference_y_ratio": profile.reference_y_ratio}, "live",
                        daily_activity.snapshot(), daily_zone, events=pipeline.events.snapshot(),
                        model_context=_activity_model_context(app.state.predictor))
                    last_saved = now
                elapsed = (time.perf_counter() - started) * 1000
                clock.append(time.perf_counter()); clock = clock[-30:]
                fps = ((len(clock) - 1) / (clock[-1] - clock[0])) if len(clock) > 1 else None
                ok, jpg = cv2.imencode(".jpg", result.pop("annotated"), [cv2.IMWRITE_JPEG_QUALITY, 80])
                geo = result["geometry"] or {}
                await websocket.send_json({"type": "result", "seq": packet.get("seq"),
                    "vehicle_drive_side": pipeline.vehicle_profile.drive_side,
                    "reference_method": pipeline.vehicle_profile.reference_method,
                    "status": result["status"], "normalized_offset": result["normalized_offset"],
                    "lane_visibility_state": result["lane_visibility_state"],
                    "confident_lane_count": result["confident_lane_count"],
                    "analysis_available": result["analysis_available"],
                    "lane_confidence_left": result["lane_confidence_left"],
                    "lane_confidence_right": result["lane_confidence_right"],
                    "uncertainty_reasons": result["uncertainty_reasons"],
                    "road_environment_category": result["road_environment_category"],
                    "infrastructure_detections": result["infrastructure_detections"],
                    "road_scene_analysis_available": result["road_scene_analysis_available"],
                    "road_scene_unavailable_reason": result["road_scene_unavailable_reason"],
                    "confidence": result["confidence"], "left_lane": geo.get("left_lane"),
                    "right_lane": geo.get("right_lane"), "lane_center_x": geo.get("lane_center_x"),
                    "lane_visibility": result["lane_visibility"],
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
            if pipeline is not None:
                pipeline.finish()
        finally:
            if pipeline is not None:
                profile = pipeline.vehicle_profile
                app.state.activity.save(activity_id, activity_start, activity.finish(),
                    {"drive_side": profile.drive_side, "reference_x_ratio": profile.reference_x_ratio,
                     "reference_y_ratio": profile.reference_y_ratio}, "live",
                    daily_activity.snapshot() if daily_activity else None, daily_zone,
                    events=pipeline.events.snapshot(), model_context=_activity_model_context(app.state.predictor))
            app.state.live_slots.release()

    return app


def _activity_model_context(predictor):
    metadata = getattr(predictor, "metadata", {}) or {}
    config = metadata.get("config", {}) or {}
    validation = (metadata.get("metrics", {}) or {}).get("val", {}) or {}
    official = validation.get("tusimple_official")
    masks = validation.get("supplementary_mask_by_dataset", {}) or {}
    return {"model": type(getattr(predictor, "model", predictor)).__name__ if predictor else None,
            "version": metadata.get("version"), "checkpoint_epoch": metadata.get("epoch"),
            "training_datasets": config.get("training_datasets"),
            "validation_tusimple": {k: official.get(k) for k in ("accuracy", "false_positives", "false_negatives")}
                if isinstance(official, dict) else None,
            "validation_mask_f1": {name: metrics.get("f1") for name, metrics in masks.items()
                                   if isinstance(metrics, dict)},
            "calibration": "approximate_image_space"}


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


def _run_video_job(session_id, decode_path, output_path, meta: VideoMetadata, app):
    session = app.state.sessions[session_id]
    session.update(status="processing", stage="processing")
    try:
        _process_video(session_id, decode_path, output_path, meta, app)
    except Exception as exc:
        session.update(status="failed", stage="failed", error=str(exc))
    finally:
        if decode_path != session.get("input_path"):
            decode_path.unlink(missing_ok=True)
        with app.state.jobs_lock:
            app.state.upload_active = False


def _process_video(session_id, decode_path, output_path, meta: VideoMetadata, app):
    session = app.state.sessions[session_id]
    cap, _ = open_video_capture(decode_path)
    if not cap.isOpened():
        raise ValueError("video decoder could not open input")

    width, height, fps = meta.width, meta.height, meta.fps
    stride = app.state.video_config["frame_sample_stride"]
    timeout_sec = app.state.video_config["processing_timeout_sec"]
    preset = app.state.video_config["ffmpeg_preset"]
    out_fps = fps / stride if stride > 1 else fps

    raw_output_path = output_path.with_name("annotated_raw.mp4")
    writer = cv2.VideoWriter(str(raw_output_path), cv2.VideoWriter_fourcc(*"mp4v"), out_fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise ValueError("annotated video writer could not be opened")

    profile = session.get("vehicle_profile") or VehicleProfile(reference_y_ratio=app.state.lane_config["reference_y_ratio"])
    pipe = LaneKeepingPipeline(app.state.predictor, **app.state.lane_config, vehicle_profile=profile)
    analytics = SessionAnalytics()
    read_idx = count = valid = outside = 0
    lane_visibility_counts = {state: 0 for state in LANE_VISIBILITY_STATES}
    unavailable_reasons = {}
    model_ms = 0.0; started = time.perf_counter()
    try:
        while True:
            if (time.perf_counter() - started) > timeout_sec:
                raise TimeoutError(f"video processing exceeded {timeout_sec}s timeout")
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if meta.needs_manual_rotation and meta.orientation_deg:
                frame = apply_orientation(frame, meta.orientation_deg)
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)

            should_process = (read_idx % stride == 0)
            read_idx += 1
            if not should_process:
                continue

            with app.state.inference_lock:
                result = pipe.process(frame, (read_idx - 1) / fps)
            represented_frames = min(stride, max(1, meta.frame_count - (read_idx - 1))) if meta.frame_count else stride
            analytics.observe(result, represented_frames / fps)
            writer.write(result["annotated"])
            count += 1
            model_ms += result["latency_ms"]
            reason = result["unavailability_reason"]
            if reason:
                unavailable_reasons[reason] = unavailable_reasons.get(reason, 0) + 1
            valid += int(result["analysis_available"])
            outside += int(result["status"].startswith("BREACH"))
            lane_visibility_counts[result["lane_visibility_state"]] += 1
            session["frames_processed"] = count
            if meta.frame_count:
                expected = max(1, meta.frame_count // stride)
                session["progress_pct"] = min(92.0, count / expected * 92.0)
            else:
                session["progress_pct"] = min(90.0, float(count))
        pipe.finish()
    finally:
        cap.release()
        writer.release()

    if count == 0:
        raw_output_path.unlink(missing_ok=True)
        raise ValueError("video contains no readable frames")

    session["stage"] = "encoding"
    session["progress_pct"] = 95.0
    encode_started = time.perf_counter()
    if not transcode_to_compatible_mp4(raw_output_path, output_path, preset=preset):
        raw_output_path.replace(output_path)
    else:
        raw_output_path.unlink(missing_ok=True)
    encode_sec = time.perf_counter() - encode_started

    session["stage"] = "validating"
    session["progress_pct"] = 98.0
    validate_output_video(output_path, width, height)

    events = pipe.events.snapshot()
    total_sec = time.perf_counter() - started
    metadata = getattr(app.state.predictor, "metadata", {}) or {}
    model_config = metadata.get("config", {})
    validation = (metadata.get("metrics", {}) or {}).get("val", {})
    official_validation = validation.get("tusimple_official")
    mask_validation = validation.get("supplementary_mask_by_dataset", {}) or {}
    legacy_mask = validation.get("supplementary_mask")
    if not mask_validation and legacy_mask:
        mask_validation = {"TuSimple": legacy_mask}
    report = {
        "session_id": session_id,
        "started_at": session.get("started_at"),
        "duration_sec": (read_idx / fps) if read_idx else (count / out_fps),
        "fps": out_fps,
        "total_frames": count,
        "vehicle_profile": {"drive_side": profile.drive_side, "reference_x_ratio": profile.reference_x_ratio,
                            "reference_y_ratio": profile.reference_y_ratio, "reference_method": profile.reference_method},
        "analysis_summary": analytics.finish(),
        "model_context": _activity_model_context(app.state.predictor),
        "frames_valid_lanes": valid,
        "lane_visibility_counts": lane_visibility_counts,
        "road_scene_analysis_available": False,
        "road_scene_unavailable_reason": "no_road_scene_segmenter_configured",
        "analysis_available": valid > 0,
        "unavailability_reason_counts": unavailable_reasons,
        "environment_category": "UNKNOWN",
        "infrastructure": {"classification": "NOT_EVALUATED", "confidence": None, "warnings": [],
                           "reason": "no infrastructure model is configured"},
        "infrastructure_evaluation": "not performed; no infrastructure model is configured",
        "lane_keeping": ({"percentage": round(100 * (valid - outside) / valid, 2),
                          "available_frames": valid, "total_frames": count}
                         if valid else None),
        "lane_keeping_pct": round(100 * (valid - outside) / valid, 2) if valid else None,
        "time_in_lane_sec": max(0.0, (valid - outside) / out_fps) if valid else None,
        "time_outside_lane_sec": outside / out_fps if valid else None,
        "observation_scope": "lane_detector_output",
        "breach_count": len(events), "breach_events": events,
        "annotated_video_url": f"/api/sessions/{session_id}/video",
        "original_video_url": f"/api/sessions/{session_id}/original",
        "video_metadata": {
            "width": width,
            "height": height,
            "fps": fps,
            "orientation_deg": meta.orientation_deg,
            "codec": meta.codec,
            "frame_sample_stride": stride,
        },
        "model_mean_latency_ms": model_ms / count,
        "end_to_end_fps": count / total_sec if total_sec > 0 else None,
        "encoding_time_sec": round(encode_sec, 3),
        "total_processing_sec": round(total_sec, 3),
        "offset_definition": "(vehicle_reference_x - lane_center_x) / (lane_width_px / 2); positive is right of lane center",
        "thresholds": {
            "drift": app.state.lane_config["drift_threshold"],
            "breach": app.state.lane_config["breach_threshold"],
            "release": app.state.lane_config["breach_release"],
            "reference_y_ratio": app.state.lane_config["reference_y_ratio"],
            "min_confidence": app.state.lane_config["min_confidence"],
            "smoothing_tau": app.state.lane_config["smoothing_tau"],
            "meaning": "engineering demo thresholds; not safety limits",
        },
        "checkpoint": str(app.state.checkpoint_path),
        "model_config": {
            key: app.state.predictor.config[key]
            for key in ("input_width", "input_height", "num_grid", "num_lanes")
            if key in getattr(app.state.predictor, "config", {})
        },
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
    app.state.activity.save(session_id, report["started_at"], report["analysis_summary"],
                            report["vehicle_profile"], "video", events=report["breach_events"],
                            model_context=report["model_context"])
    session.update(
        status="completed",
        stage="completed",
        progress_pct=100.0,
        total_frames=count,
        report_path=report_path,
        output_path=output_path,
    )


app = create_app()
