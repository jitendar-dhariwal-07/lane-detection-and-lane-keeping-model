import numpy as np
import pytest

from ml.datasets.indian_roads import parse_indian_annotation
from ml.evaluation.road_conditions import (evaluate_breach_events, evaluate_frame_states,
                                           evaluate_lane_visibility, evaluate_offset_error,
                                           evaluate_temporal_stability)
from ml.evaluation.road_context import (evaluate_infrastructure_confusions,
                                        evaluate_masks_by_context)


def example(**overrides):
    data = {"raw_file": "seq/image.jpg", "lanes": [[1, 2]], "h_samples": [1, 2],
            "source_dataset": "custom-reviewed", "sequence_id": "seq",
            "lane_visibility": "LANES_VISIBLE", "condition_tags": ["NIGHT"]}
    data.update(overrides)
    return parse_indian_annotation(data)


def test_mask_eval_reports_iou_and_condition_subset():
    gt = np.zeros((8, 8), bool); gt[2:5, 3] = True
    pred = gt.copy()
    result = evaluate_masks_by_context([example()], [gt], [pred])
    assert result["overall"]["iou"] == 1
    assert result["by_condition"][0]["condition"] == "NIGHT"
    assert result["by_condition"][0]["metrics"]["lane_detection_failure_rate"] == 0


def test_infrastructure_overlap_and_shape_validation():
    lane = np.zeros((4, 4), bool); lane[1, 1:3] = True
    divider = np.zeros_like(lane); divider[1, 1:3] = True
    assert evaluate_infrastructure_confusions([lane], {"divider": [divider]})["divider"]["false_positive_rate"] == 1
    with pytest.raises(ValueError):
        evaluate_infrastructure_confusions([lane], {"divider": [np.zeros((2, 2), bool)]})


def test_visibility_offset_state_and_breach_metrics():
    visibility = evaluate_lane_visibility(["LANE_MARKINGS_NOT_VISIBLE", "LANES_VISIBLE"],
                                          ["LANE_MARKINGS_NOT_VISIBLE", "PARTIAL_LANES"])
    assert visibility["missing_marking_recognition"]["recall"] == 1
    assert evaluate_offset_error([0, None, .5], [.1, .2, .3])["mae"] == pytest.approx(.15)
    assert evaluate_frame_states(["MAINTAINING"], ["MAINTAINING"])["accuracy"] == 1
    assert evaluate_temporal_stability(["MAINTAINING", "DRIFTING"], [0, 2])["state_transitions"] == 1
    event = {"direction": "LEFT", "start_frame": 10, "end_frame": 20}
    assert evaluate_breach_events([event], [event])["precision"] == 1
    assert evaluate_breach_events([event], [])["recall"] == 0
