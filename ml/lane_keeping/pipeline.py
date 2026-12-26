"""One-frame-at-a-time shared inference and lane-keeping pipeline."""
import cv2
import numpy as np
from ml.lane_keeping.events import BreachEvents
from ml.lane_keeping.geometry import estimate_lane
from ml.lane_keeping.state import LaneState
from ml.lane_keeping.temporal import OffsetSmoother
from ml.lane_keeping.visibility import assess_lane_visibility
from ml.lane_keeping.vehicle import VehicleProfile


class LaneKeepingPipeline:
    def __init__(self, predictor, *, drift_threshold=.20, breach_threshold=.65,
                 breach_release=.55, smoothing_tau=.20, reference_y_ratio=.75,
                 min_confidence=.35, vehicle_profile=None):
        self.predictor = predictor
        self.smoother = OffsetSmoother(smoothing_tau)
        self.state = LaneState(drift_threshold, breach_threshold, breach_release)
        self.events = BreachEvents()
        self.reference_y_ratio = reference_y_ratio
        self.min_confidence = min_confidence
        self.vehicle_profile = vehicle_profile or VehicleProfile(reference_y_ratio=reference_y_ratio)
        self._breach_candidate = None
        self._breach_since = None
        self.minimum_breach_sec = .3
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
                                 reference_y_ratio=self.vehicle_profile.reference_y_ratio,
                                 reference_x_ratio=self.vehicle_profile.reference_x_ratio,
                                 min_confidence=self.min_confidence)
        visibility = assess_lane_visibility(lanes, confidences, geometry,
                                            min_confidence=self.min_confidence)
        raw = geometry["normalized_offset"] if geometry else None
        offset = self.smoother.update(raw, timestamp_sec)
        state = self.state.update(offset)
        if state.startswith("BREACH_"):
            if self._breach_candidate != state or self._breach_since is None or timestamp_sec < self._breach_since:
                self._breach_candidate, self._breach_since = state, timestamp_sec
            if timestamp_sec - self._breach_since < self.minimum_breach_sec:
                state = state.replace("BREACH_", "DRIFTING_")
        else:
            self._breach_candidate = self._breach_since = None
        self.frames += 1
        if offset is not None:
            self.valid_frames += 1
            if state.startswith("BREACH"):
                self.outside_frames += 1
        frame_index = self.frames - 1
        self.events.update(state, offset, frame_index, timestamp_sec)
        annotated = image.copy()
        is_breach = state.startswith("BREACH")
        is_available = bool(visibility["analysis_available"] and geometry is not None and state != "UNAVAILABLE")
        min_dim = min(h, w)
        line_thickness = max(2, int(round(min_dim / 180)))
        secondary_thickness = max(1, line_thickness // 2)
        dot_radius = max(4, int(round(min_dim / 100)))
        font_scale = max(0.45, min(1.3, min_dim / 900.0))
        font_thickness = max(1, int(round(font_scale * 2.2)))

        if is_available:
            # Green for reliable in-lane (MAINTAINING / DRIFTING_*), Red for BREACH_*
            lane_color = (60, 60, 235) if is_breach else (70, 210, 90)
            fill_alpha = 0.24 if is_breach else 0.20

            left_pts = np.asarray([p for p in geometry["left_lane"] if p[0] >= 0], np.int32)
            right_pts = np.asarray([p for p in geometry["right_lane"] if p[0] >= 0], np.int32)

            if len(left_pts) > 1 and len(right_pts) > 1:
                polygon = np.vstack([left_pts, right_pts[::-1]])
                overlay_fill = annotated.copy()
                cv2.fillPoly(overlay_fill, [polygon], lane_color)
                cv2.addWeighted(overlay_fill, fill_alpha, annotated, 1.0 - fill_alpha, 0, annotated)

            # Secondary detected lanes in subtle muted teal
            for lane in lanes:
                if lane is geometry["left_lane"] or lane is geometry["right_lane"]:
                    continue
                pts = np.asarray([p for p in lane if p[0] >= 0], np.int32)
                if len(pts) > 1:
                    cv2.polylines(annotated, [pts], False, (180, 160, 70), secondary_thickness, cv2.LINE_AA)

            if len(left_pts) > 1:
                cv2.polylines(annotated, [left_pts], False, lane_color, line_thickness, cv2.LINE_AA)
            if len(right_pts) > 1:
                cv2.polylines(annotated, [right_pts], False, lane_color, line_thickness, cv2.LINE_AA)

            y = int(geometry["reference_y"])
            cv2.circle(annotated, (int(round(geometry["lane_center_x"])), y), dot_radius, (255, 255, 0), -1)
            cv2.line(
                annotated,
                (int(geometry["vehicle_reference_x"]), max(0, y - dot_radius * 2)),
                (int(geometry["vehicle_reference_x"]), min(h - 1, y + dot_radius * 2)),
                (255, 255, 255),
                max(1, line_thickness // 2),
                cv2.LINE_AA,
            )
        else:
            # Uncertain / unavailable: muted amber-slate polylines, never falsely red
            for lane in lanes:
                pts = np.asarray([p for p in lane if p[0] >= 0], np.int32)
                if len(pts) > 1:
                    cv2.polylines(annotated, [pts], False, (120, 170, 210), secondary_thickness, cv2.LINE_AA)

        label = (
            f"{state}  offset={offset:+.2f}"
            if (is_available and offset is not None)
            else "UNCERTAIN / UNAVAILABLE - lane geometry unreliable"
        )
        banner_bg = (25, 25, 110) if is_breach else ((25, 80, 35) if is_available else (55, 65, 80))
        banner_fg = (255, 255, 255) if (is_breach or is_available) else (130, 200, 240)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, font_thickness)
        pad = max(8, int(round(min_dim / 60)))
        cv2.rectangle(annotated, (pad, pad), (min(w - pad, pad * 3 + tw), min(h - pad, pad * 3 + th)), banner_bg, -1)
        cv2.putText(annotated, label, (pad * 2, pad * 2 + th), cv2.FONT_HERSHEY_SIMPLEX, font_scale, banner_fg, font_thickness, cv2.LINE_AA)
        return {
            "lanes": lanes, "confidence": geometry["confidence"] * .8 if geometry else None,
            "calibration_status": "approximate_image_space",
            "lane_visibility": visibility["state"],
            "unavailability_reason": None if geometry else "reliable_lane_pair_not_found",
            "vehicle_drive_side": self.vehicle_profile.drive_side,
            "reference_method": self.vehicle_profile.reference_method,
            "lane_visibility_state": visibility["state"],
            "confident_lane_count": visibility["confident_lane_count"],
            "analysis_available": visibility["analysis_available"],
            "uncertainty_reasons": visibility["uncertainty_reasons"],
            "lane_confidence_left": geometry["left_confidence"] if geometry else None,
            "lane_confidence_right": geometry["right_confidence"] if geometry else None,
            "road_environment_category": None,
            "infrastructure_detections": None,
            "road_scene_analysis_available": False,
            "road_scene_unavailable_reason": "no_road_scene_segmenter_configured",
            "lane_confidences": [float(value) for value in confidences],
            "left_lane_confidence": (float(confidences[geometry["left_lane_index"]]) if geometry else None),
            "right_lane_confidence": (float(confidences[geometry["right_lane_index"]]) if geometry else None),
            "geometry": geometry, "raw_offset": raw, "normalized_offset": offset,
            "lane_visibility": visibility["state"],
            "unavailability_reason": None if geometry else "reliable_lane_pair_not_found",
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
