# API Contract

**Version:** 0.1.0 (Week 1 Baseline)  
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
- **Response (`200 OK`):** Returns detected lane polylines, lane-keeping status, normalized offset, and inference latency (`latency_ms`).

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
    "annotated_video_url": "/api/sessions/sess_20261214_001/video"
  }
  ```

### 1.7 Annotated Output Video Stream / Download
- **`GET /api/sessions/{session_id}/video`** — Streams or downloads the annotated `.mp4`.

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
  "latency_ms": 28.4,
  "measured_fps": 14.2,
  "annotated_b64": "<optional-base64-jpeg>"
}
```
Allowed `status` values: `MAINTAINING`, `DRIFTING_LEFT`, `DRIFTING_RIGHT`, `BREACH_LEFT`, `BREACH_RIGHT`, `UNAVAILABLE`.
