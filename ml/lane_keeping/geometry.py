"""Image-space lane geometry. Positive offset means right of the lane center."""
from __future__ import annotations

import math
import numpy as np


def _x_at_y(points, y):
    valid = sorted((float(py), float(px)) for px, py in points if px >= 0 and py >= 0)
    if len(valid) < 2 or y < valid[0][0] or y > valid[-1][0]:
        return None
    ys = np.asarray([p[0] for p in valid], dtype=np.float64)
    xs = np.asarray([p[1] for p in valid], dtype=np.float64)
    return float(np.interp(y, ys, xs))


def estimate_lane(lanes, confidences, image_width, image_height, *, reference_y_ratio=.75,
                  min_confidence=.35, min_width_ratio=.15, max_width_ratio=.95,
                  reference_x_ratio=.5):
    """Choose a plausible adjacent pair bracketing image center; otherwise unavailable."""
    if image_width <= 0 or image_height <= 0 or len(lanes) < 2:
        return None
    y = float(image_height) * reference_y_ratio
    candidates = []
    for index, lane in enumerate(lanes):
        conf = float(confidences[index]) if index < len(confidences) else 0.0
        x = _x_at_y(lane, y)
        if x is not None and math.isfinite(x) and conf >= min_confidence:
            candidates.append((x, conf, lane, index))
    candidates.sort(key=lambda item: item[0])
    if not 0 < reference_x_ratio < 1:
        raise ValueError("reference_x_ratio must be between 0 and 1")
    center_x = image_width * reference_x_ratio
    pairs = []
    for i, left in enumerate(candidates):
        for right in candidates[i + 1:]:
            width = right[0] - left[0]
            mid = (left[0] + right[0]) / 2
            if (min_width_ratio * image_width <= width <= max_width_ratio * image_width
                    and left[0] <= center_x <= right[0]):
                confidence = (left[1] + right[1]) / 2
                score = abs(mid - center_x) / image_width + (1 - confidence)
                pairs.append((score, left, right, mid, width, confidence))
    if not pairs:
        return None
    _, left, right, mid, width, confidence = min(pairs, key=lambda item: item[0])
    # Half-lane-width normalization: approximately -1/+1 at either lane boundary.
    offset = (center_x - mid) / (width / 2)
    return {
        "left_lane": left[2], "right_lane": right[2],
        "left_confidence": float(left[1]), "right_confidence": float(right[1]),
        "left_lane_index": left[3], "right_lane_index": right[3],
        "left_x": left[0], "right_x": right[0], "lane_center_x": mid,
        "lane_width_px": width, "reference_y": y,
        "vehicle_reference_x": center_x,
        "normalized_offset": float(offset), "confidence": float(confidence),
    }
