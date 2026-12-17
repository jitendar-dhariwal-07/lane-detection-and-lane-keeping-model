import numpy as np

from ml.lane_keeping.pipeline import LaneKeepingPipeline


def lane(x):
    return [[x, 100], [x, 200], [x, 300]]


class Predictor:
    def __init__(self, lanes, confidences=None):
        self.lanes = lanes
        self.confidences = confidences or [.9] * len(lanes)

    def predict_with_confidence(self, image):
        return self.lanes, self.confidences, 2.0


def run(lanes, confidences=None):
    return LaneKeepingPipeline(Predictor(lanes, confidences)).process(np.zeros((400, 400, 3), np.uint8), 0)


def test_no_detected_lane_never_invents_offset_or_breach():
    result = run([])
    assert result["lane_visibility"] == "LANE_MARKINGS_NOT_VISIBLE"
    assert result["analysis_available"] is False
    assert result["normalized_offset"] is None
    assert result["status"] == "UNAVAILABLE"
    assert result["events"] == []
    assert result["infrastructure"]["classification"] == "NOT_EVALUATED"


def test_single_lane_and_unpaired_lines_are_explicitly_unavailable():
    one = run([lane(100)])
    assert one["lane_visibility"] == "ONE_LANE_VISIBLE"
    assert one["unavailability_reason"] == "reliable_lane_pair_not_found"
    unpaired = run([lane(230), lane(350)])
    assert unpaired["lane_visibility"] == "PARTIAL_LANES"
    assert unpaired["normalized_offset"] is None


def test_reliable_pair_reports_side_confidence_and_available_offset():
    result = run([lane(100), lane(280)], [.8, .95])
    assert result["lane_visibility"] == "LANES_VISIBLE"
    assert result["analysis_available"] is True
    assert result["left_lane_confidence"] == .8
    assert result["right_lane_confidence"] == .95
    assert result["normalized_offset"] is not None
