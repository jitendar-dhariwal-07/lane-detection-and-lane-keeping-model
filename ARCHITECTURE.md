# System Architecture

**Project:** Lane Detection and Lane Keeping Model (APSI Internship — Project 3)  
**Primary Dataset:** TuSimple  
**Candidate Baseline Model:** UFLDv2 with ResNet-18 (subject to implementation and compatibility verification)

---

## 1. Architectural Principles

1. **Single Shared Inference Core:** Mode A (Live Camera) and Mode B (Video Upload) execute the exact same `ml/inference/` and `ml/lane_keeping/` pipeline.
2. **No Mock Data:** Every lane overlay, lateral offset, breach event, and FPS/latency reading is derived from actual model outputs and measured execution timings.
3. **Strict Module Separation:** Frontend, backend API, ML training/evaluation, and lane-keeping logic are independently maintainable.
4. **Local-First Execution:** Designed to run completely on a 16 GB RAM laptop with an NVIDIA Quadro T2000 (4 GB VRAM) without paid APIs.
5. **Evidence-Gated Multi-Region Support:** Lane availability is explicit; scene/infrastructure classes are unknown until a separately validated model exists. Dataset-specific metrics and data terms remain separate.

---

## 2. High-Level Component Diagram

```text
[React + TypeScript + Vite Frontend]
   ├── Mode A: Live Camera (Built-in / External USB via getUserMedia)
   │      └── WebSocket (/ws/live) ──────────────────────┐
   └── Mode B: Video Upload & Reports                     │
          └── REST API (/api/videos/*, /api/sessions/*) ──┼──▶ [FastAPI + Uvicorn Backend]
                                                          │        │
                                                          │        ▼
                                                          │   [Shared ML Core]
                                                          │    ├── ml/inference/ (PyTorch -> ONNX Runtime)
                                                          │    └── ml/lane_keeping/ (Offset + Event Grouping)
                                                          │        │
                                                          │        ▼
                                                          └── [SQLite / JSON + Local Video Storage]
```

---

## 3. Data & Evaluation Architecture (Week 1)

### Primary Dataset: TuSimple
- **Format:** 1280×720 highway frames with JSON row-wise lane polylines (`lanes`, `h_samples`, `raw_file`).
- **Storage Rule:** Raw TuSimple archives and extracted frames are stored outside OneDrive and excluded from Git via `.gitignore`.
- **Splits:** Deterministic `train` / `val` / `test` manifest files generated in `ml/datasets/`.

### Separated Evaluation Protocols (`ml/evaluation/`)
1. **Official TuSimple Evaluator (`tusimple_eval.py`):**
   - Computes **Accuracy**, **False Positives (FP)**, and **False Negatives (FN)** using TuSimple's official row-wise horizontal tolerance and lane-matching rules.
2. **Supplementary Mask-Based Evaluator (`mask_eval.py`):**
   - Computes **F1**, **Precision**, **Recall**, **FP**, and **FN** on rasterized lane masks.
   - Explicitly documented as a **supplementary mask-based module**, not as the official CULane protocol.

---

## 4. Lane Keeping & Breach Event Grouping (`ml/lane_keeping/`)

- **Camera Assumption:** Forward-facing road view from an uncalibrated monocular camera. Lateral position is expressed as a **normalized ratio of detected lane width** (`-1.0` to `+1.0` relative to lane center), not calibrated real-world meters.
- **States:** `MAINTAINING`, `DRIFTING_LEFT`, `DRIFTING_RIGHT`, `BREACH_LEFT`, `BREACH_RIGHT`, `UNAVAILABLE`.
- **Consecutive-Frame Event Grouping:** Temporal smoothing + minimum frame persistence groups consecutive breached frames into a single discrete breach event (`start_frame`, `end_frame`, `duration_sec`, `direction`, `peak_offset`), preventing single-frame jitter from inflating breach counts.

---

## 5. Processing Pipelines

### Mode A — Live Camera (`WebSocket /ws/live`)
- Frontend enumerates video input devices (`enumerateDevices`) so the user can choose either the **built-in webcam** or an **external USB camera**.
- Frames are resized/compressed (e.g., `640×360` JPEG) and sent with single-in-flight / drop-oldest backpressure so no unbounded queue builds up.
- Backend returns lane coordinates/status, optional annotated frame, and **actual measured FPS and inference latency**.

### Mode B — Video Upload (`POST /api/videos/analyze`)
- Frontend validates format (`.mp4`, `.avi`, `.mov`, `.webm`) and file size before upload.
- Backend creates a `session_id` and runs frame-by-frame processing in a non-blocking background worker.
- Preserves the uploaded source video and produces a browser-served annotated MP4.
- Writes compact per-frame JSONL analysis with a byte-offset index; `/api/sessions/{id}/frames` returns bounded timestamped pages for playback synchronization.
- Report includes frame-derived metrics and compressed safe/drifting/breach/uncertain timeline intervals. Frontend original and annotated players synchronize seeking and playback, and timeline events seek both tracks.
- Overlay colors are drawn from per-frame model output and lane-keeping state. Unreliable geometry is shown as uncertain; absent detections do not create lane lines or departure events.

---

## 6. Deployment Strategy

- **Local (Primary):** FastAPI (`uvicorn`) on port `8000` + React (`vite`) on port `5173`.
- **Online (Week 4 Verification):** Hosting provider selection is deferred until Week 4 benchmarking of free-tier **RAM, CPU, persistent storage, WebSocket support, timeouts, and measured inference FPS**. If free cloud compute cannot sustain real-time live inference, the frontend and feasible endpoints will be deployed with a clearly documented live-inference limitation while preserving full local functionality.

## 7. Multi-region adaptation boundaries

- Current inference remains UFLDv2 trained on TuSimple. A valid offset requires a confidence-qualified left/right pair bracketing image center; otherwise the API returns null offset, `UNAVAILABLE`, and a reason, and the event tracker closes the active interval.
- Detector non-output is tagged `LANE_MARKINGS_NOT_VISIBLE` with `observation_scope=lane_detector_output`; this is not a scene-level claim that painted markings are absent. Scene category remains `UNKNOWN`.
- Infrastructure is not classified by the current model. API and UI return `NOT_EVALUATED`; dividers, curbs, vegetation, barriers and temporary separators are never fabricated from lane output.
- Candidate architecture A keeps UFLDv2 and adds a separate road/infrastructure model. Candidate B is multi-task. Neither has been benchmarked here; keep the working checkpoint until quality, latency, RAM/VRAM, and model-size comparisons are measured on sequence-disjoint conditions.
- Normalized CVAT polyline labels, source dimensions, verified condition tags and sequence IDs feed the same row-anchor trainer. TuSimple official scores are computed only on TuSimple validation rows. Indian lane scores remain not evaluated until verified labels and checkpoint results exist.
