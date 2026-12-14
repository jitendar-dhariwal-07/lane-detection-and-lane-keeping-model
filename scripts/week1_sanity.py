"""Run reproducible evaluator sanity examples and save outputs in reports/."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

from ml.datasets.tusimple import TuSimpleExample, draw_ground_truth
from ml.evaluation.mask_eval import evaluate_masks
from ml.evaluation.tusimple_eval import evaluate_image


def main() -> None:
    out = Path("reports")
    out.mkdir(exist_ok=True)
    gt_lanes = [[170, 190, 215, 250], [470, 450, 425, 390]]
    predictions = [[172, 191, 216, 249], [470, 450, 425, 390], [25, 30, 35, 40]]
    row_metrics = evaluate_image(gt_lanes, predictions, pixel_tolerance=20)
    gt_mask = np.zeros((288, 800), dtype=np.uint8)
    pred_mask = np.zeros_like(gt_mask)
    cv2.polylines(gt_mask, [np.array([(170, 287), (190, 210), (215, 130), (250, 20)])], False, 1, 5)
    cv2.polylines(gt_mask, [np.array([(470, 287), (450, 210), (425, 130), (390, 20)])], False, 1, 5)
    pred_mask[:] = gt_mask
    cv2.line(pred_mask, (700, 280), (710, 210), 1, 5)  # deliberately noisy extra pixels
    mask_metrics = evaluate_masks(gt_mask, pred_mask)
    record = {
        "kind": "synthetic_pipeline_sanity_only",
        "note": "No trained model or labelled TuSimple validation set was available; these are deterministic evaluator fixtures, not model performance.",
        "tusimple_eval": row_metrics.to_dict(),
        "supplementary_mask_eval": mask_metrics.to_dict(),
    }
    (out / "week1_sanity.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    # Sample image is explicitly a synthetic ground-truth rendering for the draw path.
    road = np.zeros((288, 800, 3), np.uint8)
    road[:] = (38, 38, 38)
    # h_samples increase from top to bottom; coordinates remain lane-aligned.
    sample = TuSimpleExample("synthetic", ((250, 215, 190, 170), (390, 425, 450, 470)),
                             (20, 130, 210, 287), "synthetic")
    overlay = draw_ground_truth(road, sample, (800, 288))
    cv2.imwrite(str(out / "week1_synthetic_overlay.png"), overlay)
    log = ("Week 1 synthetic pipeline sanity\n"
           f"TuSimple-style metrics: {json.dumps(row_metrics.to_dict(), sort_keys=True)}\n"
           f"Supplementary mask metrics: {json.dumps(mask_metrics.to_dict(), sort_keys=True)}\n")
    (out / "week1_sanity.log").write_text(log, encoding="utf-8")
    print(log, end="")


if __name__ == "__main__":
    main()
