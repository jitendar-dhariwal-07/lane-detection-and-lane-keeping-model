import pytest

from ml.evaluation.tusimple_eval import evaluate_image


GT = [[10, 20, 30, 40], [60, 70, 80, 90]]
Y = [100, 200, 300, 400]


def test_perfect_prediction_hand_calculated():
    m = evaluate_image(GT, GT, h_samples=Y)
    assert (m.accuracy, m.false_positives, m.false_negatives) == (1.0, 0.0, 0.0)
    assert (m.correct_points, m.requested_points, m.matched_lanes) == (8, 8, 2)


def test_shifted_prediction_within_row_tolerance():
    pred = [[25, 35, 45, 55], [45, 55, 65, 75]]
    m = evaluate_image(GT, pred, h_samples=Y, pixel_tolerance=20)
    assert m.accuracy == 1.0 and m.false_positives == 0 and m.false_negatives == 0


def test_missing_lane():
    m = evaluate_image(GT, [GT[0]], h_samples=Y)
    assert m.accuracy == 0.5 and m.false_positives == 0 and m.false_negatives == 0.5


def test_extra_lane():
    extra = [100, 110, 120, 130]
    m = evaluate_image(GT, GT + [extra], h_samples=Y)
    assert m.accuracy == 1.0 and m.false_positives == pytest.approx(1/3) and m.false_negatives == 0


def test_empty_predictions():
    m = evaluate_image(GT, [], h_samples=Y)
    assert (m.accuracy, m.false_positives, m.false_negatives) == (0.0, 0.0, 1.0)


def test_noisy_and_unannotated_points():
    gt = [[10, 20, -2, 40, 50, 60, 70, 80, 90, 100, 110]]
    pred = [[10, 20, -2, 40, 50, 60, 70, 80, 90, 100, 140]]
    m = evaluate_image(gt, pred, h_samples=list(range(100, 1200, 100)), pixel_tolerance=20)
    # Ten annotated rows plus one jointly absent row; the final 30 px error still leaves 10/11.
    assert m.accuracy == pytest.approx(10/11)
    assert m.false_positives == 0 and m.false_negatives == 0


def test_missing_lane_is_counted_as_unmatched():
    m = evaluate_image([[10, 20, 30], [50, 60, 70]], [[10, 20, 30]], h_samples=[100, 200, 300])
    assert m.matched_lanes == 1
    assert m.false_negatives == 0.5


def test_official_extra_lane_limit_and_runtime_limit():
    too_many = GT + [[110, 120, 130, 140], [160, 170, 180, 190], [210, 220, 230, 240]]
    m = evaluate_image(GT, too_many, h_samples=Y)
    assert (m.accuracy, m.false_positives, m.false_negatives) == (0.0, 0.0, 1.0)
    slow = evaluate_image(GT, GT, h_samples=Y, runtime_ms=201)
    assert (slow.accuracy, slow.false_positives, slow.false_negatives) == (0.0, 0.0, 1.0)
