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
| **Week 3** | Lane Keeping Metric + Demo (Live Camera + Video Upload Web App) | `Pending` |
| **Week 4** | Evaluation + Handoff (`MODEL_CARD.md`, weights, demo video, deployment check) | `Pending` |

---

## Week 1 Task Breakdown

| ID | Task | Owner | Branch | Acceptance Criteria | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **W1-01** | Initialize GitHub repo (`main` baseline docs + `.gitignore`) | Antigravity | `main` | `main` pushed with `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `TASK_TRACKER.md`, `.gitignore` | `In Progress` |
| **W1-02** | Organize project directory structure & Week 1 planning docs | Antigravity | `feat/week1-planning` | Folder layout, `.env.example`, `docs/PROJECT_PLAN.md`, `docs/ENVIRONMENT_SETUP.md`, `docs/TUSIMPLE_DATA_FLOW.md`, `CHANGELOG.md` pushed & PR opened | `Pending` |
| **W1-03** | Verify Python (3.11/3.12 vs 3.14), PyTorch, CUDA (Quadro T2000), OpenCV, ONNX Runtime | Codex | `feat/week1-ml-pipeline` | `torch`, `cv2`, `onnxruntime` import cleanly; CUDA detects Quadro T2000; `requirements.txt` pinned | `Pending` |
| **W1-04** | Implement TuSimple dataset loader, preprocessing & deterministic `train`/`val`/`test` splits | Codex | `feat/week1-ml-pipeline` | Parses TuSimple JSONs, generates split manifests, saves visual overlay sanity-check images, passes `pytest` | `Pending` |
| **W1-05** | Implement separated evaluators: `tusimple_eval.py` (official `Accuracy`, `FP`, `FN`) & `mask_eval.py` (supplementary `F1`, `Precision`, `Recall`, `FP`, `FN`) | Codex | `feat/week1-ml-pipeline` | Unit tests pass on perfect, shifted, empty, and noisy synthetic predictions | `Pending` |
| **W1-06** | Run pipeline sanity test & compile `reports/week1.md` + supervisor email | Both | Review / `main` | Sanity test runs end-to-end on validation split (clearly labeled as sanity test, not model accuracy); `reports/week1.md` complete | `Pending` |
