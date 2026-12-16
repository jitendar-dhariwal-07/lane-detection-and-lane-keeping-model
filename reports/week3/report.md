# Week 3 — Lane Keeping Metric + Demo

## Status and scope

The shared lane-keeping pipeline and FastAPI API are implemented on `feat/week3-lane-keeping-demo`. The CSV report endpoint is an additive API contract change in `API_CONTRACT.md`. The repository has no frontend application code beyond `.env.example` placeholders, so this work delivers the API and runnable inference scripts rather than a browser interface. No live camera device was available for a hardware camera check.

This is an engineering demonstration. The offset is image-space and uncalibrated; thresholds are not safety limits. The reported `lane_keeping_pct` describes the demo state machine over frames with valid geometry. It is not a validated road-safety measure.

## Geometry and behavior

- `normalized_offset = (image_center_x - lane_center_x) / (lane_width_px / 2)` at 75% of image height. Positive means the image center, used as a vehicle proxy, is right of the estimated lane center.
- The estimator selects a confidence-qualified pair of lane polylines that brackets image center and has a plausible width. Missing or unreliable geometry produces `UNAVAILABLE` and a null offset.
- Default state thresholds are drift 0.20, breach 0.65, release 0.55. EMA smoothing uses a 0.20 second time constant and resets on missing geometry or a gap over 0.50 seconds. Backend values are configurable through `backend/.env.example` variables.
- Consecutive breach frames are grouped; unavailable geometry closes the open event. Each live connection/video job owns independent smoothing and event state.

## Actual model run

The actual Week 2 checkpoint at `C:\datasets\tusimple\runs\week2_refined\best.pt` was loaded on CUDA and run on the 20-frame real TuSimple smoke clip at `C:\datasets\tusimple\video_smoke_source.mp4`.

- 20/20 frames had a selected lane pair; the short clip produced no breach event.
- Mean model forward latency: **13.50 ms/frame**. End-to-end processing rate, including decode and overlay: **17.72 FPS** for 30 FPS source footage.
- Peak CUDA allocation: **766.4 MB**; peak reserved: **822.0 MB**, below the Quadro T2000's 4 GB limit.
- Windows reported 15.78 GB total RAM, 1.37 GB available and 91% memory load during the run. The backend therefore permits one live stream and one active upload job, decodes videos sequentially, and writes uploads/output to disk.
- A cold single-image example took 313.35 ms including first-use overhead; warmed image examples were about 10.79–15.05 ms.
- The real-model API smoke exercised WebSocket and uploaded-video routes: the first WebSocket frame took 518.54 ms including warmup; the 20-frame upload completed at 14.00 FPS with 22.16 ms mean model latency. JSON, CSV, and annotated video retrieval all returned successfully.

Real annotated outputs and machine-readable results:

- [20-frame annotated video](week3_annotated.mp4) (generated locally; ignored by Git because it is large media)
- [Run report JSON](run_report.json)
- [Breach event CSV](breach_events.csv)
- Actual model output examples: [curved road](examples/failure_01_week3.jpg), [shadow and vehicles](examples/failure_02_week3.jpg), [interchange lane assignment](examples/failure_03_week3.jpg), and [clearer highway examples](examples/strong_04_week3.jpg), [example 2](examples/strong_05_week3.jpg), [example 3](examples/strong_06_week3.jpg).

The interchange example generated `BREACH_LEFT` at -0.653, but visual review shows poor lane assignment. This is a false demo breach, not ground truth vehicle position. Curved-road and vehicle/shadow examples retain the Week 2 failure patterns. The available sample does not clearly cover glare or faded markings, so those cases remain unverified. These outputs are actual checkpoint predictions, not synthetic overlays.

Week 2 validation metrics are included for model context only: official TuSimple Accuracy 0.7196, FP 0.2132, FN 0.2390; supplementary mask F1 0.5464. Week 3 did not rerun an accuracy evaluation, and the 20-frame sample is not a test set.

## API and resource controls

- `GET /api/health`, `GET /api/model/info`, `POST /api/infer/image`
- `WS /ws/live`: base64 JPEG up to 5 MB and 3840×2160, one active connection, one frame request at a time.
- `POST /api/videos/analyze`: `.mp4`, `.avi`, `.mov`, `.webm`, default 200 MB cap; one active job. Uploads are streamed in bounded chunks to disk. Video frame dimensions are capped at 3840×2160.
- `GET /api/sessions/{id}`, `/report`, `/report.csv`, `/video`
- The last 49 completed/failed session records are retained in memory; old generated files are removed as new sessions arrive.

The added CSV route exports breach-event rows and is defined in the Week 3 API contract. JSON remains the detailed session summary.

## Reproduction

Run commands from the repository root in PowerShell:

```powershell
$env:MODEL_WEIGHTS_PATH = 'C:/datasets/tusimple/runs/week2_refined/best.pt'
$env:DEVICE = 'auto'
$env:STORAGE_DIR = 'storage'
$env:MAX_UPLOAD_MB = '200'
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets --ws-max-size 7340032
```

For live frames, connect to `ws://127.0.0.1:8000/ws/live` and send the frame packet documented in `API_CONTRACT.md`. Keep one packet in flight.

Upload a recorded video using the documented `POST /api/videos/analyze`; poll `/api/sessions/{id}` and retrieve `/report`, `/report.csv`, and `/video` when status is `completed`.

Recreate the actual pipeline sample:

```powershell
.\.venv\Scripts\python.exe scripts\run_week3_demo.py --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --video C:\datasets\tusimple\video_smoke_source.mp4 --output-dir reports\week3
```

Recheck actual REST, WebSocket and video-upload endpoints against the checkpoint:

```powershell
.\.venv\Scripts\python.exe scripts\verify_week3_api.py --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --video C:\datasets\tusimple\video_smoke_source.mp4
```

## Tests and limitations

Full suite: **40 passed** in 30.58 seconds. One Starlette deprecation warning notes that its TestClient is moving from `httpx` to `httpx2`; it did not affect the result. Tests cover geometry/sign convention, confidence rejection, smoothing, event grouping, state hysteresis, streamed multipart limits, HTTP image/video/report/CSV routes, and WebSocket frame handling. The real-checkpoint API smoke run returned an actual WebSocket prediction, processed all 20 uploaded video frames, and retrieved JSON, CSV, and annotated video successfully.

The model can still make high-confidence lane-assignment errors, as shown in `failure_03_week3.jpg`; monocular image offset is not a calibrated physical vehicle offset. No live camera device or frontend app was present. Glare/faded-marking behavior and real-device camera throughput remain unverified. Inference is sequential and works on CPU fallback, but performance will be lower on CPU.


---

## Frontend & System Integration (Antigravity — 2026-12-14)

- **Frontend App (`frontend/src/`):** Implemented React + TypeScript + Vite dashboard (`App.tsx`, `LiveCameraPanel.tsx`, `VideoUploadPanel.tsx`, `ModelInfoPanel.tsx`, `LaneStatusBadge.tsx`, `OffsetGauge.tsx`, `api/client.ts`, `api/types.ts`) strictly aligned with `API_CONTRACT.md` v0.2.0.
- **Mode A (Live Camera):** Supports built-in and external USB camera selection via `enumerateDevices()`, permission/disconnect error handling, Start/Stop/Reconnect controls, single-in-flight `WS /ws/live` frame streaming, and real backend-returned `measured_fps`, `latency_ms`, `normalized_offset`, and `status`.
- **Mode B (Video Upload):** Validates `.mp4`, `.avi`, `.mov`, `.webm` (max 200 MB), handles `429` busy responses, polls `GET /api/sessions/{id}`, renders annotated video playback (`/video`), breach timeline cards, and JSON/CSV report downloads.
- **Mocked UI Tests (`vitest`):** `6 passed` in `frontend/src/App.test.tsx`; TypeScript (`tsc -b`) and Vite production build (`vite build`) succeeded.
- **Live Backend + Frontend Verification:** Verified `http://127.0.0.1:5173` (Vite), `http://127.0.0.1:8000/api/health` (`pytorch-cuda`, `model_loaded: true`), `/api/model/info`, CORS preflight for `http://localhost:5173`, and backend `pytest` (`40 passed`).
- **Pending Manual Check:** Automated Chrome screenshot capture could not attach because Chrome remote debugging (`chrome://inspect/#remote-debugging`) was not enabled; live servers are ready at `http://localhost:5173` and `http://localhost:8000` for visual inspection and live camera testing.
