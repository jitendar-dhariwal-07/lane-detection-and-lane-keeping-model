"""Generate a local weekly PDF from explicitly selected completed session reports."""
import argparse
from datetime import date
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml.lane_keeping.analytics import weekly_report
from ml.lane_keeping.weekly_pdf import write_weekly_pdf


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sessions", type=Path, nargs="+", required=True)
    parser.add_argument("--week-start", type=date.fromisoformat, required=True)
    parser.add_argument("--timezone", required=True)
    parser.add_argument("--minimum-valid-seconds", type=float, default=60)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    records = []
    for path in args.sessions:
        report = json.loads(path.read_text(encoding="utf-8"))
        if not report.get("started_at") or "analysis_summary" not in report:
            parser.error(f"{path} lacks a timestamp or duration summary; reanalyse the video")
        records.append({"session_id": report["session_id"], "started_at": report["started_at"],
                        "summary": report["analysis_summary"]})
    result = weekly_report(records, args.week_start, args.timezone,
                           minimum_valid_seconds=args.minimum_valid_seconds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    print(write_weekly_pdf(result, str(args.output)))


if __name__ == "__main__":
    main()
