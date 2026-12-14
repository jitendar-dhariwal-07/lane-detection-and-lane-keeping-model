"""TuSimple benchmark evaluator, separate from mask-based scores.

This follows TuSimple's released ``evaluate/lane.py`` procedure: lane accuracy
is the fraction of sampled rows with strict horizontal error below an
angle-adjusted 20 px tolerance (invalid x=-2 is mapped to -100); each GT lane
independently takes its best-scoring prediction, and a score >=0.85 is a match.
The protocol does not enforce one-to-one matches. Per-image FP/FN are unmatched
lane counts divided by predicted/GT lane counts. Clips with >2 more predicted
than GT lanes receive (accuracy=0, FP=0, FN=1). The benchmark averages image
scores equally; for >4 GT lanes it drops the lowest matched score and caps the
denominator at four. A supplied runtime over 200 ms triggers the official
no-prediction result. See https://github.com/TuSimple/tusimple-benchmark/blob/master/evaluate/lane.py.
"""

from __future__ import annotations

import math
from numbers import Real
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class TuSimpleMetrics:
    accuracy: float
    false_positives: float
    false_negatives: float
    matched_lanes: int
    predicted_lanes: int
    ground_truth_lanes: int
    correct_points: float
    requested_points: int

    def to_dict(self) -> dict:
        return {"accuracy": self.accuracy, "false_positives": self.false_positives,
                "false_negatives": self.false_negatives, "matched_lanes": self.matched_lanes,
                "predicted_lanes": self.predicted_lanes, "ground_truth_lanes": self.ground_truth_lanes,
                "correct_points": self.correct_points,
                "requested_points": self.requested_points}


def _lane_angle(xs: Sequence[int], ys: Sequence[int]) -> float:
    points = [(float(y), float(x)) for x, y in zip(xs, ys) if x >= 0]
    if len(points) < 2:
        return 0.0
    mean_y = sum(y for y, _ in points) / len(points)
    mean_x = sum(x for _, x in points) / len(points)
    denom = sum((y - mean_y) ** 2 for y, _ in points)
    slope = sum((y - mean_y) * (x - mean_x) for y, x in points) / denom if denom else 0.0
    return math.atan(slope)


def _lane_accuracy(pred: Sequence[int], gt: Sequence[int], ys: Sequence[int], tolerance: int) -> float:
    threshold = tolerance / max(math.cos(_lane_angle(gt, ys)), 1e-12)
    good = 0
    for p, g in zip(pred, gt):
        p = p if p >= 0 else -100
        g = g if g >= 0 else -100
        if abs(p - g) < threshold:
            good += 1
    return good / len(gt) if gt else 0.0


def evaluate_image(ground_truth: Sequence[Sequence[int]], predictions: Sequence[Sequence[int]],
                   *, h_samples: Sequence[int] | None = None, pixel_tolerance: int = 20,
                   match_thresh: float = 0.85, runtime_ms: float | None = None) -> TuSimpleMetrics:
    if pixel_tolerance <= 0 or not 0 <= match_thresh <= 1:
        raise ValueError("invalid tolerance or match threshold")
    n_gt, n_pred = len(ground_truth), len(predictions)
    n_rows = len(ground_truth[0]) if n_gt else (len(predictions[0]) if n_pred else len(h_samples or ()))
    if h_samples is None:
        h_samples = tuple(range(n_rows))
    if len(h_samples) != n_rows:
        raise ValueError("h_samples must align with lane coordinates")
    if any(len(lane) != n_rows for lane in (*ground_truth, *predictions)):
        raise ValueError("all lanes must align with h_samples")
    if runtime_ms is not None and runtime_ms < 0:
        raise ValueError("runtime_ms must be non-negative")

    denom_lanes = min(4, n_gt)
    valid_points = denom_lanes * n_rows
    if (runtime_ms is not None and runtime_ms > 200) or n_pred > n_gt + 2:
        return TuSimpleMetrics(0.0, 0.0, 1.0, 0, n_pred, n_gt, 0.0, valid_points)

    line_scores: list[float] = []
    fn_count = 0
    for gt_lane in ground_truth:
        scores = [_lane_accuracy(pred_lane, gt_lane, h_samples, pixel_tolerance)
                  for pred_lane in predictions]
        best = max(scores, default=0.0)
        if best < match_thresh:
            fn_count += 1
        else:
            line_scores.append(best)
    matched = len(line_scores)
    fp_count = n_pred - matched
    if n_gt > 4 and fn_count > 0:
        fn_count -= 1
    fn_denom = max(min(n_gt, 4), 1)
    fn_rate = fn_count / fn_denom
    fp_rate = fp_count / n_pred if n_pred else 0.0
    score_sum = sum(line_scores)
    if n_gt > 4 and line_scores:
        score_sum -= min(line_scores)
    accuracy = score_sum / max(denom_lanes, 1)
    return TuSimpleMetrics(accuracy, fp_rate, fn_rate, matched, n_pred, n_gt,
                           accuracy * valid_points, valid_points)


def evaluate_dataset(ground_truth: Sequence[Sequence[Sequence[int]]],
                     predictions: Sequence[Sequence[Sequence[int]]], **kwargs) -> dict:
    """Evaluate aligned images and macro-average official per-image metrics."""
    if len(ground_truth) != len(predictions):
        raise ValueError("ground-truth and prediction image counts differ")
    runtime = kwargs.pop("runtime_ms", None)
    hs = kwargs.pop("h_samples", None)
    if runtime is not None and not isinstance(runtime, Real):
        if len(runtime) != len(ground_truth):
            raise ValueError("runtime_ms sequence must align with images")
        runtimes = runtime
    else:
        runtimes = [runtime] * len(ground_truth)
    if hs is not None and len(ground_truth) and len(hs) == len(ground_truth) and hs and isinstance(hs[0], (list, tuple)):
        h_per_image = hs
    else:
        h_per_image = [hs] * len(ground_truth)
    results = [evaluate_image(g, p, h_samples=ys, runtime_ms=rt, **kwargs)
               for g, p, ys, rt in zip(ground_truth, predictions, h_per_image, runtimes)]
    n = len(results)
    avg = lambda key: sum(getattr(r, key) for r in results) / n if n else 0.0
    return {"accuracy": avg("accuracy"), "false_positives": avg("false_positives"),
            "false_negatives": avg("false_negatives"), "images": n,
            "matched_lanes": sum(r.matched_lanes for r in results),
            "predicted_lanes": sum(r.predicted_lanes for r in results),
            "ground_truth_lanes": sum(r.ground_truth_lanes for r in results)}
