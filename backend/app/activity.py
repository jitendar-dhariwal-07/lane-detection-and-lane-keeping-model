"""Local, single-user activity summaries for weekly reporting."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from ml.lane_keeping.analytics import weekly_report, aggregate_sessions, quality_status, hide_unreliable_percentages


class ActivityStore:
    def __init__(self, root):
        self.root = Path(root) / "_activity"

    def save(self, session_id, started_at, summary, vehicle, source, daily_parts=None, daily_timezone=None, events=None, model_context=None):
        if not summary or not summary.get("frames"):
            return
        self.root.mkdir(parents=True, exist_ok=True)
        record = {"session_id": session_id, "started_at": started_at, "summary": summary,
                  "vehicle": vehicle, "source": source}
        if daily_parts is None and source == "video":
            day = datetime.fromisoformat(started_at).astimezone(timezone.utc).date().isoformat()
            daily_parts = [{"date": day, "summary": summary}]
            daily_timezone = "UTC"
        if events is not None:
            record["events"] = events
        if model_context:
            record["model_context"] = model_context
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
                              report.get("vehicle_profile"), "video", events=report.get("breach_events"),
                              model_context=report.get("model_context"))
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

    def weekly(self, week_start, zone, minimum_seconds, minimum_fraction=.5):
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
        report = weekly_report(expanded, week_start, zone, minimum_valid_seconds=minimum_seconds, minimum_valid_fraction=minimum_fraction)
        previous = weekly_report(expanded, week_start - timedelta(days=7), zone,
                                 minimum_valid_seconds=minimum_seconds, minimum_valid_fraction=minimum_fraction)
        tz = ZoneInfo(zone)
        starts = []
        for record in expanded:
            started = datetime.fromisoformat(record["started_at"]).astimezone(tz).date()
            starts.append(started - timedelta(days=started.weekday()))
        first = min(starts, default=week_start)
        report["week_number"] = max(1, (week_start - first).days // 7 + 1)
        report["available_weeks"] = sorted({d.isoformat() for d in starts} | {week_start.isoformat()}, reverse=True)
        # Count each original session once per week, even across midnight.
        today = datetime.now(tz).date()
        session_ids = set()
        for record in records:
            if record.get("daily_parts") and record.get("daily_timezone") == zone:
                dates = [date.fromisoformat(part["date"]) for part in record["daily_parts"]]
            else:
                dates = [datetime.fromisoformat(record["started_at"]).astimezone(tz).date()]
            if any(week_start <= d <= min(today, week_start + timedelta(days=6)) for d in dates):
                session_ids.add(record["session_id"])
        report["sessions"] = len(session_ids)
        today = datetime.now(tz).date()
        end = min(today, week_start + timedelta(days=6))
        by_day = {}
        for item in expanded:
            day = datetime.fromisoformat(item["started_at"]).astimezone(tz).date()
            if day <= end:
                by_day.setdefault(day, []).append(item["summary"])
        qualifying = {day for day, summaries in by_day.items()
                      if quality_status(aggregate_sessions(summaries), minimum_seconds, minimum_fraction) == "qualifying"}
        longest = run = 0
        previous_day = None
        for day in sorted(qualifying):
            run = run + 1 if previous_day and day == previous_day + timedelta(days=1) else 1
            longest = max(longest, run)
            previous_day = day
        cursor = end
        if cursor == today and cursor not in qualifying:
            cursor -= timedelta(days=1)
        current_streak = 0
        while cursor in qualifying:
            current_streak += 1
            cursor -= timedelta(days=1)
        qualifying_weeks = {d - timedelta(days=d.weekday()) for d in qualifying}
        cursor = week_start
        if cursor == today - timedelta(days=today.weekday()) and cursor not in qualifying_weeks:
            cursor -= timedelta(days=7)
        week_streak = 0
        while cursor in qualifying_weeks:
            week_streak += 1
            cursor -= timedelta(days=7)
        report["streak"] = {"current": current_streak, "longest": longest,
                            "consecutive_weeks": week_streak}
        report["total_qualifying_days"] = len(qualifying)
        report["display_name"] = "Local driver"
        report["session_history"] = []
        report["event_details"] = []
        report["model_contexts"] = []
        for record in records:
            started = datetime.fromisoformat(record["started_at"]).astimezone(tz)
            if record.get("daily_parts") and record.get("daily_timezone") == zone:
                parts = [(date.fromisoformat(p["date"]), p["summary"]) for p in record["daily_parts"]]
            else:
                parts = [(started.date(), record["summary"])]
            for day, summary in parts:
                if week_start <= day <= end:
                    totals = aggregate_sessions([summary])
                    quality = quality_status(totals, minimum_seconds, minimum_fraction)
                    hide_unreliable_percentages(totals, quality)
                    report["session_history"].append({"session_id": record["session_id"], "date": day.isoformat(),
                        "started_at": record["started_at"], "source": record.get("source", "unknown"),
                        "quality_status": quality, "vehicle": record.get("vehicle"), **totals})
            if not any(week_start <= day <= end for day, _ in parts):
                continue
            context = record.get("model_context")
            if context and context not in report["model_contexts"]:
                report["model_contexts"].append(context)
            for event in record.get("events", []):
                stamp = event.get("start_sec")
                if not isinstance(stamp, (int, float)):
                    continue
                if record.get("source") == "live" and stamp > 1000000000:
                    event_day = datetime.fromtimestamp(stamp, tz).date()
                    label = datetime.fromtimestamp(stamp, tz).strftime("%Y-%m-%d %H:%M:%S")
                else:
                    event_day = started.date()
                    label = f"Source +{stamp:.1f}s" if record.get("source") == "video" else "Timestamp unavailable"
                if week_start <= event_day <= end:
                    report["event_details"].append({"session_id": record["session_id"], "time": label,
                        "direction": event.get("direction"), "duration_sec": event.get("duration_sec"),
                        "peak_offset": event.get("peak_offset")})
        report["valid_sessions"] = len({s["session_id"] for s in report["session_history"] if s["valid_seconds"] > 0})
        report["session_history"].sort(key=lambda x: (x["date"], x["started_at"]), reverse=True)
        report["event_details"].sort(key=lambda x: x["duration_sec"] or 0, reverse=True)
        report["event_details"] = report["event_details"][:100]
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
        report["highest_breach_day"] = max(valid_days, key=lambda d: d["breach_pct"])["date"] if any(d["breach_pct"] > 0 for d in valid_days) else None
        left, right = report["events"]["breach_left"], report["events"]["breach_right"]
        report["frequent_breach_direction"] = ("LEFT" if left > right else "RIGHT" if right > left else None)
        report["vehicle_profiles"] = [dict(items) for items in sorted({
            tuple(sorted(s["vehicle"].items())) for s in report["session_history"] if s.get("vehicle")
        })]
        return report
