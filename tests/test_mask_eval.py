import numpy as np
import pytest

from ml.evaluation.mask_eval import evaluate_masks


def test_perfect_masks():
    gt = np.zeros((8, 8), bool)
    gt[2:5, 3] = True
    m = evaluate_masks(gt, gt)
    assert (m.precision, m.recall, m.f1) == (1.0, 1.0, 1.0)
    assert m.iou == 1.0
    assert (m.false_positives, m.false_negatives) == (0, 0)


def test_shifted_and_tolerated_masks():
    gt = np.zeros((10, 10), bool); gt[2:7, 3] = True
    pred = np.zeros_like(gt); pred[2:7, 4] = True
    exact = evaluate_masks(gt, pred)
    near = evaluate_masks(gt, pred, tolerance_px=1)
    assert exact.f1 == 0
    assert exact.iou == 0
    assert near.precision == near.recall == near.f1 == 1


def test_missing_extra_empty_and_noisy_masks():
    gt = np.zeros((4, 4), bool); gt[0, :2] = True
    missing = evaluate_masks(gt, np.zeros_like(gt))
    assert (missing.precision, missing.recall, missing.f1) == (0.0, 0.0, 0.0)
    assert (missing.false_positives, missing.false_negatives) == (0, 2)
    extra = np.zeros_like(gt); extra[0, :2] = True; extra[3, 3] = True
    m = evaluate_masks(gt, extra)
    assert m.precision == pytest.approx(2/3) and m.recall == 1 and m.f1 == pytest.approx(0.8)
    assert m.false_positives == 1 and m.false_negatives == 0
    empty = evaluate_masks(np.zeros_like(gt), np.zeros_like(gt))
    assert (empty.precision, empty.recall, empty.f1) == (1.0, 1.0, 1.0)


def test_shape_validation():
    with pytest.raises(ValueError):
        evaluate_masks(np.zeros((2, 2)), np.zeros((3, 3)))
