"""Local, single-user activity summaries for weekly reporting."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from ml.lane_keeping.analytics import weekly_report


class ActivityStore:
    def __init__(self, root):
        self.root = Path(root) / "_activity"

    def save(self, session_id, started_at, summary, vehicle, source, daily_parts=None, daily_timezone=None):
        if not summary or not summary.get("frames"):
            return
        self.root.mkdir(parents=True, exist_ok=True)
        record = {"session_id": session_id, "started_at": started_at, "summary": summary,
                  "vehicle": vehicle, "source": source}
        if daily_parts is None and source == "video":
            day = datetime.fromisoformat(started_at).astimezone(timezone.utc).date().isoformat()
            daily_parts = [{"date": day, "summary": summary}]
            daily_timezone = "UTC"
        if daily_parts is not None:
            record.update(daily_parts=daily_parts, daily_timezone=daily_timezone)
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
        # Live sessions are split at midnight in their recording timezone.
        # Uploaded videos belong to their upload date.
        expanded = []
        for record in records:
            if record.get("daily_parts") and record.get("daily_timezone") == zone:
                for part in record["daily_parts"]:
                    expanded.append({"session_id": record["session_id"] + ":" + part["date"],
                                     "started_at": datetime.fromisoformat(part["date"] + "T12:00:00").replace(tzinfo=ZoneInfo(zone)).isoformat(),
                                     "summary": part["summary"]})
            else:
                expanded.append(record)
        report = weekly_report(expanded, week_start, zone, minimum_valid_seconds=minimum_seconds)
        previous = weekly_report(expanded, week_start - timedelta(days=7), zone,
                                 minimum_valid_seconds=minimum_seconds)
        tz = ZoneInfo(zone)
        starts = []
        for record in expanded:
            started = datetime.fromisoformat(record["started_at"]).astimezone(tz).date()
            starts.append(started - timedelta(days=started.weekday()))
        first = min(starts, default=week_start)
        report["week_number"] = max(1, (week_start - first).days // 7 + 1)
        report["available_weeks"] = sorted({d.isoformat() for d in starts} | {week_start.isoformat()}, reverse=True)
        # Count each original session once per week, even across midnight.
        session_ids = set()
        for record in records:
            if record.get("daily_parts") and record.get("daily_timezone") == zone:
                dates = [date.fromisoformat(part["date"]) for part in record["daily_parts"]]
            else:
                dates = [datetime.fromisoformat(record["started_at"]).astimezone(tz).date()]
            if any(week_start <= d < week_start + timedelta(days=7) for d in dates):
                session_ids.add(record["session_id"])
        report["sessions"] = len(session_ids)
        streak = longest = 0
        for day in report["daily"]:
            streak = streak + 1 if day["completed"] else 0
            longest = max(longest, streak)
        # An unfinished current day does not break the streak until it ends.
        today = datetime.now(tz).date()
        eligible = [d for d in report["daily"] if date.fromisoformat(d["date"]) < today
                    or (date.fromisoformat(d["date"]) == today and d["completed"])]
        current_streak = 0
        for day in reversed(eligible):
            if not day["completed"]:
                break
            current_streak += 1
        # A week qualifies when at least one local day meets the daily goal.
        day_seconds = {}
        for record in expanded:
            day = datetime.fromisoformat(record["started_at"]).astimezone(tz).date()
            seconds = record["summary"]["seconds"]
            valid = sum(value for key, value in seconds.items() if key != "uncertain")
            day_seconds[day] = day_seconds.get(day, 0) + valid
        qualifying_weeks = {d - timedelta(days=d.weekday()) for d, seconds in day_seconds.items()
                            if seconds >= minimum_seconds and d - timedelta(days=d.weekday()) <= week_start}
        cursor = week_start
        if cursor == today - timedelta(days=today.weekday()) and cursor not in qualifying_weeks:
            cursor -= timedelta(days=7)
        week_streak = 0
        while cursor in qualifying_weeks:
            week_streak += 1
            cursor -= timedelta(days=7)
        report["streak"] = {"current": current_streak, "longest": longest,
                            "consecutive_weeks": week_streak}
        weekend = report["daily"][5:]
        report["weekend"] = {"active_days": sum(d["completed"] for d in weekend),
                             "sessions": sum(d["sessions"] for d in weekend),
                             "valid_seconds": sum(d["valid_seconds"] for d in weekend)}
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
