# Project Plan — APSI Internship Project 3

**Project:** Lane Detection and Lane Keeping Model  
**Duration:** 4 Weeks (Dec 2026 – Jan 2027)  
**Primary Source of Truth:** Official APSI Internship Project 3 Statement PDF

---

## 1. Four-Week Official Milestones

### Week 1 — Environment + Data Pipeline
- Verify Python, PyTorch, CUDA (NVIDIA Quadro T2000, 4 GB VRAM), OpenCV, and ONNX Runtime compatibility.
- Set up TuSimple dataset loading, preprocessing, and deterministic `train` / `val` / `test` splits.
- Implement separated evaluation modules:
  - Official TuSimple evaluator (`Accuracy`, `FP`, `FN`).
  - Supplementary mask-based evaluator (`F1`, `Precision`, `Recall`, `FP`, `FN`).
- Run a pipeline sanity test (clearly labeled as a sanity test, not model performance) and publish `reports/week1.md`.

### Week 2 — Baseline Lane Detection Model
- Train **UFLDv2 with ResNet-18** on TuSimple (subject to implementation/compatibility verification).
- Save model weights, implement standalone inference script, and evaluate on validation/test splits using Week 1 metrics.
- Analyze failure cases (shadows, curves, lighting, faded/occluded markings) and publish `reports/week2.md`.

### Week 3 — Lane Keeping Metric + Demo
- Define mathematical lane-keeping metric (normalized lateral offset from uncalibrated forward-facing camera).
- Implement temporal smoothing and consecutive-frame breach event grouping (`ml/lane_keeping/`).
- Integrate shared inference core into FastAPI REST + WebSocket backend and React + TypeScript + Vite frontend (Mode A: built-in & USB live camera; Mode B: video upload & report).
- Publish `reports/week3.md`.

### Week 4 — Evaluation + Handoff
- Final model evaluation, inference FPS/latency benchmarking, and ONNX Runtime optimization check.
- Verify online deployment feasibility (free-tier RAM, CPU, storage, WebSocket support, inference speed) before selecting any host.
- Finalize `MODEL_CARD.md`, `README.md`, standalone inference package, documented limitations, demo video, and `reports/week4.md`.

---

## 2. Collaboration & Branching Protocol

- **Antigravity (`feat/week1-planning`, frontend & coordination):** Architecture, API contract, project organization, React/TS UI, documentation, and weekly reports.
- **OpenAI Codex (`feat/week1-ml-pipeline`, Python/ML & backend):** Environment setup, `ml/` modules, FastAPI endpoints/WebSockets, and `pytest` suites.
- **Rules:** Never edit the same files simultaneously, never push feature work directly to `main`, and merge only via reviewed Pull Requests.
