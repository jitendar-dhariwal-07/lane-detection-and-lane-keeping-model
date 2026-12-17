"""Evaluation helpers for manually labeled road-condition sequences."""
from __future__ import annotations

from typing import Sequence

import numpy as np

from ml.evaluation.road_context import evaluate_classification


def evaluate_lane_visibility(ground_truth: Sequence[str], predictions: Sequence[str]) -> dict:
    result = evaluate_classification(ground_truth, predictions)
    positive = "LANE_MARKINGS_NOT_VISIBLE"
    tp = sum(gt == positive and pred == positive for gt, pred in zip(ground_truth, predictions))
    fp = sum(gt != positive and pred == positive for gt, pred in zip(ground_truth, predictions))
    fn = sum(gt == positive and pred != positive for gt, pred in zip(ground_truth, predictions))
    result["missing_marking_recognition"] = {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "true_positive": tp, "false_positive": fp, "false_negative": fn,
    }
    return result


def evaluate_offset_error(ground_truth: Sequence[float | None], predictions: Sequence[float | None]) -> dict:
    if len(ground_truth) != len(predictions):
        raise ValueError("ground_truth and predictions must have equal length")
    valid = [(float(gt), float(pred)) for gt, pred in zip(ground_truth, predictions)
             if gt is not None and pred is not None]
    errors = np.asarray([pred - gt for gt, pred in valid], dtype=np.float64)
    return {"paired_frames": len(valid), "total_frames": len(ground_truth),
            "coverage": len(valid) / len(ground_truth) if ground_truth else None,
            "mae": float(np.abs(errors).mean()) if len(errors) else None,
            "rmse": float(np.sqrt(np.square(errors).mean())) if len(errors) else None}


def evaluate_frame_states(ground_truth: Sequence[str], predictions: Sequence[str]) -> dict:
    return evaluate_classification(ground_truth, predictions)


def evaluate_temporal_stability(states: Sequence[str], timestamps_sec: Sequence[float]) -> dict:
    """Report observed state transitions per minute; this is not a correctness score."""
    if len(states) != len(timestamps_sec):
        raise ValueError("states and timestamps_sec must have equal length")
    if any(not np.isfinite(t) for t in timestamps_sec) or any(
            right < left for left, right in zip(timestamps_sec, timestamps_sec[1:])):
        raise ValueError("timestamps_sec must be finite and non-decreasing")
    transitions = sum(left != right for left, right in zip(states, states[1:]))
    duration = timestamps_sec[-1] - timestamps_sec[0] if len(timestamps_sec) > 1 else 0.0
    return {"frames": len(states), "state_transitions": transitions,
            "duration_sec": duration,
            "transitions_per_minute": transitions * 60 / duration if duration > 0 else None,
            "interpretation": "descriptive stability only; validate against temporal ground truth"}


def evaluate_breach_events(ground_truth: Sequence[dict], predictions: Sequence[dict], *, iou_threshold=.5) -> dict:
    """Greedy one-to-one frame-interval matching for manually labeled breach events."""
    if not 0 <= iou_threshold <= 1:
        raise ValueError("iou_threshold must be in [0, 1]")
    candidates = []
    for gi, actual in enumerate(ground_truth):
        for pi, detected in enumerate(predictions):
            if actual.get("direction") != detected.get("direction"):
                continue
            start = max(int(actual["start_frame"]), int(detected["start_frame"]))
            end = min(int(actual["end_frame"]), int(detected["end_frame"]))
            intersection = max(0, end - start + 1)
            union = max(int(actual["end_frame"]), int(detected["end_frame"])) - min(
                int(actual["start_frame"]), int(detected["start_frame"])) + 1
            iou = intersection / union if union > 0 else 0.0
            if iou >= iou_threshold:
                candidates.append((iou, gi, pi))
    matched_gt, matched_pred = set(), set()
    for _, gi, pi in sorted(candidates, reverse=True):
        if gi not in matched_gt and pi not in matched_pred:
            matched_gt.add(gi); matched_pred.add(pi)
    tp = len(matched_gt); fp = len(predictions) - tp; fn = len(ground_truth) - tp
    return {"true_positive": tp, "false_positive": fp, "false_negative": fn,
            "precision": tp / (tp + fp) if tp + fp else (1.0 if not fn else 0.0),
            "recall": tp / (tp + fn) if tp + fn else (1.0 if not fp else 0.0),
            "iou_threshold": iou_threshold}
