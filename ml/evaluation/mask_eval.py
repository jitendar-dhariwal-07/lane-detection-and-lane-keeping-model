"""Supplementary binary lane-mask metrics (not the official CULane protocol).

Inputs are 2-D boolean/binary masks. A configurable pixel radius grants a
match when a predicted lane pixel lies near any GT pixel and vice versa.
False-positive/negative counts are unmatched foreground pixels.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class MaskMetrics:
    precision: float
    recall: float
    f1: float
    iou: float
    false_positives: int
    false_negatives: int
    true_positives: int
    predicted_pixels: int
    ground_truth_pixels: int

    def to_dict(self) -> dict:
        return asdict(self)


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius == 0:
        return mask.copy()
    h, w = mask.shape
    expanded = np.zeros_like(mask)
    for dy in range(-radius, radius+1):
        for dx in range(-radius, radius+1):
            if dx*dx + dy*dy > radius*radius:
                continue
            y0, y1 = max(0, -dy), min(h, h-dy)
            x0, x1 = max(0, -dx), min(w, w-dx)
            expanded[y0+dy:y1+dy, x0+dx:x1+dx] |= mask[y0:y1, x0:x1]
    return expanded


def evaluate_masks(ground_truth: np.ndarray, prediction: np.ndarray, *, tolerance_px: int = 0) -> MaskMetrics:
    gt = np.asarray(ground_truth, dtype=bool)
    pred = np.asarray(prediction, dtype=bool)
    if gt.ndim != 2 or pred.ndim != 2 or gt.shape != pred.shape:
        raise ValueError("ground-truth and prediction must be same-size 2-D masks")
    if tolerance_px < 0:
        raise ValueError("tolerance_px must be non-negative")
    matched_pred = pred & _dilate(gt, tolerance_px)
    matched_gt = gt & _dilate(pred, tolerance_px)
    tp_pred, tp_gt = int(matched_pred.sum()), int(matched_gt.sum())
    p_count, gt_count = int(pred.sum()), int(gt.sum())
    precision = tp_pred/p_count if p_count else (1.0 if gt_count == 0 else 0.0)
    recall = tp_gt/gt_count if gt_count else (1.0 if p_count == 0 else 0.0)
    f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.0
    union = int((gt | pred).sum())
    iou = int((gt & pred).sum()) / union if union else 1.0
    tp = min(tp_pred, tp_gt)
    return MaskMetrics(precision, recall, f1, iou, p_count-tp_pred, gt_count-tp_gt,
                       tp, p_count, gt_count)
