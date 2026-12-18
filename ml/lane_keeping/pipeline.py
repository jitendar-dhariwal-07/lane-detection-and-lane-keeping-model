"""One-frame-at-a-time shared inference and lane-keeping pipeline."""
import cv2
import numpy as np
from ml.lane_keeping.events import BreachEvents
from ml.lane_keeping.geometry import estimate_lane
from ml.lane_keeping.state import LaneState
from ml.lane_keeping.temporal import OffsetSmoother


class LaneKeepingPipeline:
    def __init__(self, predictor, *, drift_threshold=.20, breach_threshold=.65,
                 breach_release=.55, smoothing_tau=.20, reference_y_ratio=.75,
                 min_confidence=.35):
        self.predictor = predictor
        self.smoother = OffsetSmoother(smoothing_tau)
        self.state = LaneState(drift_threshold, breach_threshold, breach_release)
        self.events = BreachEvents()
        self.reference_y_ratio = reference_y_ratio
        self.min_confidence = min_confidence
        self.frames = 0
        self.valid_frames = 0
        self.outside_frames = 0

    def process(self, image, timestamp_sec=None):
        if image is None or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("expected a non-empty BGR image")
        timestamp_sec = float(timestamp_sec if timestamp_sec is not None else self.frames / 30)
        lanes, confidences, latency = self.predictor.predict_with_confidence(image)
        h, w = image.shape[:2]
        geometry = estimate_lane(lanes, confidences, w, h,
                                 reference_y_ratio=self.reference_y_ratio,
                                 min_confidence=self.min_confidence)
        raw = geometry["normalized_offset"] if geometry else None
        offset = self.smoother.update(raw, timestamp_sec)
        state = self.state.update(offset)
        if geometry:
            lane_visibility, unavailable_reason = "LANES_VISIBLE", None
        elif len(lanes) == 1:
            lane_visibility, unavailable_reason = "ONE_LANE_VISIBLE", "reliable_lane_pair_not_found"
        elif len(lanes) > 1:
            lane_visibility, unavailable_reason = "PARTIAL_LANES", "detected_lanes_do_not_form_reliable_pair"
        else:
            lane_visibility, unavailable_reason = "LANE_MARKINGS_NOT_VISIBLE", "lane_detector_returned_no_lines"
        self.frames += 1
        if offset is not None:
            self.valid_frames += 1
            if state.startswith("BREACH"):
                self.outside_frames += 1
        frame_index = self.frames - 1
        self.events.update(state, offset, frame_index, timestamp_sec)
        annotated = image.copy()
        # Draw only geometry that supports a reliable lane pair. The overlay colour
        # comes from this frame's actual state; detector-only traces stay yellow.
        if geometry:
            overlay = (0, 0, 235) if state.startswith("BREACH") else (45, 190, 95)
            visible_lanes = (geometry["left_lane"], geometry["right_lane"])
        else:
            overlay = (0, 190, 245)
            visible_lanes = lanes
        for lane in visible_lanes:
            pts = np.asarray([p for p in lane if p[0] >= 0 and p[1] >= 0], np.int32)
            if len(pts) > 1:
                cv2.polylines(annotated, [pts], False, overlay, 4, cv2.LINE_AA)
        if geometry:
            y = int(geometry["reference_y"])
            lane_center_x = int(round(geometry["lane_center_x"]))
            vehicle_x = w // 2
            cv2.line(annotated, (vehicle_x, y), (lane_center_x, y), overlay, 2, cv2.LINE_AA)
            cv2.circle(annotated, (lane_center_x, y), 7, overlay, -1)
            cv2.line(annotated, (vehicle_x, h - 1), (vehicle_x, max(0, y - 14)), overlay, 2, cv2.LINE_AA)
            label = f"{state}  offset={offset:+.2f}  confidence={geometry['confidence']:.2f}"
        else:
            label = f"UNAVAILABLE  {lane_visibility}"
        cv2.putText(annotated, label, (16, 32), cv2.FONT_HERSHEY_SIMPLEX, .7,
                    overlay, 2, cv2.LINE_AA)
        return {
            "lanes": lanes, "confidence": geometry["confidence"] if geometry else None,
            "lane_confidences": [float(value) for value in confidences],
            "left_lane_confidence": (float(confidences[geometry["left_lane_index"]]) if geometry else None),
            "right_lane_confidence": (float(confidences[geometry["right_lane_index"]]) if geometry else None),
            "geometry": geometry, "raw_offset": raw, "normalized_offset": offset,
            "lane_visibility": lane_visibility, "analysis_available": geometry is not None,
            "unavailability_reason": unavailable_reason,
            "observation_scope": "lane_detector_output",
            "environment_category": "UNKNOWN",
            "infrastructure": {"classification": "NOT_EVALUATED", "confidence": None,
                               "warnings": [], "reason": "no infrastructure model is configured"},
            "status": state, "breach_active": state.startswith("BREACH"),
            "breach_count": len(self.events.events) + int(self.events.active is not None),
            "events": self.events.snapshot(), "latency_ms": float(latency), "annotated": annotated,
        }

    def finish(self):
        self.events.close()
