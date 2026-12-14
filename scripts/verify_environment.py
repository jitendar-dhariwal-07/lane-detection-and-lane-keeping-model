"""Report installed ML dependencies and execute a real PyTorch tensor smoke test."""

from __future__ import annotations

import argparse
import importlib.metadata
import sys


PACKAGES = {
    "torch": "torch", "torchvision": "torchvision", "opencv-python-headless": "cv2",
    "numpy": "numpy", "scipy": "scipy", "onnxruntime": "onnxruntime",
    "fastapi": "fastapi", "uvicorn": "uvicorn", "pytest": "pytest",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-cuda", action="store_true", help="fail unless an actual CUDA tensor operation succeeds")
    args = parser.parse_args()
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    missing = []
    for dist, module in PACKAGES.items():
        try:
            __import__(module)
            print(f"{dist}: {importlib.metadata.version(dist)} [import OK]")
        except Exception as exc:
            print(f"{dist}: MISSING/FAILED ({type(exc).__name__}: {exc})")
            missing.append(dist)
    if missing:
        print("Environment verification failed; missing: " + ", ".join(missing))
        return 2

    import torch
    import onnxruntime as ort
    print(f"ONNX Runtime providers: {ort.get_available_providers()}")
    print(f"PyTorch CUDA build: {torch.version.cuda or 'CPU-only'}")
    cuda_available = torch.cuda.is_available()
    print(f"CUDA available: {cuda_available}")
    if cuda_available:
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    device = torch.device("cuda" if cuda_available else "cpu")
    try:
        lhs = torch.arange(1024, dtype=torch.float32, device=device).reshape(32, 32)
        rhs = torch.ones((32, 32), dtype=torch.float32, device=device)
        result = lhs @ rhs
        if not torch.isfinite(result).all().item() or result.shape != (32, 32):
            raise RuntimeError("tensor result failed shape or finite-value check")
        if device.type == "cuda":
            torch.cuda.synchronize()
        print(f"Tensor smoke test: PASS on {device} (shape={tuple(result.shape)}, checksum={result.sum().item():.1f})")
    except Exception as exc:
        print(f"Tensor smoke test: FAIL ({type(exc).__name__}: {exc})")
        return 3
    if args.require_cuda and not cuda_available:
        print("CUDA was required but unavailable; CPU smoke test succeeded.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
