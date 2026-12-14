"""Convenience entry point for TuSimple manifest generation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ml.datasets.prepare import main


if __name__ == "__main__":
    main()
