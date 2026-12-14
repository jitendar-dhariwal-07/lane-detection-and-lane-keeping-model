# Week 1 Handoff — Lane Detection and Lane Keeping

**Date:** 2026-12-14  
**Branch:** `feat/week1-ml-pipeline`  
**Scope:** Environment, TuSimple pipeline, evaluators, and a synthetic pipeline sanity check. No model training was started.

## 1. Completed work

- Implemented TuSimple JSONL parsing and validation, path-safe image lookup, image loading/resizing, lane-coordinate scaling, and ground-truth overlays in `ml/datasets/`.
- Implemented deterministic train/validation/test manifests grouped by clip directory to prevent frames from the same clip crossing splits.
- Implemented the official TuSimple evaluation procedure separately from the supplementary mask evaluator. The TuSimple module follows the benchmark's angle-adjusted point tolerance, `0.85` lane match rule, lane-count/runtime limits, and per-image macro averaging. The mask evaluator reports precision, recall, F1, and unmatched foreground pixels; it is not called CULane evaluation.
- Added environment and dataset preparation scripts, project dependency pins, setup guidance, and automated tests.
- Added reproducible synthetic metrics, a run log, pytest output, and a synthetic ground-truth overlay.

## 2. Environment verification

- Python: **3.14.3**, executable `C:\Python314\python.exe`.
- GPU: **NVIDIA Quadro T2000 with Max-Q Design**, 4 GB VRAM. `nvidia-smi` reports driver **596.71** and CUDA **13.2**.
- Pre-existing global environment imports: OpenCV **5.1.0.95**, NumPy **2.5.5**, ONNX Runtime **1.32.0**, FastAPI **0.138.0**, Uvicorn **0.40.0**, pytest **9.2.0**.
- Initially absent from the global environment: PyTorch, torchvision, SciPy.
- A repository-local `.venv` was created (ignored by Git). The pinned install completed after a download timeout and resume. All required imports succeeded, and `scripts/verify_environment.py --require-cuda` completed a real CUDA matrix multiplication on the detected Quadro T2000. Full output is saved in `reports/week1_environment.log`.
- Installed pins: PyTorch **2.15.0+cu132**, torchvision **0.29.2+cu132**, OpenCV **5.1.0.95**, NumPy **2.5.5**, SciPy **1.17.0**, ONNX Runtime **1.32.0**, FastAPI **0.138.0**, Uvicorn **0.40.0**, pytest **9.2.0**. `pip check` reports no broken requirements. Install output is recorded in `reports/week1_install.log`; package consistency output is in `reports/week1_dependencies.log`.
- ONNX Runtime reports `AzureExecutionProvider` and `CPUExecutionProvider`; PyTorch CUDA is the verified GPU runtime. ONNX CUDA execution is not enabled in this environment.
- No `TUSIMPLE_ROOT` is configured, and `C:\datasets\tusimple` is absent. Real data loading and validation evaluation could not be run.

## 3. Test results

Command: `.venv\Scripts\python.exe -m pytest -q`

Result: **16 passed** in the pinned project environment. Full output is saved in `reports/week1_pytest.log`.

Covered parsing and malformed annotations, resize/overlay generation, path traversal rejection, deterministic/disjoint clip-level manifests, perfect/shifted/missing/extra/empty/noisy TuSimple predictions, official lane-count/runtime limits, and perfect/shifted/missing/extra/empty/noisy masks.

## 4. Synthetic sanity results

Command: `python scripts/week1_sanity.py`

These deterministic fixtures are **pipeline checks only**, not trained-model results or TuSimple validation metrics.

- TuSimple-style accuracy: **1.0000**
- TuSimple false positives: **0.3333** (one unmatched lane among three predictions)
- TuSimple false negatives: **0.0000**
- Supplementary mask precision: **0.8838**
- Supplementary mask recall: **1.0000**
- Supplementary mask F1: **0.9383**
- Supplementary mask false positives / false negatives: **519 / 0 pixels**

Outputs: `reports/week1_sanity.json`, `reports/week1_sanity.log`, and `reports/week1_synthetic_overlay.png`.

## 5. Files added or changed

- `requirements.txt`
- `.gitignore` — scoped dataset ignores so `ml/datasets/` source remains trackable.
- `docs/ML_ENVIRONMENT_VERIFICATION.md`
- `ml/datasets/__init__.py`, `ml/datasets/tusimple.py`, `ml/datasets/prepare.py`
- `ml/evaluation/__init__.py`, `ml/evaluation/tusimple_eval.py`, `ml/evaluation/mask_eval.py`
- `scripts/verify_environment.py`, `scripts/prepare_tusimple.py`, `scripts/week1_sanity.py`
- `tests/test_tusimple_pipeline.py`, `tests/test_tusimple_eval.py`, `tests/test_mask_eval.py`
- `reports/week1_sanity.json`, `reports/week1_sanity.log`, `reports/week1_pytest.log`, `reports/week1_synthetic_overlay.png`
- `reports/week1_environment.log`, `reports/week1_install.log`, `reports/week1_dependencies.log`
- Updated `TASK_TRACKER.md` and `CHANGELOG.md`.

## 6. Commands executed

- `git switch -c feat/week1-ml-pipeline` and `git switch feat/week1-ml-pipeline`
- `py -0p`, `python --version`, package import/spec checks, and `python -m pip list --format=freeze`
- `nvidia-smi`
- `python -m venv .venv`
- `.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu132 --extra-index-url https://pypi.org/simple -r requirements.txt` (completed)
- `.venv\Scripts\python.exe scripts\verify_environment.py --require-cuda`
- `.venv\Scripts\python.exe -m pytest -q`
- `.venv\Scripts\python.exe -m pip check`
- `python scripts/week1_sanity.py`

## 7. Issues and remaining tasks

The first install attempt requested torchvision 0.30.0, which was unavailable on the CUDA 13.2 wheel index. The compatible 0.29.2 CUDA 13.2 wheel was selected and passed import checks with PyTorch 2.15.0. The initial 2.1 GB wheel download timed out once, resumed, and completed.

1. Configure an external TuSimple dataset root; generate clip-disjoint manifests and actual labeled-image overlays; run the evaluators over a labeled validation set if predictions become available.
2. Review and merge the ML branch with the planning branch. No commit or PR was created in this handoff.

## 8. Next steps

- Review the verified environment and Week 1 implementation before beginning Week 2.
- Once a local TuSimple dataset is configured, run:
  `python scripts/prepare_tusimple.py --labels train_set/label_data_0313.json train_set/label_data_0531.json train_set/label_data_0601.json --output ml/datasets/manifests --overlay-dir reports/week1_tusimple_overlays`
- Review the metric definitions and split manifests with Antigravity; then update the tracker with the completed environment and dataset results.
