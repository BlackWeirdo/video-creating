"""Real SQLite + FastAPI TestClient tests for P1 trend scoring, compute lane, and watchlist validation (no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.channels import apply_bootstrap
from videocreator.db import query_all, query_one
from videocreator.jobs import COMPUTE_JOB_KINDS, classify_job_lane
from videocreator.trends.base import TrendItem
from videocreator.trends.rank import ADS_SCORE_FACTOR, recent_velocity, score_trend_item
from videocreator.trends.scan import upsert_trend_item_with_flag
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def test_recent_velocity_formula_window_and_negative_clamp() -> None:
    prev = {"likes": 100, "comments": 10, "shares": 5, "saves": 8, "views": 1000}
    cur = {"likes": 220, "comments": 22, "shares": 17, "saves": 20, "views": 3400}

    # (120 + 2*12 + 4*12 + 3*12 + 2400/100) / 24 = 252 / 24 = 10.5
    assert recent_velocity(prev, cur, 24.0) == 10.5
    assert recent_velocity(prev, cur, 0.5) is None

    # Metric decrease (e.g. hidden views) clamps deltas to 0
    dropped = {"likes": 90, "comments": 5, "shares": 2, "saves": 1, "views": 500}
    assert recent_velocity(prev, dropped, 24.0) == 0.0


def test_upsert_tracks_recent_velocity_drops_stagnant_and_copies_short_window(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_vel", start_worker=False)
    paths = app.state.paths

    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    pub = t0 - timedelta(hours=48)

    growing_m1 = {"likes": 100, "comments": 10, "shares": 5, "saves": 8, "views": 1000}
    growing_m2 = {"likes": 340, "comments": 34, "shares": 29, "saves": 32, "views": 5800}
    growing_m3 = {"likes": 345, "comments": 34, "shares": 29, "saves": 32, "views": 5900}

    row_id, is_new = upsert_trend_item_with_flag(
        paths.db_file,
        TrendItem(
            source="tiktok",
            external_id="grow_1",
            url="https://www.tiktok.com/@a/video/1",
            author="a",
            caption="growing",
            published_at=pub,
            metrics=growing_m1,
        ),
        now_dt=t0,
    )
    assert is_new is True

    t1 = t0 + timedelta(hours=24)
    growing_item_2 = TrendItem(
        source="tiktok",
        external_id="grow_1",
        url="https://www.tiktok.com/@a/video/1",
        author="a",
        caption="growing",
        published_at=pub,
        metrics=growing_m2,
    )
    row_id_2, is_new_2 = upsert_trend_item_with_flag(
        paths.db_file, growing_item_2, now_dt=t1
    )
    assert row_id_2 == row_id
    assert is_new_2 is False

    row2 = query_one(paths.db_file, "SELECT score, metrics_json FROM trend_items WHERE id = ?", (row_id,))
    assert row2 is not None
    m2 = json.loads(row2["metrics_json"])
    expected_rv = recent_velocity(growing_m1, growing_m2, 24.0)
    assert expected_rv is not None
    assert m2["recent_velocity"] == expected_rv
    assert m2["velocity_window_h"] == pytest.approx(24.0, abs=0.1)
    assert float(row2["score"]) == score_trend_item(
        growing_item_2, now_dt=t1, recent_velocity=expected_rv
    )

    # 3rd upsert 30 minutes later copies recent_velocity and velocity_window_h from 2nd upsert
    t2 = t1 + timedelta(minutes=30)
    upsert_trend_item_with_flag(
        paths.db_file,
        TrendItem(
            source="tiktok",
            external_id="grow_1",
            url="https://www.tiktok.com/@a/video/1",
            author="a",
            caption="growing",
            published_at=pub,
            metrics=growing_m3,
        ),
        now_dt=t2,
    )
    row3 = query_one(paths.db_file, "SELECT score, metrics_json FROM trend_items WHERE id = ?", (row_id,))
    assert row3 is not None
    m3 = json.loads(row3["metrics_json"])
    assert m3["recent_velocity"] == expected_rv
    assert m3["velocity_window_h"] == m2["velocity_window_h"]

    # Stagnant old video: high lifetime engagement, 0 delta in 24h -> score drops
    stagnant_metrics = {"likes": 5000, "comments": 300, "shares": 400, "saves": 500, "views": 200000}
    stag_item = TrendItem(
        source="tiktok",
        external_id="stag_1",
        url="https://www.tiktok.com/@b/video/2",
        author="b",
        caption="stagnant",
        published_at=pub,
        metrics=stagnant_metrics,
    )
    stag_id, _ = upsert_trend_item_with_flag(paths.db_file, stag_item, now_dt=t0)
    stag_before = query_one(paths.db_file, "SELECT score FROM trend_items WHERE id = ?", (stag_id,))
    assert stag_before is not None and float(stag_before["score"]) > 0.0

    upsert_trend_item_with_flag(paths.db_file, stag_item, now_dt=t1)
    stag_after = query_one(
        paths.db_file, "SELECT score, metrics_json FROM trend_items WHERE id = ?", (stag_id,)
    )
    assert stag_after is not None
    assert float(stag_after["score"]) < float(stag_before["score"])
    assert float(stag_after["score"]) == 0.0
    assert json.loads(stag_after["metrics_json"])["recent_velocity"] == 0.0


def test_paid_ad_skips_outlier_and_applies_ads_score_factor(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_ad", start_worker=False)
    paths = app.state.paths

    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    pub = t0 - timedelta(hours=24)
    # Small author_followers (500) + high views (100000) would trigger outlier_mult > 1 if organic
    ad_metrics = {
        "likes": 1200,
        "comments": 60,
        "shares": 30,
        "saves": 40,
        "views": 100000,
        "author_followers": 500,
        "is_ad": True,
    }
    ad_item = TrendItem(
        source="tiktok",
        external_id="ad_vid_1",
        url="https://www.tiktok.com/@shop/video/99",
        author="shop",
        caption="sponsored",
        published_at=pub,
        metrics=ad_metrics,
    )
    row_id, _ = upsert_trend_item_with_flag(paths.db_file, ad_item, now_dt=t0)
    row = query_one(paths.db_file, "SELECT score, metrics_json FROM trend_items WHERE id = ?", (row_id,))
    assert row is not None
    stored_metrics = json.loads(row["metrics_json"])
    assert "outlier_mult" not in stored_metrics

    expected_velocity = (1200 + 2 * 60 + 4 * 30 + 3 * 40 + 100000 / 100.0) / 24.0
    assert float(row["score"]) == round(expected_velocity * ADS_SCORE_FACTOR, 4)


def test_analyse_trend_runs_on_compute_lane() -> None:
    assert "analyse_trend" in COMPUTE_JOB_KINDS
    assert classify_job_lane("analyse_trend") == "compute"


def test_watchlist_rejects_commas_and_bootstrap_splits_them(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_watch", start_worker=False)
    paths = app.state.paths
    app.state.secrets.set("YOUTUBE_API_KEY", "AIzaSyA12345678901234567890123456789012")
    ws_id = create_workspace(paths.db_file, name="Kênh Test", niche="Gia dụng")

    with TestClient(app) as client:
        bad = client.post(
            "/api/v1/watchlist",
            json={"workspace_id": ws_id, "source": "youtube", "kind": "keyword", "value": "a, b"},
        )
        assert bad.status_code == 400
        assert "tách thành nhiều mục" in bad.json()["detail"]

        bad_tag = client.post(
            "/api/v1/watchlist",
            json={"workspace_id": ws_id, "source": "youtube", "kind": "hashtag", "value": "#a, #b"},
        )
        assert bad_tag.status_code == 400

        ok = client.post(
            "/api/v1/watchlist",
            json={"workspace_id": ws_id, "source": "youtube", "kind": "keyword", "value": "a"},
        )
        assert ok.status_code == 201
        assert ok.json()["item"]["value"] == "a"

    ws_boot = create_workspace(paths.db_file, name="Kênh Bootstrap", niche="general")
    res = apply_bootstrap(
        paths,
        ws_boot,
        {
            "niche": "Bếp thông minh",
            "hot_thresholds": {"min_views": 10000, "min_outlier_mult": 1.5},
            "persona": {"voice": "ngắn gọn", "audience": "nội trợ", "visual_style": "sáng", "do": [], "dont": []},
            "watch_items": [{"source": "youtube", "kind": "keyword", "value": "x, y, x"}],
        },
    )
    assert res["watch_items_applied"] == 2
    rows = query_all(
        paths.db_file,
        "SELECT value FROM watch_items WHERE workspace_id = ? ORDER BY id ASC",
        (ws_boot,),
    )
    assert [r["value"] for r in rows] == ["x", "y"]
