"""Create deterministic sequence-level manifests from normalized road labels."""
import argparse
from pathlib import Path

from ml.datasets.indian_roads import create_indian_split_manifests, load_indian_annotations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", nargs="+", required=True, type=Path,
                        help="normalized JSONL files, e.g. TuSimple and reviewed Indian lane labels")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ratios", nargs=3, type=float, default=(.8, .1, .1), metavar=("TRAIN", "VAL", "TEST"))
    args = parser.parse_args()
    examples = load_indian_annotations(args.labels)
    manifests = create_indian_split_manifests(examples, args.output, tuple(args.ratios), args.seed)
    print(f"Loaded {len(examples)} labels from {len({e.source_dataset for e in examples})} dataset(s)")
    for split, path in manifests.items():
        print(f"{split}: {path}")


if __name__ == "__main__":
    main()
