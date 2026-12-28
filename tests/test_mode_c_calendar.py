"""Calendar and PDF integration tests with isolated synthetic session fixtures."""
from datetime import date, datetime, timedelta, timezone
import re

import pytest
from fastapi.testclient import TestClient

from backend.app.activity import ActivityStore
from backend.app.main import create_app
from ml.lane_keeping.analytics import SessionAnalytics, DailyLiveAnalytics, weekly_report


def summary(safe=60, drift=20, breach=20, uncertain=0):
    a = SessionAnalytics()
    for state, seconds in [("MAINTAINING", safe), ("DRIFTING_LEFT", drift),
                           ("BREACH_RIGHT", breach), ("UNAVAILABLE", uncertain)]:
        if seconds:
            a.observe({"status": state, "analysis_available": state != "UNAVAILABLE",
                       "normalized_offset": .2, "confidence": .8}, seconds)
    return a.finish()


def record(day, name=None, **kwargs):
    return {"session_id": name or day, "started_at": day + "T12:00:00+00:00", "summary": summary(**kwargs)}


def test_calendar_states_quality_dedup_and_resume():
    records = [record("2025-12-29"), record("2025-12-30"), record("2026-01-01"),
               record("2026-01-02", safe=10, drift=0, breach=0, uncertain=90)]
    report = weekly_report(records + [records[0]], date(2025, 12, 29), "UTC",
                           as_of=date(2026, 1, 3))
    assert report["active_days"] == 3 and report["sessions"] == 4
    assert [d["calendar_state"] for d in report["daily"]] == [
        "completed", "completed", "missed", "completed", "insufficient_data", "today", "upcoming"]
    assert report["daily"][4]["lane_keeping_pct"] is None
    assert report["daily"][6]["completed"] is False


def test_seven_days_multiple_sessions_and_percentages():
    records = [record((date(2025, 12, 29)+timedelta(days=i)).isoformat()) for i in range(7)]
    records.append(record("2025-12-29", "second", safe=60, drift=0, breach=0, uncertain=60))
    r = weekly_report(records, date(2025, 12, 29), "UTC", as_of=date(2026, 1, 5))
    assert r["active_days"] == 7 and r["daily"][0]["sessions"] == 2
    assert r["completion_pct"] == 100
    assert r["lane_keeping_pct"] == pytest.approx(480/760*100)
    assert r["breach_pct"] == pytest.approx(140/760*100)
    assert r["drift_pct"] == pytest.approx(140/760*100)


def test_future_records_never_complete():
    r = weekly_report([record("2026-01-02")], date(2025, 12, 29), "UTC", as_of=date(2025, 12, 30))
    assert r["active_days"] == 0 and r["sessions"] == 0
    assert r["daily"][4]["calendar_state"] == "upcoming"


def test_local_year_boundary_and_dst():
    r = weekly_report([{"session_id":"a", "started_at":"2025-12-28T23:30:00+00:00",
                         "summary":summary()}], date(2025, 12, 29), "Asia/Kolkata", as_of=date(2026, 1, 1))
    assert r["daily"][0]["completed"]
    daily = DailyLiveAnalytics("America/New_York")
    daily.observe({"status":"MAINTAINING", "analysis_available":True,
                   "normalized_offset":.1, "confidence":.8}, 120,
                  datetime(2026, 3, 9, 4, 1, tzinfo=timezone.utc))
    assert [p["date"] for p in daily.snapshot()] == ["2026-03-08", "2026-03-09"]


def test_api_archive_regeneration_and_real_pdf(tmp_path):
    today = datetime.now(timezone.utc).date()
    monday = today - timedelta(days=today.weekday())
    store = ActivityStore(tmp_path)
    stamp = today.isoformat() + "T10:00:00+00:00"
    store.save("one", stamp, summary(uncertain=100), {"drive_side":"RHD"}, "video",
               events=[{"start_sec":2, "duration_sec":1, "direction":"RIGHT", "peak_offset":.8}],
               model_context={"model":"test fixture"})
    app = create_app(predictor=object(), settings={"storage_dir":tmp_path})
    params = {"week_start":monday.isoformat(), "timezone":"UTC"}
    with TestClient(app) as client:
        report = client.get("/api/analytics/weekly", params=params).json()
        assert report["lane_keeping_pct"] == pytest.approx(60)
        assert report["valid_seconds"] == 100 and report["seconds"]["uncertain"] == 100
        assert report["valid_sessions"] == 1 and len(report["event_details"]) == 1
        pdf = client.get("/api/analytics/weekly.pdf", params=params)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
        assert len(re.findall(b"/Type[ ]*/Page(?!s)", pdf.content)) == 5
        again = client.get("/api/analytics/weekly.pdf", params=params)
        assert again.content == pdf.content
        identity = report["report_id"]
        store.save("two", stamp, summary(), {"drive_side":"LHD"}, "video")
        updated = client.get("/api/analytics/weekly", params=params).json()
        assert updated["report_id"] != identity
        assert client.get("/api/analytics/weekly.pdf", params=params | {"report_id":identity}).content == pdf.content
        new_pdf = client.get("/api/analytics/weekly.pdf", params=params)
        assert new_pdf.status_code == 200
        assert len(client.get("/api/analytics/weekly", params=params).json()["report_archive"]) == 2
        prior = params | {"week_start":(monday-timedelta(days=7)).isoformat()}
        assert client.get("/api/analytics/weekly", params=prior).json()["active_days"] == 0
        assert client.get("/api/analytics/weekly.pdf", params=prior).status_code == 409


def test_streaks_cross_weeks_and_break_on_missed_day(tmp_path):
    store = ActivityStore(tmp_path)
    for day in ["2025-12-28", "2025-12-29", "2025-12-30",
                "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]:
        store.save(day, day + "T12:00:00+00:00", summary(), {}, "video")
    r = store.weekly(date(2025, 12, 29), "UTC", 60)
    assert r["streak"]["current"] == 4
    assert r["streak"]["longest"] == 4
    assert r["total_qualifying_days"] == 7
    assert r["daily"][2]["calendar_state"] == "missed"


def test_incomplete_and_low_quality_days_do_not_qualify():
    records = [record("2025-12-29", safe=20, drift=0, breach=0),
               record("2025-12-30", safe=60, drift=0, breach=0, uncertain=140)]
    r = weekly_report(records, date(2025, 12, 29), "UTC", as_of=date(2026, 1, 2))
    assert r["daily"][0]["calendar_state"] == "incomplete"
    assert r["daily"][1]["calendar_state"] == "insufficient_data"
    assert r["active_days"] == 0 and r["lane_keeping_pct"] is None
