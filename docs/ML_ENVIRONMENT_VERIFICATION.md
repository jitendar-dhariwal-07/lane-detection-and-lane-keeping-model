# ML Environment Verification

This verification supplement is owned by the ML pipeline work. The current machine has Windows x64, Python 3.14.3, and an NVIDIA Quadro T2000 with 4 GB VRAM. `nvidia-smi` reports driver 596.71 and CUDA 13.2 capability. This is hardware/driver detection only; it does not prove PyTorch CUDA works.

The official PyTorch Windows guidance currently lists Python 3.10–3.14 as supported. SciPy 1.17.0 publishes CPython 3.14 Windows wheels. The selected environment pins are in the repository root `requirements.txt`; a complete install and tensor smoke test are still required before calling them verified on this machine. CUDA wheels use the official PyTorch CUDA 13.2 package index.

From PowerShell at the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu132 torch==2.15.0+cu132 torchvision==0.29.2+cu132
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\verify_environment.py
```

The tensor smoke script reports versions and performs a matrix multiplication on CUDA when available, otherwise CPU. Add `--require-cuda` to make a CUDA-capable run mandatory. Do not claim CUDA readiness until this actual operation succeeds. Install the torch/torchvision pair from the official CUDA index first, then install the remaining pinned dependencies with `pip install -r requirements.txt`; if pip reports a dependency conflict, resolve and record it before changing pins.

Dataset archives and extracted frames belong outside this repository and OneDrive. Set `TUSIMPLE_ROOT` to the external dataset root, then run (adjust label files for the splits you have):

```powershell
.\.venv\Scripts\python.exe scripts\prepare_tusimple.py --labels train_set/label_data_0313.json train_set/label_data_0531.json train_set/label_data_0601.json --output ml/datasets/manifests --overlay-dir reports/week1_tusimple_overlays
```

The optional overlays are generated from actual labeled images.
