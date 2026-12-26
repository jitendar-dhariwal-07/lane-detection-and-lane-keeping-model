"""Normalize verified lane annotations for shared training."""
import argparse
import json
from pathlib import Path
from ml.datasets.cvat_lanes import convert_cvat_xml
from ml.datasets.tusimple import load_annotations


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", choices=["tusimple", "ild", "idd", "siddi"], required=True)
    p.add_argument("--format", choices=["tusimple-jsonl", "cvat-xml"], required=True)
    p.add_argument("--input", nargs="+", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--lane-label", action="append", default=[])
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.format == "cvat-xml":
        if len(args.input) != 1 or not args.lane_label:
            p.error("CVAT requires one XML file and verified painted-lane labels")
        count = convert_cvat_xml(args.input[0], args.output, source_dataset=args.dataset,
                                 lane_labels=tuple(args.lane_label))
    else:
        if args.dataset != "tusimple":
            p.error("TuSimple JSONL mode is reserved for the original TuSimple dataset")
        examples = load_annotations(args.input)
        with args.output.open("w", encoding="utf-8") as stream:
            for ex in examples:
                row = {"raw_file": ex.raw_file, "lanes": ex.lanes, "h_samples": ex.h_samples,
                       "image_width": ex.image_width, "image_height": ex.image_height,
                       "source_dataset": "TuSimple", "sequence_id": Path(ex.raw_file).parent.as_posix(),
                       "road_type": "highway"}
                stream.write(json.dumps(row) + chr(10))
        count = len(examples)
    print("Normalized images:", count)


if __name__ == "__main__":
    main()
