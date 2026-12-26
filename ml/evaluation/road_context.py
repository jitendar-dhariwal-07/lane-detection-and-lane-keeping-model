"""Stratify lane scores by labeled road context without mixing protocols."""
from __future__ import annotations

from collections import defaultdict
from typing import Sequence

import numpy as np

from ml.datasets.indian_roads import IndianRoadExample
from ml.evaluation.mask_eval import evaluate_masks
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
    conditions = defaultdict(list)
    for index, example in enumerate(examples):
        groups[(example.road_type, example.infrastructure, example.lane_visibility)].append(index)
        for tag in example.condition_tags:
            conditions[tag].append(index)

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
        "by_condition": [{"condition": condition, "metrics": score(indices)}
                         for condition, indices in sorted(conditions.items())],
    }


def evaluate_masks_by_context(examples: Sequence[IndianRoadExample], ground_truth: Sequence[np.ndarray],
                              predictions: Sequence[np.ndarray], *, tolerance_px=0) -> dict:
    """Report exact-mask P/R/F1/IoU and missed-lane image rate by labeled context."""
    if not (len(examples) == len(ground_truth) == len(predictions)):
        raise ValueError("examples, ground truth and predictions must have equal length")
    groups = defaultdict(list)
    conditions = defaultdict(list)
    for i, example in enumerate(examples):
        groups[(example.road_type, example.infrastructure, example.lane_visibility)].append(i)
        for tag in example.condition_tags:
            conditions[tag].append(i)

    def score(indices):
        if not indices:
            return {"images": 0, "precision": None, "recall": None, "f1": None,
                    "iou": None, "lane_detection_failure_rate": None}
        gt_pixels = pred_pixels = intersection = union = 0
        failures = positive_images = 0
        for i in indices:
            gt, pred = np.asarray(ground_truth[i], bool), np.asarray(predictions[i], bool)
            metric = evaluate_masks(gt, pred, tolerance_px=tolerance_px)
            gt_pixels += metric.ground_truth_pixels
            pred_pixels += metric.predicted_pixels
            intersection += int((gt & pred).sum())
            union += int((gt | pred).sum())
            if metric.ground_truth_pixels:
                positive_images += 1
                failures += int(metric.predicted_pixels == 0)
        precision = intersection / pred_pixels if pred_pixels else (1.0 if not gt_pixels else 0.0)
        recall = intersection / gt_pixels if gt_pixels else (1.0 if not pred_pixels else 0.0)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {"images": len(indices), "precision": precision, "recall": recall,
                "f1": f1, "iou": intersection / union if union else 1.0,
                "lane_detection_failure_rate": failures / positive_images if positive_images else None}

    return {"protocol": "pixel-exact binary mask metrics; separately named from TuSimple",
            "overall": score(list(range(len(examples)))),
            "by_context": [{"road_type": key[0], "infrastructure": key[1],
                            "lane_visibility": key[2], "metrics": score(ids)}
                           for key, ids in sorted(groups.items())],
            "by_condition": [{"condition": condition, "metrics": score(ids)}
                             for condition, ids in sorted(conditions.items())]}


def evaluate_classification(ground_truth: Sequence[str], predictions: Sequence[str]) -> dict:
    """Compute accuracy and confusion counts for manually labeled scene tags."""
    if len(ground_truth) != len(predictions):
        raise ValueError("ground_truth and predictions must have equal length")
    confusion = defaultdict(int)
    for truth, prediction in zip(ground_truth, predictions):
        confusion[(str(truth), str(prediction))] += 1
    total = len(ground_truth)
    correct = sum(confusion[(label, label)] for label in set(ground_truth))
    return {"images": total, "accuracy": correct / total if total else None,
            "confusion": [{"ground_truth": truth, "prediction": pred, "count": count}
                          for (truth, pred), count in sorted(confusion.items())]}


def evaluate_infrastructure_confusions(lane_masks: Sequence[np.ndarray],
                                       object_masks: dict[str, Sequence[np.ndarray]]) -> dict:
    """Measure predicted-lane overlap on separately verified object masks.

    Rates are per ground-truth object pixel, not a claim that the current model
    performs classification. Masks must be manually verified and same-shaped.
    """
    results = {}
    for label, masks in object_masks.items():
        if len(masks) != len(lane_masks):
            raise ValueError(f"{label} masks and lane_masks must have equal length")
        object_pixels = overlap = 0
        for lane, obj in zip(lane_masks, masks):
            lane, obj = np.asarray(lane, bool), np.asarray(obj, bool)
            if lane.ndim != 2 or obj.shape != lane.shape:
                raise ValueError("all lane and object masks must be same-size 2-D masks")
            object_pixels += int(obj.sum())
            overlap += int((lane & obj).sum())
        results[label] = {"object_pixels": object_pixels,
                          "lane_overlap_pixels": overlap,
                          "false_positive_rate": overlap / object_pixels if object_pixels else None}
    return results
