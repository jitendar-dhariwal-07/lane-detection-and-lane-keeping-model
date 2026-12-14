"""Generate deterministic TuSimple split manifests from official label files."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import cv2

from ml.datasets.tusimple import (
    create_split_manifests, draw_ground_truth, load_annotations, load_image,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=os.environ.get("TUSIMPLE_ROOT"),
                        help="external TuSimple dataset root (defaults to TUSIMPLE_ROOT)")
    parser.add_argument("--labels", nargs="+", type=Path, required=True, help="label JSONL files, relative to --root when not absolute")
    parser.add_argument("--output", type=Path, default=Path("ml/datasets/manifests"))
    parser.add_argument("--overlay-dir", type=Path, help="optional output directory for sample GT overlays")
    parser.add_argument("--overlay-count", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.root is None:
        parser.error("--root or TUSIMPLE_ROOT is required")
    args.root = Path(args.root)
    if args.overlay_count < 0:
        parser.error("--overlay-count must be non-negative")
    label_files = [p if p.is_absolute() else args.root / p for p in args.labels]
    examples = load_annotations(label_files)
    outputs = create_split_manifests(examples, args.output, seed=args.seed)
    print(f"Loaded {len(examples)} annotations")
    for split, path in outputs.items():
        print(f"{split}: {path}")
    if args.overlay_dir is not None:
        args.overlay_dir.mkdir(parents=True, exist_ok=True)
        for index, example in enumerate(examples[:args.overlay_count]):
            image = load_image(args.root, example, (1280, 720))
            overlay = draw_ground_truth(image, example)
            destination = args.overlay_dir / f"{index:04d}_{Path(example.raw_file).stem}.jpg"
            if not cv2.imwrite(str(destination), overlay):
                raise OSError(f"failed to write overlay: {destination}")
        print(f"overlays: {args.overlay_dir} ({min(len(examples), args.overlay_count)} images)")


if __name__ == "__main__":
    main()
