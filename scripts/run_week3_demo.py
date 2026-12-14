"""Run the Week 3 lane keeping pipeline on real video and selected images."""
from __future__ import annotations

import argparse
import csv
import json
import time
import ctypes
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import torch

from ml.inference.predictor import LanePredictor
from ml.lane_keeping.pipeline import LaneKeepingPipeline


def memory_status():
    class Memory(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    value = Memory(); value.dwLength = ctypes.sizeof(Memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
        return None
    return {"total_ram_gb": round(value.ullTotalPhys / 1024**3, 2),
            "available_ram_gb": round(value.ullAvailPhys / 1024**3, 2),
            "memory_load_pct": value.dwMemoryLoad}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--output-dir", default="reports/week3")
    parser.add_argument("--example-dir", default="reports/week2/examples")
    args = parser.parse_args()
    out_dir = Path(args.output_dir); image_dir = out_dir / "examples"
    image_dir.mkdir(parents=True, exist_ok=True)
    predictor = LanePredictor(args.checkpoint)
    if predictor.device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(predictor.device)

    examples = []
    source_examples = Path(args.example_dir)
    for path in sorted(source_examples.glob("failure_*.jpg")) + sorted(source_examples.glob("strong_*.jpg")):
        image = cv2.imread(str(path))
        if image is None:
            continue
        pipe = LaneKeepingPipeline(predictor)
        result = pipe.process(image, 0.0)
        target = image_dir / f"{path.stem}_week3.jpg"
        if not cv2.imwrite(str(target), result["annotated"]):
            raise OSError(f"unable to write {target}")
        examples.append({"source": str(path), "annotated": str(target),
                         "status": result["status"], "offset": result["normalized_offset"],
                         "confidence": result["confidence"], "latency_ms": result["latency_ms"]})

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise ValueError(f"cannot open video: {args.video}")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    source_fps = cap.get(cv2.CAP_PROP_FPS)
    if not (source_fps > 0 and source_fps < float("inf")):
        source_fps = 30.0
    if width <= 0 or height <= 0 or width > 3840 or height > 2160:
        cap.release(); raise ValueError("input video dimensions must be within 3840x2160")
    output_video = out_dir / "week3_annotated.mp4"
    writer = cv2.VideoWriter(str(output_video), cv2.VideoWriter_fourcc(*"mp4v"), source_fps, (width, height))
    if not writer.isOpened():
        cap.release(); raise OSError(f"cannot create output video: {output_video}")
    pipe = LaneKeepingPipeline(predictor)
    valid = outside = count = 0; model_ms = 0.0; started = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            result = pipe.process(frame, count / source_fps)
            writer.write(result["annotated"])
            count += 1; model_ms += result["latency_ms"]
            valid += int(result["normalized_offset"] is not None)
            outside += int(result["status"].startswith("BREACH"))
        pipe.finish()
    finally:
        cap.release(); writer.release()
    if not count:
        raise ValueError("input video contains no readable frames")
    elapsed = time.perf_counter() - started
    events = pipe.events.snapshot()
    report = {
        "note": "Actual Week 2 checkpoint inference; this is a pipeline demonstration, not a new accuracy evaluation.",
        "checkpoint": str(Path(args.checkpoint).resolve()),
        "source_video": str(Path(args.video).resolve()),
        "video_output": str(output_video), "frames": count, "source_fps": source_fps,
        "valid_lane_frames": valid, "breach_frames": outside,
        "lane_keeping_pct_over_valid_frames": round(100 * (valid - outside) / valid, 2) if valid else None,
        "breach_count": len(events), "breach_events": events,
        "model_mean_latency_ms": model_ms / count,
        "end_to_end_fps": count / elapsed,
        "offset_definition": "(image_center_x - lane_center_x) / (lane_width_px / 2); positive means right of lane center",
        "thresholds": {"drift": .20, "breach": .65, "release": .55,
                       "meaning": "demo thresholds; not safety standards"},
        "selected_validation_examples": examples,
        "failure_case_analysis": {
            "curved_road": "failure_01 from the Week 2 validation examples; curved-road lane assignment was already identified as unstable.",
            "shadow_and_vehicles": "failure_02 from the Week 2 validation examples; shadow and vehicle occlusion produce jagged lane predictions.",
            "incorrect_lane_assignment": "failure_03 produced BREACH_LEFT at offset -0.653, but visual review shows poor/interchange lane assignments; treat this as a false demo breach, not ground truth vehicle position.",
            "glare_and_faded_markings": "not represented clearly in the available selected validation samples; behavior remains unverified.",
            "missing_lanes": "geometry reports UNAVAILABLE when no confident lane pair brackets image center; no coordinate is substituted.",
            "occlusions": "confidence and geometry checks reduce invalid pairs but do not prevent a confident incorrect lane pair; see failure_03_week3.jpg."
        },
        "resource_usage": {"system": memory_status(),
            "cuda_peak_allocated_mb": round(torch.cuda.max_memory_allocated(predictor.device) / 1024**2, 1)
                if predictor.device.type == "cuda" else None,
            "cuda_peak_reserved_mb": round(torch.cuda.max_memory_reserved(predictor.device) / 1024**2, 1)
                if predictor.device.type == "cuda" else None},
    }
    report_path = out_dir / "run_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (out_dir / "breach_events.csv").open("w", newline="", encoding="utf-8") as stream:
        columns = ["event_id", "direction", "start_frame", "end_frame", "start_sec", "end_sec",
                   "duration_sec", "peak_offset"]
        writer_csv = csv.DictWriter(stream, fieldnames=columns)
        writer_csv.writeheader(); writer_csv.writerows(events)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
