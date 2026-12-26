from datetime import date
from io import BytesIO

import pytest

from ml.lane_keeping.analytics import SessionAnalytics, weekly_report
from ml.lane_keeping.geometry import estimate_lane
from ml.lane_keeping.vehicle import VehicleProfile
from ml.lane_keeping.weekly_pdf import write_weekly_pdf


def summary():
    a = SessionAnalytics(minimum_breach_sec=.3)
    for state, duration in [("MAINTAINING", 4), ("DRIFTING_LEFT", 1), ("BREACH_LEFT", .4),
                            ("BREACH_RIGHT", .1), ("UNAVAILABLE", 2)]:
        a.observe({"status": state, "analysis_available": state != "UNAVAILABLE",
                   "normalized_offset": .2, "confidence": .8}, duration)
    return a.finish()


def test_weekly_duration_timezone_dedup_and_uncertainty():
    record = {"session_id": "test", "started_at": "2026-12-20T20:00:00+00:00", "summary": summary()}
    report = weekly_report([record, record], date(2026, 12, 21), "Asia/Kolkata", minimum_valid_seconds=5)
    assert report["sessions"] == 1
    assert report["daily"][0]["completed"]
    assert report["valid_frames"] == 3
    assert report["valid_seconds"] == pytest.approx(5.4)
    assert report["seconds"]["uncertain"] == pytest.approx(2.1)
    assert report["events"]["breach_left"] == 1
    assert report["events"]["breach_right"] == 0
    assert report["lane_keeping_pct"] == pytest.approx(400 / 5.4)
    assert report["daily"][1]["lane_keeping_pct"] is None


def test_reference_changes_position_without_swapping_boundaries():
    lanes = [[[100, 100], [100, 350]], [[300, 100], [300, 350]]]
    assert VehicleProfile("RHD").reference_method == "approximate_image_reference"
    a = estimate_lane(lanes, [.9, .9], 400, 400, reference_x_ratio=.6)
    assert a["left_x"] == 100 and a["right_x"] == 300
    assert a["normalized_offset"] == pytest.approx(.4)
    with pytest.raises(ValueError):
        VehicleProfile("RHD", reference_x_ratio=1.5)


def test_pdf_uses_weekly_report():
    report = weekly_report([], date(2026, 12, 21), "UTC")
    output = BytesIO()
    identity = write_weekly_pdf(report, output)
    assert len(identity) == 16
    assert output.getvalue().startswith(b"%PDF-")


def test_future_days_are_pending():
    report = weekly_report([], date(2026, 12, 21), "UTC", as_of=date(2026, 12, 23))
    assert report["missed_days"] == 2
    assert report["daily"][2]["status"] == "pending"
