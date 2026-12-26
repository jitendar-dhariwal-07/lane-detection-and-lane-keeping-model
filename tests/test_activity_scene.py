import json
from datetime import date, datetime, timezone

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.activity import ActivityStore
from backend.app.main import create_app
from ml.datasets.idd_scene import IDDSceneDataset
from ml.lane_keeping.analytics import SessionAnalytics, DailyLiveAnalytics


def test_activity_persists_and_weekly_pdf(tmp_path):
    analytics = SessionAnalytics()
    analytics.observe({"status": "MAINTAINING", "analysis_available": True,
                       "normalized_offset": .1, "confidence": .8}, 65)
    store = ActivityStore(tmp_path)
    store.save("test_session", "2026-12-21T10:00:00+00:00", analytics.finish(),
               {"drive_side": "RHD"}, "video")
    store.save("test_session", "2026-12-21T10:00:00+00:00", analytics.finish(),
               {"drive_side": "RHD"}, "video")
    app = create_app(predictor=object(), settings={"storage_dir": tmp_path})
    with TestClient(app) as client:
        response = client.get("/api/analytics/weekly", params={"week_start": "2026-12-21", "timezone": "UTC"})
        assert response.status_code == 200
        report = response.json()
        assert report["sessions"] == 1 and report["active_days"] == 1
        assert report["lane_keeping_pct"] == 100
        pdf = client.get("/api/analytics/weekly.pdf", params={"week_start": "2026-12-21", "timezone": "UTC"})
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_idd_scene_preserves_semantic_labels(tmp_path):
    image = tmp_path / "images" / "train" / "city" / "one_leftImg8bit.png"
    mask = tmp_path / "masks" / "train" / "city" / "one_label.png"
    image.parent.mkdir(parents=True)
    mask.parent.mkdir(parents=True)
    cv2.imwrite(str(image), np.zeros((32, 48, 3), np.uint8))
    cv2.imwrite(str(mask), np.full((32, 48), 12, np.uint8))
    dataset = IDDSceneDataset(tmp_path/"images", tmp_path/"masks", "train", {12: 0}, mask_suffix="_label.png")
    image_tensor, labels = dataset[0]
    assert image_tensor.shape == (3, 270, 480)
    assert labels.unique().tolist() == [0]


def test_live_midnight_splits_and_persists_weekend(tmp_path):
    result = {"status": "MAINTAINING", "analysis_available": True,
              "normalized_offset": .1, "confidence": .8}
    daily = DailyLiveAnalytics("UTC")
    daily.observe(result, 120, datetime(2026, 12, 21, 0, 1, tzinfo=timezone.utc))
    parts = daily.snapshot()
    assert [p["date"] for p in parts] == ["2026-12-20", "2026-12-21"]
    session = SessionAnalytics()
    session.observe(result, 120)
    ActivityStore(tmp_path).save("live_test", "2026-12-20T23:59:00+00:00",
                                 session.finish(), {}, "live", parts, "UTC")
    store = ActivityStore(tmp_path)
    previous = store.weekly(date(2026, 12, 14), "UTC", 60)
    current = store.weekly(date(2026, 12, 21), "UTC", 60)
    assert previous["weekend"]["active_days"] == 1
    assert previous["daily"][6]["valid_seconds"] == 60
    assert current["daily"][0]["valid_seconds"] == 60
    assert current["sessions"] == previous["sessions"] == 1
    assert current["streak"]["consecutive_weeks"] == 2


def test_week_streak_and_weekend_video_history(tmp_path):
    session = SessionAnalytics()
    session.observe({"status": "MAINTAINING", "analysis_available": True,
                     "normalized_offset": .1, "confidence": .8}, 65)
    summary = session.finish()
    store = ActivityStore(tmp_path)
    for day in ["2026-12-12", "2026-12-19", "2026-12-25", "2026-12-26", "2026-12-27"]:
        store.save("video_" + day, day + "T10:00:00+00:00", summary, {}, "video")
    report = ActivityStore(tmp_path).weekly(date(2026, 12, 21), "UTC", 60)
    assert report["streak"]["consecutive_weeks"] == 3
    assert report["streak"]["longest"] == 3
    assert report["weekend"]["active_days"] == 2
    assert report["weekend"]["valid_seconds"] == 130
    assert len(store.records()) == 5
