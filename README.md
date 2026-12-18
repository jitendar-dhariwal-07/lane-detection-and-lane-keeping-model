# Lane Detection and Lane Keeping Model

**APSI Technologies Internship — Project 3 (Dec 2026 – Jan 2027)**

An end-to-end, real-time **Lane Detection and Lane Keeping** web application backed by a trained deep learning model. The system detects left and right road lane boundaries from driving footage, estimates the vehicle's relative lateral position, groups consecutive lane-breach frames into discrete events, and generates an objective learner-driver performance report.

---

## Core Capabilities

- **Mode A — Live Camera Detection:** Supports both **built-in webcams** and **external USB cameras** (forward-facing road view) streamed via WebSocket to the FastAPI backend for real-time lane detection and lane-keeping status updates.
- **Mode B — Video Upload & Analysis:** Preserves the original upload, processes every frame with the shared inference pipeline, retains timestamped per-frame lane evidence, and returns synchronized original/analyzed playback, state timeline, event seeking, and a downloadable report.
- **No Mock Predictions:** All displayed lane overlays, breach alerts, FPS/latency metrics, and reports come directly from actual model inference outputs.

---

## Technology Stack

- **Frontend:** React, TypeScript, Vite
- **Backend:** Python, FastAPI, Uvicorn, WebSockets
- **Computer Vision:** OpenCV, NumPy, SciPy
- **Deep Learning:** PyTorch (candidate baseline: **UFLDv2 with ResNet-18**, subject to compatibility verification)
- **Optimization:** ONNX Runtime (after validating the PyTorch baseline)
- **Storage:** SQLite / JSON session metadata and reports
- **Primary Dataset:** TuSimple

---

## Repository Structure

```text
├── frontend/          # React + TypeScript + Vite web application
├── backend/           # FastAPI REST & WebSocket server
├── ml/
│   ├── datasets/      # TuSimple loader, preprocessing, train/val/test splits
│   ├── training/      # Model training scripts and configs
│   ├── inference/     # Shared PyTorch / ONNX inference module
│   ├── evaluation/    # Official TuSimple evaluator + supplementary mask evaluator
│   └── lane_keeping/  # Lateral offset, temporal smoothing, breach event grouping
├── models/            # Model metadata & local weights (weights gitignored)
├── reports/           # Weekly internship reports (week1.md – week4.md)
├── tests/             # Automated unit and integration tests
├── docs/              # Planning, setup, and dataset flow documentation
├── ARCHITECTURE.md    # System, ML, and deployment architecture
├── API_CONTRACT.md    # REST & WebSocket API specification
└── TASK_TRACKER.md    # Four-week milestone and task tracker
```

---

## Four-Week Roadmap (Official PDF Milestones)

1. **Week 1 — Environment + Data Pipeline:** Working Python/ML environment, TuSimple data pipeline, and separated evaluation modules (`Accuracy`, `FP`, `FN`, plus supplementary `F1`).
2. **Week 2 — Baseline Lane Detection Model:** Train UFLDv2 (ResNet-18) baseline, save weights, run standalone inference, and document failure cases.
3. **Week 3 — Lane Keeping Metric + Demo:** Define mathematical lane-keeping measure, group consecutive breach frames, and integrate live camera + video upload in the web app.
4. **Week 4 — Evaluation + Handoff:** Final evaluation, `MODEL_CARD.md`, standalone inference package, demo video, and verified online deployment assessment.

## Indian and International Road Adaptation

The current checkpoint remains a TuSimple highway baseline. The normalized Indian-road lane annotation schema and context-stratified TuSimple-protocol evaluator are documented in [docs/INDIAN_ROAD_ADAPTATION.md](docs/INDIAN_ROAD_ADAPTATION.md). Indian-road model performance is not yet validated; the dashboard discloses the current training domain.

See [docs/DATASET_ADAPTATION.md](docs/DATASET_ADAPTATION.md) for the IDD, ILD, and SIDDI source/annotation review and CVAT conversion flow. IDD scene segmentation is not lane ground truth; ILD annotations require review because published labeling may include dividers as lanes. Current lane-only inference does not classify infrastructure. See [MODEL_CARD.md](MODEL_CARD.md) for measured baseline evidence and limitations.

---

## Local Development Setup

See [docs/ENVIRONMENT_SETUP.md](docs/ENVIRONMENT_SETUP.md) for full prerequisite checks (including Python 3.11/3.12 vs. 3.14 wheel verification and NVIDIA Quadro T2000 CUDA setup).

1. **Backend (Terminal 1):**
   ```powershell
   # Activate virtual environment and start FastAPI
   uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
   ```
2. **Frontend (Terminal 2):**
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
