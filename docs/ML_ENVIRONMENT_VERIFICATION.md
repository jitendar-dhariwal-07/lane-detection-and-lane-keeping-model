# ML Environment Verification

This verification supplement records the verified local setup. The machine has Windows x64, Python 3.14.3, and an NVIDIA Quadro T2000 with 4 GB VRAM. The repository `.venv` contains PyTorch 2.15.0+cu132 and torchvision 0.29.2+cu132. A CUDA tensor operation was completed during Week 1 environment verification, and Week 2/3/4 real-checkpoint inference returned the `pytorch-cuda` runtime. Use `.venv`; the system Python may not have the ML packages installed.

The selected environment pins are in the repository root `requirements.txt`. See `reports/week1.md` for the recorded installation and CUDA tensor smoke, and `reports/week4/report.md` for the current actual-checkpoint validation/integration checks. ONNX Runtime is installed with CPU/Azure providers; ONNX CUDA execution is not enabled or claimed.

From PowerShell at the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu132 torch==2.15.0+cu132 torchvision==0.29.2+cu132
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\verify_environment.py
```

To recheck the environment, run the tensor smoke script. Add `--require-cuda` to make a CUDA-capable run mandatory. The existing verified environment does not need reinstalling; only reinstall if it is missing or broken. Install the torch/torchvision pair from the official CUDA index first, then install the remaining pinned dependencies with `pip install -r requirements.txt`; if pip reports a dependency conflict, resolve and record it before changing pins.

Dataset archives and extracted frames belong outside this repository and OneDrive. Set `TUSIMPLE_ROOT` to the external dataset root, then run (adjust label files for the splits you have):

```powershell
.\.venv\Scripts\python.exe scripts\prepare_tusimple.py --labels train_set/label_data_0313.json train_set/label_data_0531.json train_set/label_data_0601.json --output ml/datasets/manifests --overlay-dir reports/week1_tusimple_overlays
```

The optional overlays are generated from actual labeled images.
