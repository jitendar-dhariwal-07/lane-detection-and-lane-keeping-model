# API Contract

**Version:** 0.2.0 (Week 3 lane keeping demo)
**Backend Base URL (Local):** `http://localhost:8000`  
**WebSocket URL (Local):** `ws://localhost:8000`

All endpoints and WebSocket messages must return real inference outputs and measured timings—never hardcoded or mock predictions.

---

## 1. REST Endpoints

### 1.1 Health Check
- **`GET /api/health`**
- **Response (`200 OK`):**
  ```json
  {
    "status": "ok",
    "model_loaded": true,
    "runtime": "pytorch-cuda",
    "device": "NVIDIA Quadro T2000 with Max-Q Design"
  }
  ```

### 1.2 Model Information
- **`GET /api/model/info`**
- **Response (`200 OK`):**
  ```json
  {
    "name": "UFLDv2-ResNet18",
    "version": "0.1.0",
    "dataset": "TuSimple",
    "training_domains": ["TuSimple highway"],
    "adaptation_status": "baseline_only",
    "evaluation_by_dataset": {
      "TuSimple": {"status": "evaluated", "protocol": "official TuSimple",
                   "metrics": {"accuracy": 0.7196, "fp": 0.2132, "fn": 0.2390}},
      "IndianRoads": {"status": "not_evaluated", "metrics": null}
    },
    "input_size": [288, 800],
    "runtime": "pytorch",
    "metrics": {
      "tusimple_accuracy": null,
      "tusimple_fp": null,
      "tusimple_fn": null,
      "mask_f1": null
    },
    "limitations": [
      "Trained on highway footage (TuSimple); uncalibrated monocular lateral offset."
    ]
  }
  ```

### 1.3 Single Image Inference (Optional Utility / Verification)
- **`POST /api/infer/image`** (`multipart/form-data` with `file`)
- **Response (`200 OK`):** Retains legacy detected polylines, lane-keeping status, normalized offset and latency. Additive fields include `lane_visibility`, `analysis_available`, `unavailability_reason`, `observation_scope`, per-lane confidences, `environment_category`, `infrastructure`, and nullable `lane_keeping`.
- `lane_visibility` uses the states listed below. `lane_visibility=LANE_MARKINGS_NOT_VISIBLE` describes detector non-output only when `observation_scope=lane_detector_output`; it does not assert actual scene absence.
- `lane_keeping` is either `{ "status": "MAINTAINING", "normalized_offset": 0.0 }` or `null`. Infrastructure is `{ "classification": "NOT_EVALUATED", "confidence": null, "warnings": [], "reason": "no infrastructure model is configured" }` for the current checkpoint.

### 1.4 Upload & Analyze Video (Mode B)
- **`POST /api/videos/analyze`** (`multipart/form-data` with `file`)
- **Validation:** Allowed extensions `.mp4`, `.avi`, `.mov`, `.webm`; max size configured via `MAX_UPLOAD_MB` env var.
- **Response (`202 Accepted`):**
  ```json
  {
    "session_id": "sess_20261214_001",
    "status": "queued",
    "filename": "drive_sample.mp4"
  }
  ```

### 1.5 Session Status & Progress
- **`GET /api/sessions/{session_id}`**
- **Response (`200 OK`):**
  ```json
  {
    "session_id": "sess_20261214_001",
    "status": "processing",
    "progress_pct": 42.5,
    "frames_processed": 510,
    "total_frames": 1200,
    "error": null
  }
  ```

### 1.6 Session Performance Report
- **`GET /api/sessions/{session_id}/report`**
- **Response (`200 OK`):**
  ```json
  {
    "session_id": "sess_20261214_001",
    "duration_sec": 40.0,
    "fps": 30.0,
    "total_frames": 1200,
    "frames_valid_lanes": 1150,
    "average_lane_offset": -0.08,
    "average_left_lane_confidence": 0.91,
    "average_right_lane_confidence": 0.89,
    "lane_keeping_pct": 91.3,
    "time_in_lane_sec": 36.5,
    "time_outside_lane_sec": 3.5,
    "breach_count": 2,
    "breach_events": [
      {
        "event_id": 1,
        "direction": "LEFT",
        "start_frame": 310,
        "end_frame": 362,
        "start_sec": 10.33,
        "end_sec": 12.07,
        "duration_sec": 1.73,
        "peak_offset": -0.68
      }
    ],
    "annotated_video_url": "/api/sessions/sess_20261214_001/video",
    "original_video_url": "/api/sessions/sess_20261214_001/original-video",
    "frame_analysis_url": "/api/sessions/sess_20261214_001/frames",
    "timeline": [
      {"type": "SAFE", "status": "MAINTAINING", "lane_visibility": "LANES_VISIBLE",
       "start_frame": 0, "end_frame": 309, "start_sec": 0.0, "end_sec": 10.3}
    ]
  }
  ```
  Frame-level statistics are computed from each processed frame. The report contains compact timeline intervals; the paged frame endpoint returns lane polylines, confidence, status, visibility, offset, and timestamp without embedding a large frame array in the report.

### 1.7 Annotated Output Video Stream / Download
- **`GET /api/sessions/{session_id}/video`** — Inline annotated `.mp4`; supports HTTP range playback/seek requests.
- **`GET /api/sessions/{session_id}/original-video`** — Inline original uploaded video retained for the lifetime of the session.
- **`GET /api/sessions/{session_id}/frames?start_frame=0&limit=300`** — Returns a bounded page of actual frame analyses; `limit` is 1–1000. Each frame has `frame`, `timestamp_sec`, `status`, `lane_visibility`, `analysis_available`, nullable boundary polylines/confidences/offset, and any unavailable reason.

Video overlays are generated by the shared per-frame inference pipeline: green indicates a reliable lane pair without a breach, red indicates a pipeline breach state, and yellow indicates detector output without reliable paired geometry. No lane geometry is drawn when the detector returns none. Missing geometry resets the offset smoother and closes an active breach event.

---

## 2. WebSocket Protocol (Mode A — Live Camera)

### Endpoint: `WS /ws/live`

#### Client → Server (Frame Packet)
JSON metadata + base64 JPEG (or binary frame with JSON header; finalized in Week 3):
```json
{
  "type": "frame",
  "seq": 42,
  "timestamp_ms": 1734150000123,
  "camera_label": "Logitech USB Camera",
  "width": 640,
  "height": 360,
  "image_b64": "<base64-encoded-jpeg>"
}
```
*Flow control:* Client maintains single-in-flight (or drop-oldest) behavior and never queues unbounded frames.

#### Server → Client (Inference Result)
```json
{
  "type": "result",
  "seq": 42,
  "status": "MAINTAINING",
  "normalized_offset": -0.08,
  "left_lane": [[210, 350], [260, 280], [300, 220]],
  "right_lane": [[450, 350], [400, 280], [355, 220]],
  "lane_center_x": 330,
  "breach_active": false,
  "breach_count": 1,
  "lane_visibility": "LANES_VISIBLE",
  "analysis_available": true,
  "unavailability_reason": null,
  "observation_scope": "lane_detector_output",
  "environment_category": "UNKNOWN",
  "infrastructure": {"classification": "NOT_EVALUATED", "confidence": null, "warnings": []},
  "left_lane_confidence": 0.91,
  "right_lane_confidence": 0.88,
  "lane_keeping": {"status": "MAINTAINING", "normalized_offset": -0.08},
  "latency_ms": 28.4,
  "measured_fps": 14.2,
  "annotated_b64": "<optional-base64-jpeg>"
}
```
Allowed `status` values: `MAINTAINING`, `DRIFTING_LEFT`, `DRIFTING_RIGHT`, `BREACH_LEFT`, `BREACH_RIGHT`, `UNAVAILABLE`.

### Week 3 semantics and limits
- `normalized_offset = (image_center_x - lane_center_x) / (lane_width_px / 2)`. Positive means the image center/vehicle proxy lies to the right of the estimated lane center; approximately -1/+1 reaches the left/right boundary.
- Missing, off-frame, or low-confidence lane pairs return `UNAVAILABLE` and a null offset; no coordinates are fabricated.
- Default drift/breach/release thresholds are 0.20/0.65/0.55. They are demonstration settings, not calibrated physical distances or safety limits.
- The live endpoint accepts one connected stream at a time and one JSON frame packet at a time, with base64 JPEG bytes limited to 5 MB and image dimensions limited to 3840×2160. Clients should keep one request in flight.
- The upload service accepts `.mp4`, `.avi`, `.mov`, `.webm`, enforces `MAX_UPLOAD_MB` (default 200 MB), and processes one video job at a time. A concurrent upload receives `429`. Requests are streamed to disk with bounded chunks; input video frames are limited to 3840×2160.
- Reports can be downloaded as JSON from `/api/sessions/{id}/report` or as a breach-event CSV from `/api/sessions/{id}/report.csv`. CSV columns are event id, direction, start/end frame and seconds, duration, and peak signed offset.
- Validation metrics shown in `/api/model/info` and session reports refer to the Week 2 validation split only. Official TuSimple metrics and supplementary mask metrics remain separate.
- `/api/model/info` identifies the current training domain (`TuSimple highway`) and `adaptation_status` (`baseline_only`). These fields change only when a domain-specific checkpoint is actually trained and validated.
- Lane visibility states: `LANES_VISIBLE`, `PARTIAL_LANES`, `ONE_LANE_VISIBLE`, `LANE_MARKINGS_NOT_VISIBLE`, `INFRASTRUCTURE_AMBIGUITY`, `TEMPORARY_LANE_LAYOUT`, `UNAVAILABLE`. Current baseline emits `LANES_VISIBLE`, `PARTIAL_LANES`, `ONE_LANE_VISIBLE`, or `LANE_MARKINGS_NOT_VISIBLE` based on detector output. A detector returning no line is not confirmation that the real road has no painted marking; `observation_scope` is `lane_detector_output`.
- `analysis_available` is true only when a confidence-qualified left/right pair brackets image center. Otherwise `unavailability_reason` is populated, `normalized_offset` and `lane_keeping` are null, state is `UNAVAILABLE`, and no new breach event is generated. Previously completed breach events remain in session history.
- `environment_category` is `UNKNOWN` and `infrastructure.classification` is `NOT_EVALUATED` until a separately trained and validated component exists. Infrastructure confidence is null and warnings are empty; medians, vegetation, barriers and weather are not inferred by the current lane detector.
- Live WebSocket and image responses include `lane_visibility`, `analysis_available`, `unavailability_reason`, `environment_category`, `infrastructure`, `left_lane_confidence`, `right_lane_confidence`, and nullable `lane_keeping`; legacy fields remain present.
- Video reports add per-state `lane_visibility_counts`, unavailability-reason counts, `analysis_available`, and a nullable `lane_keeping` summary. Legacy numeric summary fields remain but lane time values are null when no frame has supported geometry.
- `MODEL_CARD.md` records the current TuSimple-only evidence. `/api/model/info` includes `evaluation_by_dataset`; Indian entries remain `not_evaluated` until a matching checkpoint and verified test run exist.
