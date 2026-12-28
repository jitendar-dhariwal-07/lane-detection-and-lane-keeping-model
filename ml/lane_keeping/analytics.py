"""Duration-weighted summaries of actual lane pipeline results.

Each observation covers the supplied source-video interval. Short breach runs
remain unconfirmed and are excluded from evaluable time.
"""
import math
from datetime import date, datetime, time, timedelta, timezone as datetime_timezone
from zoneinfo import ZoneInfo


class SessionAnalytics:
    def __init__(self, minimum_breach_sec=.3):
        if minimum_breach_sec <= 0:
            raise ValueError("minimum_breach_sec must be positive")
        self.minimum_breach_sec = minimum_breach_sec
        self.frames = 0
        self.valid_frames = 0
        self._segment_frames = 0
        self.seconds = {key: 0.0 for key in ("safe", "drift_left", "drift_right",
                                             "breach_left", "breach_right", "uncertain")}
        self.events = {key: 0 for key in ("drift_left", "drift_right", "breach_left", "breach_right")}
        self.offset_sum = self.confidence_sum = self.max_abs_offset = 0.0
        self._segment = None
        self._segment_seconds = self._offset_sum = self._confidence_sum = self._max_abs = 0.0

    def observe(self, result, duration_sec):
        if not math.isfinite(duration_sec) or duration_sec <= 0:
            raise ValueError("duration must be finite and positive")
        state = result.get("status", "UNAVAILABLE")
        offset, confidence = result.get("normalized_offset"), result.get("confidence")
        valid = (result.get("analysis_available", False) and offset is not None
                 and confidence is not None and math.isfinite(offset) and math.isfinite(confidence)
                 and 0 <= confidence <= 1)
        category = {"MAINTAINING": "safe", "DRIFTING_LEFT": "drift_left",
                    "DRIFTING_RIGHT": "drift_right", "BREACH_LEFT": "breach_left",
                    "BREACH_RIGHT": "breach_right"}.get(state, "uncertain") if valid else "uncertain"
        if category != self._segment:
            self._close_segment()
            self._segment = category
        self.frames += 1
        self._segment_frames += 1
        self._segment_seconds += duration_sec
        if category != "uncertain":
            self._offset_sum += offset * duration_sec
            self._confidence_sum += confidence * duration_sec
            self._max_abs = max(self._max_abs, abs(offset))

    def _close_segment(self):
        if self._segment is None:
            return
        category = self._segment
        if category.startswith("breach_") and self._segment_seconds < self.minimum_breach_sec:
            category = "uncertain"
        self.seconds[category] += self._segment_seconds
        if category != "uncertain":
            self.valid_frames += self._segment_frames
            self.offset_sum += self._offset_sum
            self.confidence_sum += self._confidence_sum
            self.max_abs_offset = max(self.max_abs_offset, self._max_abs)
            if category in self.events:
                self.events[category] += 1
        self._segment = None
        self._segment_frames = 0
        self._segment_seconds = self._offset_sum = self._confidence_sum = self._max_abs = 0.0

    def finish(self):
        self._close_segment()
        return {"frames": self.frames, "valid_frames": self.valid_frames, "seconds": dict(self.seconds), "events": dict(self.events),
                "offset_sum": self.offset_sum, "confidence_sum": self.confidence_sum,
                "max_abs_offset": self.max_abs_offset if self.seconds["uncertain"] < sum(self.seconds.values()) else None}


class DailyLiveAnalytics:
    """Keep live observations in local-day buckets, including midnight crossings."""

    def __init__(self, zone):
        self.zone = ZoneInfo(zone)
        self.days = {}

    def observe(self, result, duration_sec, ended_at):
        start = ended_at.astimezone(datetime_timezone.utc) - timedelta(seconds=duration_sec)
        end = ended_at.astimezone(datetime_timezone.utc)
        while start < end:
            day = start.astimezone(self.zone).date()
            midnight = datetime.combine(day + timedelta(days=1), time.min, self.zone).astimezone(datetime_timezone.utc)
            stop = min(end, midnight)
            bucket = self.days.setdefault(day, SessionAnalytics())
            bucket.observe(result, (stop - start).total_seconds())
            start = stop

    def snapshot(self):
        import copy
        return [{"date": day.isoformat(), "summary": copy.deepcopy(bucket).finish()}
                for day, bucket in sorted(self.days.items())]


def aggregate_sessions(summaries):
    """Combine finished summaries. Percentages exclude uncertain time."""
    seconds = {key: 0.0 for key in ("safe", "drift_left", "drift_right", "breach_left", "breach_right", "uncertain")}
    events = {key: 0 for key in ("drift_left", "drift_right", "breach_left", "breach_right")}
    frames = valid_frames = 0
    offset_sum = confidence_sum = 0.0
    maximum = None
    for summary in summaries:
        frames += summary["frames"]
        valid_frames += summary.get("valid_frames", 0)
        for key in seconds:
            seconds[key] += summary["seconds"][key]
        for key in events:
            events[key] += summary["events"][key]
        offset_sum += summary["offset_sum"]
        confidence_sum += summary["confidence_sum"]
        if summary["max_abs_offset"] is not None:
            maximum = max(maximum or 0.0, summary["max_abs_offset"])
    valid = sum(value for key, value in seconds.items() if key != "uncertain")
    pct = lambda value: 100 * value / valid if valid else None
    return {"frames": frames, "valid_frames": valid_frames, "seconds": seconds, "events": events, "valid_seconds": valid,
            "lane_keeping_pct": pct(seconds["safe"]),
            "breach_pct": pct(seconds["breach_left"] + seconds["breach_right"]),
            "drift_pct": pct(seconds["drift_left"] + seconds["drift_right"]),
            "breach_left_pct": pct(seconds["breach_left"]),
            "breach_right_pct": pct(seconds["breach_right"]),
            "average_offset": offset_sum / valid if valid else None,
            "average_confidence": confidence_sum / valid if valid else None,
            "max_abs_offset": maximum}


def weekly_report(records, week_start: date, timezone: str, *, minimum_valid_seconds=60, as_of=None):
    """Aggregate completed session summaries by local start date, once per ID.

    Records must contain session_id, started_at (an aware ISO timestamp), and
    summary (the output of SessionAnalytics.finish). Sessions belong to their
    local start date, including sessions crossing midnight.
    """
    if week_start.weekday() != 0 or minimum_valid_seconds <= 0:
        raise ValueError("week_start must be Monday and minimum duration must be positive")
    zone = ZoneInfo(timezone)
    today = as_of or datetime.now(zone).date()
    days = {week_start + timedelta(days=i): [] for i in range(7)}
    seen = set()
    for record in records:
        session_id = record["session_id"]
        if session_id in seen:
            continue
        seen.add(session_id)
        started = datetime.fromisoformat(record["started_at"].replace("Z", "+00:00"))
        if started.tzinfo is None:
            raise ValueError("started_at must include a timezone")
        local_day = started.astimezone(zone).date()
        if local_day in days:
            days[local_day].append(record["summary"])
    daily = []
    all_summaries = []
    for day, summaries in days.items():
        totals = aggregate_sessions(summaries)
        daily.append({"date": day.isoformat(), "sessions": len(summaries),
                      "completed": totals["valid_seconds"] >= minimum_valid_seconds,
                      "status": "completed" if totals["valid_seconds"] >= minimum_valid_seconds else
                                ("missed" if day < today else "pending"), **totals})
        all_summaries.extend(summaries)
    return {"start_date": week_start.isoformat(), "end_date": (week_start + timedelta(days=6)).isoformat(),
            "timezone": timezone, "minimum_valid_seconds": minimum_valid_seconds,
            "active_days": sum(day["completed"] for day in daily),
            "missed_days": sum(day["status"] == "missed" for day in daily),
            "sessions": len(all_summaries), "daily": daily, **aggregate_sessions(all_summaries)}
