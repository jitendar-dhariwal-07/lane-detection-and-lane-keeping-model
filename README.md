# LaneGuard

**APSI Technologies Internship — Project 3**

LaneGuard is a local-first lane-detection and lane-keeping engineering prototype. A trained UFLDv2-style model predicts lane lines from an image or video. A shared backend pipeline estimates image-space lane offset, classifies lane-keeping state, groups consecutive breach frames, and returns annotated media and session reports.

It is a demonstration and evaluation project. It does not control a vehicle, provide autonomous steering, or measure calibrated physical distance.

## Capabilities and architecture

- React, TypeScript, and Vite dashboard for live-camera and recorded-video workflows.
- FastAPI REST and WebSocket backend.
- PyTorch inference with CUDA when available and CPU fallback.
- One `LanePredictor` and lane-keeping pipeline shared across standalone inference, REST, WebSocket, and video processing.
- Existing official TuSimple evaluator (`Accuracy`, `FP`, `FN`) and separate supplementary mask evaluator (`Precision`, `Recall`, `F1`, pixel `FP`, pixel `FN`).
- JSON and CSV session reports, with an annotated MP4 output.

```text
frontend/                 React + TypeScript dashboard
backend/app/main.py       REST, WebSocket and video session API
ml/models/                UFLDv2-style ResNet-18 model and checkpoint loader
ml/datasets/              TuSimple annotations, preprocessing and split utilities
ml/training/              Reproducible baseline training
ml/inference/             Shared checkpoint-backed inference
ml/evaluation/            Official TuSimple and supplementary mask evaluators
ml/lane_keeping/          Offset, smoothing, state machine and breach grouping
scripts/                  Training, inference, evaluation and API smoke commands
tests/                    Backend and ML automated tests
reports/                  Week 1–4 evidence and handoff reports
```

See [ARCHITECTURE.md](ARCHITECTURE.md), [API_CONTRACT.md](API_CONTRACT.md), and [docs/ENVIRONMENT_SETUP.md](docs/ENVIRONMENT_SETUP.md) for detailed contracts and environment notes.

## Environment and data

Use the repository `.venv` and `frontend` dependencies. The verified machine used Windows, Python 3.14.3, PyTorch 2.15.0+cu132, torchvision 0.29.2+cu132, and a CUDA-capable NVIDIA Quadro T2000. The application can select CPU if CUDA is unavailable; CPU speed is lower. Do not reinstall packages if the existing environment is healthy.

The evaluation dataset is a public TuSimple training-set mirror extracted outside the repository at `C:\datasets\tusimple`. The deterministic seed-42 clip-grouped split uses 2,900 train, 362 validation, and 364 reserved train-source examples. The official TuSimple test split was not used. Dataset preparation and provenance are in [reports/week2/report.md](reports/week2/report.md) and [docs/TUSIMPLE_DATA_FLOW.md](docs/TUSIMPLE_DATA_FLOW.md).

## Indian and International Road Adaptation

The current checkpoint remains a TuSimple highway baseline. The normalized Indian-road lane annotation schema and context-stratified TuSimple-protocol evaluator are documented in [docs/INDIAN_ROAD_ADAPTATION.md](docs/INDIAN_ROAD_ADAPTATION.md). Indian-road model performance is not yet validated; the dashboard discloses the current training domain.

See [docs/DATASET_ADAPTATION.md](docs/DATASET_ADAPTATION.md) for the IDD, ILD, and SIDDI source/annotation review and CVAT conversion flow. IDD scene segmentation is not lane ground truth; ILD annotations require review because published labeling may include dividers as lanes. Current lane-only inference does not classify infrastructure. See [MODEL_CARD.md](MODEL_CARD.md) for measured baseline evidence and limitations.

---

Set paths for the current PowerShell session (the backend reads environment variables; copying `.env.example` alone does not load it):

```powershell
$env:TUSIMPLE_ROOT = 'C:\datasets\tusimple'
$env:MODEL_WEIGHTS_PATH = 'C:\datasets\tusimple\runs\week2_refined\best.pt'
$env:DEVICE = 'auto'
$env:STORAGE_DIR = 'storage'
```

The checkpoint is local and ignored by Git. It is not bundled in this repository. Keep dataset archives, extracted data, virtual environments, and model weights out of Git.

## Reproduce training and evaluation

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m ml.training.train `
  --root C:\datasets\tusimple\extracted\TUSimple\train_set `
  --train-manifest C:\datasets\tusimple\manifests\train.jsonl `
  --val-manifest C:\datasets\tusimple\manifests\val.jsonl `
  --output-dir C:\datasets\tusimple\runs\week2_refined

.\.venv\Scripts\python.exe scripts\evaluate_week2.py `
  --root C:\datasets\tusimple\extracted\TUSimple\train_set `
  --manifest C:\datasets\tusimple\manifests\val.jsonl `
  --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt `
  --output reports\week4\validation.json
```

The checked-in config is [configs/week2_tusimple.json](configs/week2_tusimple.json). The Week 2 run trained five epochs with seed 42, batch size 2, SGD, learning rate 0.003, and AMP disabled. Training is not needed to run inference when the existing checkpoint is available.

## Standalone inference

The same script accepts an image or recorded video and writes annotated output:

```powershell
.\.venv\Scripts\python.exe scripts\infer.py `
  --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt `
  --input path\to\road.jpg --output reports\week4\road_annotated.jpg

.\.venv\Scripts\python.exe scripts\infer.py `
  --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt `
  --input path\to\drive.mp4 --output reports\week4\drive_annotated.mp4
```

## Start the application

Terminal 1, repository root:

```powershell
$env:MODEL_WEIGHTS_PATH = 'C:\datasets\tusimple\runs\week2_refined\best.pt'
$env:DEVICE = 'auto'
$env:STORAGE_DIR = 'storage'
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets --ws-max-size 7340032
```

Terminal 2:

```powershell
cd frontend
npm install
npm run dev
```

The frontend defaults to `http://localhost:8000` for REST and WebSocket calls. Override with `VITE_API_URL` and `VITE_WS_URL` in the frontend environment when needed. Open the Vite URL printed in the terminal. For live camera, allow browser camera access and select a camera; a forward-facing road view is required for meaningful predictions. Alternatively, use Mode B to upload a recorded video and download its JSON/CSV report or annotated output.

## API and testing

The backend exposes `/api/health`, `/api/model/info`, `/api/infer/image`, `/api/videos/analyze`, `/api/sessions/{id}`, `/api/sessions/{id}/report`, `/api/sessions/{id}/report.csv`, `/api/sessions/{id}/video`, and `/ws/live`. Request/response details and limits are in [API_CONTRACT.md](API_CONTRACT.md).

Run backend/ML tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run frontend tests and production build:

```powershell
cd frontend
npm test -- --reporter=dot
npm run build
```

## Current evaluation and limitations

Fresh validation on the 362-image seed-42 validation split measured official TuSimple Accuracy **0.7196**, FP **0.2132**, FN **0.2390**. The separate supplementary mask evaluator measured Precision **0.5451**, Recall **0.5477**, F1 **0.5464** (3 px tolerance). These scores are not interchangeable. Full settings, raw values, measured latency and integration evidence are in [reports/week4/report.md](reports/week4/report.md) and [reports/week4/validation.json](reports/week4/validation.json).

The checkpoint is a five-epoch highway baseline with known curved-road, occlusion/shadow, and adjacent-lane assignment failures. Glare and strongly faded markings are not represented in the selected validation examples. Offset is an uncalibrated image-space ratio, not metres. A 20-frame annotated sample video is available at `reports/week3/week3_annotated.mp4`; it is genuine model output but too short to serve as a polished presentation video. No physical camera workflow or deployment to a hosted service has been verified.
