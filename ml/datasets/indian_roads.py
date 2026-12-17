"""Normalized lane-label schema for Indian-road adaptation data.

Source datasets should be converted to this format only when they contain
human-verified lane polylines. Scene metadata is retained for stratified
evaluation; it is not a model prediction or an infrastructure detector.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from ml.datasets.tusimple import TuSimpleExample, parse_annotation

ROAD_TYPES = frozenset({"highway", "urban", "rural", "expressway", "unknown"})
INFRASTRUCTURE_TYPES = frozenset({
    "none", "intersection", "roundabout", "toll_plaza", "work_zone",
    "bridge", "underpass", "unknown",
})


@dataclass(frozen=True)
class IndianRoadExample:
    lanes: TuSimpleExample
    road_type: str
    infrastructure: str
    lane_visibility: str
    source_dataset: str


def parse_indian_annotation(data: dict[str, Any], source_label: Path | str = "<memory>") -> IndianRoadExample:
    """Validate a normalized annotation and its optional scene tags.

    Required lane fields use TuSimple's ``raw_file``, ``lanes`` and
    ``h_samples`` representation. Tags: road_type, infrastructure,
    lane_visibility (clear/partial/occluded/absent/unknown), source_dataset.
    """
    lanes = parse_annotation(data, source_label)
    road_type = _tag(data, "road_type", ROAD_TYPES)
    infrastructure = _tag(data, "infrastructure", INFRASTRUCTURE_TYPES)
    visibility = _tag(data, "lane_visibility", {"clear", "partial", "occluded", "absent", "unknown"})
    dataset = data.get("source_dataset")
    if not isinstance(dataset, str) or not dataset.strip():
        raise ValueError("source_dataset must be a non-empty string")
    return IndianRoadExample(lanes, road_type, infrastructure, visibility, dataset.strip())


def _tag(data: dict[str, Any], key: str, allowed: Iterable[str]) -> str:
    value = data.get(key, "unknown")
    if value not in allowed:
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
