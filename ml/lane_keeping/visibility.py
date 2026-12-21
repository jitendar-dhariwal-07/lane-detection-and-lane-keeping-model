"""Conservative lane-visibility reporting for detector output."""

from __future__ import annotations

LANE_VISIBILITY_STATES = (
    "LANES_VISIBLE",
    "PARTIAL_LANES",
    "ONE_LANE_VISIBLE",
    "LANE_MARKINGS_NOT_VISIBLE",
    "INFRASTRUCTURE_AMBIGUITY",
    "TEMPORARY_LANE_LAYOUT",
    "UNAVAILABLE",
)


def assess_lane_visibility(lanes, confidences, geometry, *, min_confidence):
    """Summarize what the lane detector can support without inferring scene context."""
    confident_count = sum(
        1 for confidence in confidences
        if confidence is not None and float(confidence) >= min_confidence
    )

    if geometry is not None:
        state = "LANES_VISIBLE"
        analysis_available = True
        reasons = []
        confident_count = max(2, confident_count)
    elif confident_count == 1:
        state = "ONE_LANE_VISIBLE"
        analysis_available = False
        reasons = ["only_one_reliable_lane_detected"]
    elif confident_count > 1:
        state = "PARTIAL_LANES"
        analysis_available = False
        reasons = ["reliable_lane_pair_not_found"]
    elif lanes:
        state = "LANE_MARKINGS_NOT_VISIBLE"
        analysis_available = False
        reasons = ["no_confident_lane_markings_detected"]
    else:
        state = "LANE_MARKINGS_NOT_VISIBLE"
        analysis_available = False
        reasons = ["lane_detector_returned_no_lines"]

    return {
        "state": state,
        "confident_lane_count": confident_count,
        "analysis_available": analysis_available,
        "uncertainty_reasons": reasons,
    }
