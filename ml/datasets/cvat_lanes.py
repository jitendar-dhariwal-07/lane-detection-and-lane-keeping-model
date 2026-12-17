"""Convert CVAT image XML to the normalized painted-lane JSONL schema.

The converter deliberately ignores generic labels such as ``lane``, road
edges, medians, curbs and barriers. Configure a label only after verifying it
means painted lane markings in the source annotation guide.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from ml.datasets.indian_roads import INFRASTRUCTURE_TYPES, LANE_VISIBILITY_STATES, ROAD_CONDITIONS, ROAD_TYPES


def convert_cvat_xml(xml_path, output_path, *, source_dataset, lane_labels=("painted_lane_marking",), row_step=8):
    if row_step <= 0:
        raise ValueError("row_step must be positive")
    root = ET.parse(xml_path).getroot()
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    converted = 0
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        for image in root.findall("image"):
            name = image.get("name")
            width, height = int(image.get("width", 0)), int(image.get("height", 0))
            attrs = {node.get("name"): (node.text or "").strip()
                     for node in image.findall("attribute") if node.get("name")}
            sequence_id = attrs.get("sequence_id")
            if not name or width <= 0 or height <= 0:
                raise ValueError("each CVAT image needs name, positive width and height")
            if not sequence_id:
                raise ValueError(f"{name}: sequence_id attribute is required for leakage-safe splits")
            for key, value, allowed in (("road_type", attrs.get("road_type", "unknown"), ROAD_TYPES),
                                        ("infrastructure", attrs.get("infrastructure", "unknown"), INFRASTRUCTURE_TYPES),
                                        ("lane_visibility", attrs.get("lane_visibility", "UNAVAILABLE"), LANE_VISIBILITY_STATES)):
                if value not in allowed:
                    raise ValueError(f"{name}: unsupported {key} value {value!r}")
            condition_tags = [tag.strip() for tag in attrs.get("condition_tags", "").split(",") if tag.strip()]
            if any(tag not in ROAD_CONDITIONS for tag in condition_tags):
                raise ValueError(f"{name}: condition_tags contains an unsupported value")
            ys = list(range(0, height, row_step))
            lanes = []
            for polyline in image.findall("polyline"):
                if polyline.get("label") not in lane_labels:
                    continue
                points = []
                for token in (polyline.get("points") or "").split(";"):
                    try:
                        x, y = (float(value) for value in token.split(","))
                    except (ValueError, TypeError):
                        continue
                    points.append((x, y))
                if len(points) < 2:
                    continue
                points.sort(key=lambda point: point[1])
                unique = []
                for point in points:
                    if unique and point[1] == unique[-1][1]:
                        unique[-1] = point
                    else:
                        unique.append(point)
                if len(unique) < 2:
                    continue
                lane = [-2] * len(ys)
                for i, y in enumerate(ys):
                    if unique[0][1] <= y <= unique[-1][1]:
                        x = _interpolate(unique, y)
                        if 0 <= x < width:
                            lane[i] = int(round(x))
                lanes.append(lane)
            reference_row = min(range(len(ys)), key=lambda i: abs(ys[i] - height * .75)) if ys else 0
            lanes.sort(key=lambda lane: lane[reference_row] if lane and lane[reference_row] >= 0
                       else min((x for x in lane if x >= 0), default=width + 1))
            row = {"raw_file": name.replace("\\", "/"), "lanes": lanes, "h_samples": ys,
                   "source_dataset": source_dataset, "sequence_id": sequence_id,
                   "image_width": width, "image_height": height,
                   "road_type": attrs.get("road_type", "unknown"),
                   "infrastructure": attrs.get("infrastructure", "unknown"),
                   "lane_visibility": attrs.get("lane_visibility", "UNAVAILABLE")}
            row["condition_tags"] = condition_tags
            stream.write(json.dumps(row, separators=(",", ":")) + "\n")
            converted += 1
    return converted


def _interpolate(points, y):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if y0 <= y <= y1:
            return x0 if y1 == y0 else x0 + (x1 - x0) * (y - y0) / (y1 - y0)
    return points[-1][0]
