"""Convert reviewed CVAT image XML to sequence-tagged lane JSONL."""
import argparse

from ml.datasets.cvat_lanes import convert_cvat_xml


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="CVAT XML export")
    parser.add_argument("--output", required=True, help="normalized JSONL destination")
    parser.add_argument("--dataset", required=True, help="dataset/source release identifier")
    parser.add_argument("--lane-label", action="append", required=True,
                        help="verified painted-lane label name; repeat as needed; road edges/dividers are excluded")
    parser.add_argument("--row-step", type=int, default=8)
    args = parser.parse_args()
    count = convert_cvat_xml(args.input, args.output, source_dataset=args.dataset,
                             lane_labels=tuple(args.lane_label), row_step=args.row_step)
    print(f"Converted {count} images to {args.output}")


if __name__ == "__main__":
    main()
