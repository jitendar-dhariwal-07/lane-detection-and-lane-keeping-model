"""Small, deterministic TuSimple data pipeline.

The loader expects the official label JSONL files and image tree to remain in
an external dataset directory. It never downloads or copies source data.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np


@dataclass(frozen=True)
class TuSimpleExample:
    raw_file: str
    lanes: tuple[tuple[int, ...], ...]
    h_samples: tuple[int, ...]
    source_label: Path
    image_width: int = 1280
    image_height: int = 720
    source_dataset: str = "TuSimple"
    sequence_id: str | None = None
    road_type: str = "unknown"
    infrastructure: str = "unknown"
    lane_visibility: str = "UNAVAILABLE"
    condition_tags: tuple[str, ...] = ()


def parse_annotation(data: dict[str, Any], source_label: Path | str = "<memory>") -> TuSimpleExample:
    """Validate and normalize one TuSimple JSON annotation."""
    raw_file = data.get("raw_file")
    lanes = data.get("lanes")
    h_samples = data.get("h_samples")
    if not isinstance(raw_file, str) or not raw_file:
        raise ValueError("annotation raw_file must be a non-empty string")
    if not isinstance(lanes, list) or not isinstance(h_samples, list):
        raise ValueError("annotation must contain lanes and h_samples lists")
    if any(not isinstance(y, int) or y < 0 for y in h_samples):
        raise ValueError("h_samples must contain non-negative integer row coordinates")
    normalized = []
    for lane in lanes:
        if not isinstance(lane, list) or len(lane) != len(h_samples):
            raise ValueError("each lane must have one x coordinate per h_sample")
        if any(not isinstance(x, int) or x < -2 for x in lane):
            raise ValueError("lane x coordinates must be integers >= -2")
        normalized.append(tuple(lane))
    if ("image_width" in data) != ("image_height" in data):
        raise ValueError("image_width and image_height must be provided together")
    width, height = data.get("image_width", 1280), data.get("image_height", 720)
    if (not isinstance(width, int) or isinstance(width, bool) or not isinstance(height, int)
            or isinstance(height, bool) or min(width, height) <= 0):
        raise ValueError("image_width and image_height must be positive integers")
    dataset = data.get("source_dataset", "TuSimple")
    if not isinstance(dataset, str) or not dataset.strip():
        raise ValueError("source_dataset must be a non-empty string")
    sequence = data.get("sequence_id")
    if sequence is not None and (not isinstance(sequence, str) or not sequence.strip()):
        raise ValueError("sequence_id must be a non-empty string when provided")
    conditions = data.get("condition_tags", [])
    if not isinstance(conditions, list) or any(not isinstance(tag, str) for tag in conditions):
        raise ValueError("condition_tags must be a list of strings")
    return TuSimpleExample(raw_file, tuple(normalized), tuple(h_samples), Path(source_label),
                           width, height, dataset.strip(), sequence,
                           str(data.get("road_type", "unknown")),
                           str(data.get("infrastructure", "unknown")),
                           str(data.get("lane_visibility", "UNAVAILABLE")),
                           tuple(sorted(set(conditions))))


def load_annotations(label_files: Iterable[str | Path]) -> list[TuSimpleExample]:
    """Read annotation JSONL files in input order, rejecting malformed lines."""
    examples: list[TuSimpleExample] = []
    for label_file in label_files:
        path = Path(label_file)
        with path.open("r", encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    examples.append(parse_annotation(json.loads(line), path))
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return examples


def resolve_image(root: str | Path, example: TuSimpleExample) -> Path:
    """Resolve a dataset-relative image path and prevent escaping the root."""
    base = Path(root).resolve()
    image_path = (base / example.raw_file).resolve()
    if not image_path.is_relative_to(base):
        raise ValueError(f"raw_file escapes dataset root: {example.raw_file}")
    return image_path


def load_image(root: str | Path, example: TuSimpleExample, size: tuple[int, int] = (800, 288)) -> np.ndarray:
    """Load BGR image and resize to (width, height)."""
    image_path = resolve_image(root, example)
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"could not read image: {image_path}")
    return cv2.resize(image, size, interpolation=cv2.INTER_LINEAR)


def scaled_lane_points(example: TuSimpleExample, source_size: tuple[int, int],
                       target_size: tuple[int, int]) -> list[list[tuple[int, int]]]:
    """Return target-pixel polylines; -2 denotes an unannotated lane point."""
    sw, sh = source_size
    tw, th = target_size
    if min(sw, sh, tw, th) <= 0:
        raise ValueError("image dimensions must be positive")
    points = []
    for lane in example.lanes:
        points.append([(round(x * tw / sw), round(y * th / sh))
                       for x, y in zip(lane, example.h_samples) if x >= 0])
    return points


def draw_ground_truth(image: np.ndarray, example: TuSimpleExample,
                      source_size: tuple[int, int] | None = None) -> np.ndarray:
    """Draw valid lane annotations on a copy of an image."""
    overlay = image.copy()
    h, w = overlay.shape[:2]
    source_size = source_size or (w, h)
    palette = ((0, 255, 0), (0, 200, 255), (255, 100, 0), (255, 0, 255))
    for i, lane in enumerate(scaled_lane_points(example, source_size, (w, h))):
        if lane:
            cv2.polylines(overlay, [np.asarray(lane, dtype=np.int32)], False,
                          palette[i % len(palette)], 3, cv2.LINE_AA)
    return overlay


def create_split_manifests(examples: Iterable[TuSimpleExample], output_dir: str | Path,
                           ratios: tuple[float, float, float] = (0.8, 0.1, 0.1),
                           seed: int = 42) -> dict[str, Path]:
    """Write deterministic JSONL split manifests and return their paths."""
    if len(ratios) != 3 or any(r < 0 for r in ratios) or not np.isclose(sum(ratios), 1.0):
        raise ValueError("ratios must be three non-negative values summing to 1")
    ordered = sorted(examples, key=lambda e: (e.raw_file, str(e.source_label)))
    # A parent directory identifies a TuSimple clip; keep every row from one
    # clip in a single split to avoid temporal leakage across train/val/test.
    by_clip: dict[str, list[TuSimpleExample]] = {}
    for ex in ordered:
        by_clip.setdefault(Path(ex.raw_file).parent.as_posix(), []).append(ex)
    clip_ids = sorted(by_clip)
    random.Random(seed).shuffle(clip_ids)
    n_clips = len(clip_ids)
    n_train = int(n_clips * ratios[0])
    n_val = int(n_clips * ratios[1])
    split_clips = {"train": clip_ids[:n_train], "val": clip_ids[n_train:n_train+n_val],
                   "test": clip_ids[n_train+n_val:]}
    groups = {name: [ex for clip_id in ids for ex in by_clip[clip_id]]
              for name, ids in split_clips.items()}
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for name, rows in groups.items():
        path = out / f"{name}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as f:
            for ex in rows:
                record = {"raw_file": ex.raw_file, "lanes": ex.lanes,
                          "h_samples": ex.h_samples, "image_width": ex.image_width,
                          "image_height": ex.image_height, "source_dataset": ex.source_dataset,
                          "sequence_id": ex.sequence_id, "road_type": ex.road_type,
                          "infrastructure": ex.infrastructure, "lane_visibility": ex.lane_visibility,
                          "condition_tags": ex.condition_tags}
                f.write(json.dumps(record, separators=(",", ":")) + "\n")
        result[name] = path
    manifest = {"seed": seed, "ratios": ratios, "count": len(ordered), "clip_count": n_clips,
                "counts": {k: len(v) for k, v in groups.items()},
                "clip_counts": {k: len(v) for k, v in split_clips.items()},
                "files": {k: v.name for k, v in result.items()}}
    (out / "split_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return result


def dataset_fingerprint(examples: Iterable[TuSimpleExample]) -> str:
    """Stable digest of ordered annotation identity and content."""
    digest = hashlib.sha256()
    for ex in sorted(examples, key=lambda e: (e.raw_file, str(e.source_label))):
        digest.update(json.dumps([ex.raw_file, ex.lanes, ex.h_samples, ex.image_width,
                                  ex.image_height, ex.source_dataset, ex.sequence_id,
                                  ex.road_type, ex.infrastructure, ex.lane_visibility,
                                  ex.condition_tags], separators=(",", ":")).encode())
        digest.update(b"\n")
    return digest.hexdigest()
