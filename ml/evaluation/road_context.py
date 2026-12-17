"""Stratify lane scores by labeled road context without mixing protocols."""
from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from ml.datasets.indian_roads import IndianRoadExample
from ml.evaluation.tusimple_eval import evaluate_dataset


def evaluate_by_context(examples: Sequence[IndianRoadExample],
                        predictions: Sequence[Sequence[Sequence[int]]], **kwargs) -> dict:
    """Return overall TuSimple-protocol scores and labeled context slices.

    The returned metric names always identify the TuSimple protocol; context
    stratification does not make scores directly comparable across datasets.
    """
    if len(examples) != len(predictions):
        raise ValueError("examples and predictions must have equal length")
    groups = defaultdict(list)
    for index, example in enumerate(examples):
        groups[(example.road_type, example.infrastructure, example.lane_visibility)].append(index)

    def score(indices):
        return evaluate_dataset(
            [examples[i].lanes.lanes for i in indices], [predictions[i] for i in indices],
            h_samples=[examples[i].lanes.h_samples for i in indices], **kwargs,
        )

    return {
        "protocol": "TuSimple row-wise protocol; use only with compatible annotations",
        "overall": score(list(range(len(examples)))),
        "by_context": [
            {"road_type": key[0], "infrastructure": key[1], "lane_visibility": key[2],
             "metrics": score(indices)}
            for key, indices in sorted(groups.items())
        ],
    }
