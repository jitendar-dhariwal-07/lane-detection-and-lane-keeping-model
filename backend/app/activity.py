"""Local, single-user activity summaries for weekly reporting."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from ml.lane_keeping.analytics import weekly_report


class ActivityStore:
    def __init__(self, root):
        self.root = Path(root) / "_activity"

    def save(self, session_id, started_at, summary, vehicle, source):
        if not summary or not summary.get("frames"):
            return
        self.root.mkdir(parents=True, exist_ok=True)
        record = {"session_id": session_id, "started_at": started_at, "summary": summary,
                  "vehicle": vehicle, "source": source}
        destination = self.root / (session_id + ".json")
        temporary = self.root / (session_id + ".tmp")
        temporary.write_text(json.dumps(record), encoding="utf-8")
        temporary.replace(destination)

    def import_existing(self):
        for path in self.root.parent.glob("*/report.json"):
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
                if report.get("started_at") and report.get("analysis_summary"):
                    self.save(report["session_id"], report["started_at"], report["analysis_summary"],
                              report.get("vehicle_profile"), "video")
            except (ValueError, KeyError, OSError):
                continue

    def records(self):
        if not self.root.exists():
            return []
        records = []
        for path in sorted(self.root.glob("*.json")):
            try:
                records.append(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                continue
        return records

    def weekly(self, week_start, zone, minimum_seconds):
        records = self.records()
        report = weekly_report(records, week_start, zone, minimum_valid_seconds=minimum_seconds)
        previous = weekly_report(records, week_start - timedelta(days=7), zone,
                                 minimum_valid_seconds=minimum_seconds)
        tz = ZoneInfo(zone)
        starts = []
        for record in records:
            started = datetime.fromisoformat(record["started_at"]).astimezone(tz).date()
            starts.append(started - timedelta(days=started.weekday()))
        first = min(starts, default=week_start)
        report["week_number"] = max(1, (week_start - first).days // 7 + 1)
        report["available_weeks"] = sorted({d.isoformat() for d in starts} | {week_start.isoformat()}, reverse=True)
        report["previous_lane_keeping_pct"] = previous["lane_keeping_pct"]
        current = report["lane_keeping_pct"]
        prior = previous["lane_keeping_pct"]
        report["change_percentage_points"] = current - prior if current is not None and prior is not None else None
        valid_days = [d for d in report["daily"] if d["lane_keeping_pct"] is not None]
        report["best_day"] = max(valid_days, key=lambda d: d["lane_keeping_pct"])["date"] if valid_days else None
        report["highest_breach_day"] = max(valid_days, key=lambda d: d["breach_pct"])["date"] if valid_days else None
        left, right = report["events"]["breach_left"], report["events"]["breach_right"]
        report["frequent_breach_direction"] = ("LEFT" if left > right else "RIGHT" if right > left else None)
        report["vehicle_profiles"] = [dict(items) for items in sorted({
            tuple(sorted(record["vehicle"].items())) for record in records
            if record.get("vehicle") and week_start <= datetime.fromisoformat(record["started_at"]).astimezone(tz).date() < week_start + timedelta(days=7)
        })]
        return report
