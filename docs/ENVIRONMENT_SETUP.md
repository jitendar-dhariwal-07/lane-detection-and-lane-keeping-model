# Environment Setup Guide

**Target Hardware:** Laptop with 16 GB RAM, NVIDIA Quadro T2000 with Max-Q Design (4 GB VRAM, CUDA 13.2 driver), Windows OS.

---

## 1. Prerequisites Observed on Machine
- **Node.js:** `v24.14.1` / **npm:** `11.11.0`
- **Git:** `2.53.0.windows.2`
- **Python:** `3.14.3` (64-bit)

> **Important Python Version Note:**  
> Before installing packages into `.venv`, verify wheel availability for `torch` (with CUDA), `torchvision`, `opencv-python`, and `onnxruntime` on Python 3.14. If any required CUDA/binary wheel is missing or unstable on `cp314`, install **Python 3.11 or 3.12** and create `.venv` with that version.

---

## 2. Backend & ML Environment (Codex Scope — `feat/week1-ml-pipeline`)

1. Create and activate virtual environment (outside Git):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install verified PyTorch CUDA build + OpenCV + ONNX Runtime + FastAPI + pytest (exact pinned versions recorded in `requirements.txt` after compatibility check).
3. Verify GPU & runtime compatibility:
   ```powershell
   python -c "import torch, cv2, onnxruntime as ort; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU', cv2.__version__, ort.get_available_providers())"
   ```
4. Copy `backend\.env.example` to `backend\.env` and set `TUSIMPLE_ROOT` to your local dataset directory (recommended outside OneDrive, e.g. `C:\datasets\tusimple`).

For optional multi-region experiments, keep all datasets in licensed external storage. Review [DATASET_ADAPTATION.md](DATASET_ADAPTATION.md), convert only verified painted-lane CVAT labels with `scripts/convert_cvat_lanes.py`, and create sequence-level train/val/test manifests with `scripts/prepare_indian_data.py`. Training accepts the same row-anchor manifest format and records validation results by dataset and tagged condition. The repository contains no Indian data or Indian-trained weights; install the existing pinned requirements before running the trainer or backend.

---

## 3. Frontend Environment (React + TypeScript + Vite)

1. Copy `frontend\.env.example` to `frontend\.env`.
2. Install dependencies and start dev server:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

---

## 4. Git TLS Note on Windows
If `git push` or `git ls-remote` fails with `schannel: SEC_E_UNTRUSTED_ROOT`, use Git's OpenSSL TLS backend (still performs full certificate verification):
```powershell
git -c http.sslBackend=openssl push -u origin <branch-name>
```
