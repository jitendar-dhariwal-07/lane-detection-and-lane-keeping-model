"""Normalized lane-label schema for Indian-road adaptation data.

Source datasets should be converted to this format only when they contain
human-verified lane polylines. Scene metadata is retained for stratified
evaluation; it is not a model prediction or an infrastructure detector.
"""
from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from ml.datasets.tusimple import TuSimpleExample, parse_annotation

ROAD_TYPES = frozenset({"highway", "urban", "rural", "expressway", "unknown"})
INFRASTRUCTURE_TYPES = frozenset({
    "none", "intersection", "roundabout", "toll_plaza", "work_zone", "bridge",
    "underpass", "painted_lane_marking", "road_edge", "curb", "concrete_divider",
    "raised_median", "plant_covered_divider", "vegetation", "road_barrier",
    "temporary_separator", "unknown",
})
LANE_VISIBILITY_STATES = frozenset({
    "LANES_VISIBLE", "PARTIAL_LANES", "ONE_LANE_VISIBLE", "LANE_MARKINGS_NOT_VISIBLE",
    "INFRASTRUCTURE_AMBIGUITY", "TEMPORARY_LANE_LAYOUT", "UNAVAILABLE",
})
ROAD_CONDITIONS = frozenset({
    "CLEAR_MARKINGS", "FADED_MARKINGS", "MISSING_MARKINGS", "CONCRETE_DIVIDER",
    "VEGETATION_COVERED_DIVIDER", "TREES", "BUSHES", "SHADOW", "CONSTRUCTION_ZONE",
    "MIXED_TRAFFIC", "OCCLUSION", "NIGHT",
    "RAIN", "FOG", "DUST", "GLARE", "WET_ROAD_REFLECTION", "POOR_VISIBILITY",
    "POTHOLE", "ROAD_DAMAGE", "TEMPORARY_LANE_LAYOUT",
})


@dataclass(frozen=True)
class IndianRoadExample:
    lanes: TuSimpleExample
    road_type: str
    infrastructure: str
    lane_visibility: str
    source_dataset: str
    sequence_id: str
    image_width: int | None
    image_height: int | None
    condition_tags: tuple[str, ...]


def parse_indian_annotation(data: dict[str, Any], source_label: Path | str = "<memory>") -> IndianRoadExample:
    """Validate a normalized annotation and its optional scene tags.

    Required lane fields use TuSimple's ``raw_file``, ``lanes`` and
    ``h_samples`` representation. Tags: road_type, infrastructure,
    lane_visibility, source_dataset and sequence_id.
    """
    lanes = parse_annotation(data, source_label)
    road_type = _tag(data, "road_type", ROAD_TYPES)
    infrastructure = _tag(data, "infrastructure", INFRASTRUCTURE_TYPES)
    visibility = _tag(data, "lane_visibility", LANE_VISIBILITY_STATES, default="UNAVAILABLE")
    dataset = data.get("source_dataset")
    if not isinstance(dataset, str) or not dataset.strip():
        raise ValueError("source_dataset must be a non-empty string")
    width, height = data.get("image_width"), data.get("image_height")
    if (width is None) != (height is None) or (width is not None and
            (not isinstance(width, int) or not isinstance(height, int) or min(width, height) <= 0)):
        raise ValueError("image_width and image_height must both be positive integers")
    sequence = data.get("sequence_id")
    if sequence is None and lanes.source_dataset == "TuSimple":
        sequence = Path(lanes.raw_file).parent.as_posix()
    if not isinstance(sequence, str) or not sequence.strip():
        raise ValueError("sequence_id must be a non-empty string to prevent split leakage")
    tags = data.get("condition_tags", [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) or tag not in ROAD_CONDITIONS for tag in tags):
        raise ValueError("condition_tags must be a list of supported road-condition tags")
    return IndianRoadExample(lanes, road_type, infrastructure, visibility, dataset.strip(),
                            sequence.strip(), width, height, tuple(sorted(set(tags))))


def _tag(data: dict[str, Any], key: str, allowed: Iterable[str], *, default="unknown") -> str:
    value = data.get(key, default)
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{key} must be one of: {', '.join(sorted(allowed))}")
    return value


def load_indian_annotations(label_files: Iterable[str | Path]) -> list[IndianRoadExample]:
    """Load normalized JSONL labels, identifying malformed source lines."""
    examples = []
    for label_file in label_files:
        path = Path(label_file)
        with path.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    examples.append(parse_indian_annotation(json.loads(line), path))
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return examples


def create_indian_split_manifests(examples: Iterable[IndianRoadExample], output_dir: str | Path,
                                  ratios=(0.8, 0.1, 0.1), seed=42) -> dict[str, Path]:
    """Write deterministic splits grouped by sequence, never by adjacent frame."""
    examples = list(examples)
    if len(ratios) != 3 or any(r < 0 for r in ratios) or not math.isclose(sum(ratios), 1.0):
        raise ValueError("ratios must be three non-negative values summing to 1")
    by_sequence = {}
    for example in examples:
        by_sequence.setdefault(example.sequence_id, []).append(example)
    sequences = sorted(by_sequence)
    random.Random(seed).shuffle(sequences)
    n_train, n_val = int(len(sequences) * ratios[0]), int(len(sequences) * ratios[1])
    groups = {"train": sequences[:n_train], "val": sequences[n_train:n_train + n_val],
              "test": sequences[n_train + n_val:]}
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    dataset_counts = {}
    for split, sequence_ids in groups.items():
        path = out / f"{split}.jsonl"
        rows = [example for sequence in sequence_ids for example in by_sequence[sequence]]
        split_datasets = {}
        for example in rows:
            split_datasets.setdefault(example.source_dataset, []).append(example)
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for ex in rows:
                stream.write(_manifest_record(ex))
        for dataset, dataset_rows in split_datasets.items():
            safe_dataset = re.sub(r"[^A-Za-z0-9_.-]+", "_", dataset).strip("._") or "dataset"
            dataset_path = out / "by_dataset" / safe_dataset / f"{split}.jsonl"
            dataset_path.parent.mkdir(parents=True, exist_ok=True)
            with dataset_path.open("w", encoding="utf-8", newline="\n") as stream:
                for ex in dataset_rows:
                    stream.write(_manifest_record(ex))
        dataset_counts[split] = {name: len(items) for name, items in sorted(split_datasets.items())}
        paths[split] = path
    (out / "split_manifest.json").write_text(json.dumps({
        "seed": seed, "ratios": ratios, "images": len(examples),
        "sequences": len(sequences),
        "sequence_counts": {key: len(value) for key, value in groups.items()},
        "dataset_counts": dataset_counts,
        "files": {key: value.name for key, value in paths.items()},
    }, indent=2) + "\n", encoding="utf-8")
    return paths


def _manifest_record(ex):
    return json.dumps({
                    "raw_file": ex.lanes.raw_file, "lanes": ex.lanes.lanes,
                    "h_samples": ex.lanes.h_samples, "source_dataset": ex.source_dataset,
                    "sequence_id": ex.sequence_id, "road_type": ex.road_type,
                    "infrastructure": ex.infrastructure, "lane_visibility": ex.lane_visibility,
                    "image_width": ex.image_width, "image_height": ex.image_height,
                    "condition_tags": ex.condition_tags,
                }, separators=(",", ":")) + "\n"
