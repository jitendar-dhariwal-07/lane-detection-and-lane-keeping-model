"""Describe lane detector evidence without inferring scene semantics."""
LANE_VISIBILITY_STATES = (
    "LANES_VISIBLE", "PARTIAL_LANES", "ONE_LANE_VISIBLE", "LANE_MARKINGS_NOT_VISIBLE",
    "INFRASTRUCTURE_AMBIGUITY", "TEMPORARY_LANE_LAYOUT", "UNAVAILABLE",
)


def assess_lane_visibility(lanes, confidences, geometry, *, min_confidence=.35):
    count = int(sum(
        index < len(confidences) and confidences[index] >= min_confidence
        and sum(x >= 0 and y >= 0 for x, y in lane) >= 2
        for index, lane in enumerate(lanes)
    ))
    if geometry is not None:
        state, reasons = "LANES_VISIBLE", []
    elif count == 1:
        state, reasons = "ONE_LANE_VISIBLE", ["only_one_confident_lane_prediction"]
    elif count > 1:
        state, reasons = "PARTIAL_LANES", ["no_valid_lane_pair"]
    else:
        state = "LANE_MARKINGS_NOT_VISIBLE"
        reasons = ["no_confident_lane_prediction_scene_absence_unverified"]
    return {"state": state, "confident_lane_count": count,
            "analysis_available": geometry is not None, "uncertainty_reasons": reasons}
