"""Audit reviewed lane annotations without converting scene masks into lanes."""
import argparse
import json
from pathlib import Path

import cv2
from ml.datasets.indian_roads import parse_indian_annotation
from ml.datasets.tusimple import resolve_image

# ILD and SIDDI exports require verified lane labels. IDD scene masks use
# IDDSceneDataset instead and cannot be passed to the lane trainer.
LANE_DATASETS = {"tusimple", "ild", "siddi", "idd"}


def audit(labels, root, dataset):
    accepted, skipped, seen = [], [], set()
    for path in labels:
        with Path(path).open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    ex = parse_indian_annotation(row, path)
                    image = cv2.imread(str(resolve_image(root, ex.lanes)))
                    if image is None:
                        raise ValueError("image unavailable")
                    if ex.image_width and image.shape[:2] != (ex.image_height, ex.image_width):
                        raise ValueError("image dimensions differ from annotation")
                    key = ex.lanes.raw_file.replace(chr(92), "/")
                    if key in seen:
                        raise ValueError("duplicate image")
                    seen.add(key)
                    accepted.append({"image": key, "sequence_id": ex.sequence_id,
                                     "source_dataset": ex.source_dataset})
                except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                    skipped.append({"file": str(path), "line": line_no, "reason": str(exc)})
    return {"dataset": dataset, "accepted": len(accepted), "skipped": skipped,
            "sequences": len({r["sequence_id"] for r in accepted}), "records": accepted}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", choices=sorted(LANE_DATASETS), required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--labels", nargs="+", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    result = audit(args.labels, args.root, args.dataset)
    Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Accepted:", result["accepted"], "Skipped:", len(result["skipped"]))


if __name__ == "__main__":
    main()
