# Task Tracker — APSI Internship Project 3

**Repository:** `jitendar-dhariwal-07/lane-detection-and-lane-keeping-model`  
**Branches:**
- `main` — Protected baseline / reviewed merges only
- `feat/week1-planning` — Antigravity (Architecture, Docs, Coordination, Frontend Planning)
- `feat/week1-ml-pipeline` — OpenAI Codex (Python Env, TuSimple Pipeline, Evaluators, Backend/ML)

---

## Milestone Overview

| Week | Official Milestone | Status |
| :--- | :--- | :--- |
| **Week 1** | Environment + Data Pipeline (`Accuracy`, `F1`, `FP`, `FN`) | `In Progress` |
| **Week 2** | Baseline Lane Detection Model (UFLDv2 ResNet-18 + failure analysis) | `Pending` |
| **Week 3** | Lane Keeping Metric + Demo (Live Camera + Video Upload Web App) | `In Review` |
| **Week 4** | Evaluation + Handoff (`MODEL_CARD.md`, weights, demo video, deployment check) | `Pending` |

## Current continuation — Indian-road adaptation

- Latest video review upgrade: video-first upload/review flow, synchronized original/annotated playback, paged per-frame lane/status telemetry, clickable status/event timeline, and status-driven overlay colors are implemented on `feat/multi-region-road-adaptation`. Original uploads are retained for session playback; frame records are indexed JSONL so large sessions can be paged. UI/API contract and focused integration checks are updated. Real checkpoint/dataset validation is still outstanding.

- Latest completed implementation stage: Week 4 branch's dashboard redesign, merged to `main` (`6ebc0f7`). The Week 4 handoff artifacts and deployment assessment remain incomplete.
- Current work branch: `feat/multi-region-road-adaptation`, based on the pushed `feat/indian-road-adaptation` foundation. Adds sequence-tagged CVAT conversion, source-size-aware training targets, condition/context evaluation helpers, explicit availability states and backend/frontend reporting.
- `MODEL_CARD.md`, `docs/DATASET_ADAPTATION.md`, and `docs/INDIAN_ROAD_ADAPTATION.md` describe provenance, license checks, and limitations. No Indian data or Indian-trained weights are present; infrastructure recognition and Indian performance remain unvalidated.
- Remaining: independently review licenses and converter output, run the row-anchor trainer with source datasets, hold out sequence-level test sets, compare both architecture options (including RAM/latency/model size), then publish verified per-dataset and per-condition results.

---

## Week 1 Task Breakdown

| ID | Task | Owner | Branch | Acceptance Criteria | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **W1-01** | Initialize GitHub repo (`main` baseline docs + `.gitignore`) | Antigravity | `main` | `main` pushed with `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `TASK_TRACKER.md`, `.gitignore` | `Done` |
| **W1-02** | Organize project directory structure & Week 1 planning docs | Antigravity | `feat/week1-planning` | Folder layout, `.env.example`, `docs/PROJECT_PLAN.md`, `docs/ENVIRONMENT_SETUP.md`, `docs/TUSIMPLE_DATA_FLOW.md`, `CHANGELOG.md` pushed & PR opened | `Done` |
| **W1-03** | Verify Python (3.11/3.12 vs 3.14), PyTorch, CUDA (Quadro T2000), OpenCV, ONNX Runtime | Codex | `feat/week1-ml-pipeline` | `torch`, `cv2`, `onnxruntime` import cleanly; CUDA detects Quadro T2000; `requirements.txt` pinned | `Done` |
| **W1-04** | Implement TuSimple dataset loader, preprocessing & deterministic `train`/`val`/`test` splits | Codex | `feat/week1-ml-pipeline` | Parses TuSimple JSONs, generates split manifests, saves visual overlay sanity-check images, passes `pytest` | `In Progress` |
| **W1-05** | Implement separated evaluators: `tusimple_eval.py` (official `Accuracy`, `FP`, `FN`) & `mask_eval.py` (supplementary `F1`, `Precision`, `Recall`, `FP`, `FN`) | Codex | `feat/week1-ml-pipeline` | Unit tests pass on perfect, shifted, empty, and noisy synthetic predictions | `Done` |
| **W1-06** | Run pipeline sanity test & compile `reports/week1.md` + supervisor email | Both | Review / `main` | Sanity test runs end-to-end on validation split (clearly labeled as sanity test, not model accuracy); `reports/week1.md` complete | `In Progress` |

### Codex Week 1 Notes — 2026-12-14
- W1-03: Python 3.14.3, all pinned package imports, and a real CUDA tensor matrix operation on the Quadro T2000 succeeded.
- W1-04: Loader, preprocessing, clip-grouped deterministic split manifests, and overlay utility are implemented and synthetic fixture tests pass. No TuSimple dataset is configured locally, so real labeled images/manifests have not been generated.
- W1-05: Both isolated evaluators and 16 automated test cases pass in the project `.venv`.
- W1-06: Synthetic evaluator outputs, execution log, pytest output, and a clearly labeled synthetic overlay are saved under `reports/`. No validation-set metric is available.
