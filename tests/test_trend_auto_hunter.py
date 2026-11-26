"""Real SQLite + FastAPI end-to-end tests for per-workspace Auto Trend Hunter (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_all
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.auto_hunter import (
    run_auto_scan_trends_job,
    run_auto_trend_hunter_tick,
    update_auto_hunter_config,
)
from videocreator.trends.base import TrendItem, WatchItem
from videocreator.trends.readiness import clear_apify_usage_cache
from videocreator.trends.youtube import add_youtube_quota_used, youtube_quota_day
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

BASE_NOW = datetime(2026, 11, 26, 1, 30, tzinfo=timezone.utc)  # 08:30 ICT


class _RealAdapter:
    """Deterministic in-process TrendSource adapter (no mocks, real SQLite pipeline)."""

    name = "youtube"
    kinds = ("keyword", "account")

    def __init__(self, items: list[TrendItem], *, spend_yt_units: int = 0, db_file: Path | None = None) -> None:
        self._items = items
        self._spend_yt_units = spend_yt_units
        self._db_file = db_file
        self.calls: list[str] = []

    def status(self) -> tuple[bool, str | None]:
        return True, None

    def fetch(self, watch: WatchItem) -> list[TrendItem]:
        self.calls.append(watch.value)
        if self._spend_yt_units > 0 and self._db_file is not None:
            add_youtube_quota_used(
                self._db_file, self._spend_yt_units, youtube_quota_day(BASE_NOW)
            )
        return list(self._items)


def _configure_ready_youtube_and_ai(paths: AppPaths, *, watch_values: list[str] | None = None, ws_id: int = 1) -> None:
    sec = SecretsStore(paths.secrets_file)
    sec.set("YOUTUBE_API_KEY", "AIzaSyA12345678901234567890123456789012")
    sec.set("GEMINI_API_KEY", "test-gemini-key-for-readiness")
    for val in (watch_values or ["nhẫn bạc s925"]):
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO watch_items (source, kind, value, enabled, workspace_id)
                VALUES ('youtube', 'keyword', ?, 1, ?)
                ON CONFLICT(source, kind, value) DO UPDATE SET enabled = 1, workspace_id = excluded.workspace_id
                """,
                (val, ws_id),
            )


def test_auto_hunter_workspace_config_api_and_watchlist_toggle(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    _configure_ready_youtube_and_ai(paths, watch_values=["dây chuyền bạc", "lắc tay bạc"], ws_id=1)
    ws2 = int(create_workspace(paths.db_file, name="Kênh Thời Trang", niche="fashion"))

    with TestClient(app) as client:
        # Initial watchlist bundle includes auto_hunter status
        w1 = client.get("/api/v1/watchlist?workspace_id=1")
        assert w1.status_code == 200
        ah1 = w1.json()["auto_hunter"]
        assert ah1["config"]["enabled"] is True
        assert ah1["config"]["interval_hours"] == 12
        assert ah1["config"]["daily_auto_scan_cap"] == 2
        assert ah1["config"]["quota_reserve_pct"] == 20
        assert ah1["config"]["min_views"] == 10000
        assert ah1["config"]["min_outlier_mult"] == 1.5

        # Update Workspace 1 config; Workspace 2 must stay isolated
        put_res = client.put(
            "/api/v1/trends/auto-hunter",
            json={
                "workspace_id": 1,
                "enabled": True,
                "interval_hours": 6,
                "daily_auto_scan_cap": 3,
                "quota_reserve_pct": 25,
                "min_views": 25000,
                "min_outlier_mult": 1.8,
                "hot_filter_mode": "and",
                "notify_telegram": False,
            },
        )
        assert put_res.status_code == 200
        cfg1 = put_res.json()["auto_hunter"]["config"]
        assert cfg1["interval_hours"] == 6
        assert cfg1["daily_auto_scan_cap"] == 3
        assert cfg1["quota_reserve_pct"] == 25
        assert cfg1["min_views"] == 25000
        assert cfg1["min_outlier_mult"] == 1.8
        assert cfg1["hot_filter_mode"] == "and"
        assert cfg1["notify_telegram"] is False

        # Invalid interval rejected with HTTP 400
        bad = client.put(
            "/api/v1/trends/auto-hunter",
            json={"workspace_id": 1, "interval_hours": 5},
        )
        assert bad.status_code == 400

        # Workspace 2 still has untouched defaults
        w2 = client.get(f"/api/v1/trends/auto-hunter?workspace_id={ws2}")
        assert w2.status_code == 200
        assert w2.json()["auto_hunter"]["config"]["interval_hours"] == 12
        assert w2.json()["auto_hunter"]["config"]["min_views"] == 10000

        # Per-channel watchlist switch toggle
        items = w1.json()["watchlist"]
        assert len(items) == 2
        patch_off = client.patch(f"/api/v1/watchlist/{items[0]['id']}", json={"enabled": False})
        assert patch_off.status_code == 200
        assert patch_off.json()["item"]["enabled"] == 0
        after_patch = client.get("/api/v1/watchlist?workspace_id=1").json()
        assert after_patch["scan_readiness"]["runnable_count"] == 1


def test_startup_catchup_interval_cooldown_hot_filter_and_nav_badge(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    _configure_ready_youtube_and_ai(paths, watch_values=["nhẫn bạc"], ws_id=1)

    # 1. Opening app at 08:30 triggers immediate startup catch-up
    res_catchup = run_auto_trend_hunter_tick(paths, trigger_kind="startup_catchup", now_dt=BASE_NOW)
    assert len(res_catchup) == 1
    assert res_catchup[0]["status"] == "queued"
    assert res_catchup[0]["trigger_kind"] == "startup_catchup"
    run_id = int(res_catchup[0]["run_id"])

    # While queued, a second tick does not duplicate the job
    res_dup = run_auto_trend_hunter_tick(paths, trigger_kind="scheduled", now_dt=BASE_NOW + timedelta(minutes=10))
    assert res_dup[0]["status"] == "already_active"

    # Execute the catch-up scan with 3 videos:
    # - cold_1: 400 views, no outlier -> NOT hot (must NOT queue AI analysis)
    # - hot_views: 18,000 views -> HOT via views >= 10,000
    # - hot_outlier: 1,500 views on 300-follower account (5x follower breakout -> outlier_mult > 1.5x) -> HOT via outlier!
    pub_dt = BASE_NOW - timedelta(hours=12)
    adapter = _RealAdapter(
        [
            TrendItem(
                source="youtube",
                external_id="cold_1",
                url="https://youtube.com/shorts/cold_1",
                author="ChannelCold",
                caption="Video thường ngày vắng trend",
                published_at=pub_dt,
                metrics={"views": 400, "likes": 10},
            ),
            TrendItem(
                source="youtube",
                external_id="hot_views",
                url="https://youtube.com/shorts/hot_views",
                author="ChannelBig",
                caption="Video bùng nổ lượt xem",
                published_at=pub_dt,
                metrics={"views": 18000, "likes": 900},
            ),
            TrendItem(
                source="youtube",
                external_id="hot_outlier",
                url="https://youtube.com/shorts/hot_outlier",
                author="SmallMaker",
                caption="Kênh nhỏ bứt phá Outlier",
                published_at=pub_dt,
                metrics={"views": 2500, "likes": 180, "author_followers": 300},
            ),
        ]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = ?", (res_catchup[0]["job_id"],))

    out = run_auto_scan_trends_job(
        paths, run_id, source_overrides={"youtube": adapter}, now_dt=BASE_NOW
    )
    assert "3 mới" in out
    assert "2 Hot" in out

    # Only the 2 hot items were queued for AI analysis; cold_1 was NOT queued!
    analyse_jobs = query_all(paths.db_file, "SELECT ref_id FROM jobs WHERE kind = 'analyse_trend'")
    queued_tids = {int(j["ref_id"]) for j in analyse_jobs}
    trend_rows = {
        r["external_id"]: int(r["id"])
        for r in query_all(paths.db_file, "SELECT id, external_id FROM trend_items")
    }
    assert queued_tids == {trend_rows["hot_views"], trend_rows["hot_outlier"]}
    assert trend_rows["cold_1"] not in queued_tids

    # Check SSE nav_counts hot badge, TrendItemsGrid is_hot flag, and Ack button
    with TestClient(app) as client:
        sse_raw = client.get("/api/v1/events", params={"once": "true", "workspace_id": "1"}).text
        assert '"hot_trends_unseen": 2' in sse_raw

        trends_list = client.get("/api/v1/trends?workspace_id=1").json()["trends"]
        hot_by_ext = {t["external_id"]: t["is_hot"] for t in trends_list}
        assert hot_by_ext == {"cold_1": False, "hot_views": True, "hot_outlier": True}

        ack = client.post("/api/v1/trends/auto-hunter/ack-hot", json={"workspace_id": 1})
        assert ack.status_code == 200
        sse_after = client.get("/api/v1/events", params={"once": "true", "workspace_id": "1"}).text
        assert "hot_trends_unseen" not in sse_after

    # 2. Within 12h interval (e.g. +4h), tick stays in cooldown
    cooldown_tick = run_auto_trend_hunter_tick(
        paths, trigger_kind="scheduled", now_dt=BASE_NOW + timedelta(hours=4)
    )
    assert cooldown_tick[0]["status"] == "cooldown"


def test_quiet_day_skips_ai_and_quota_guard_plus_daily_cap_protect_budget(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    _configure_ready_youtube_and_ai(paths, watch_values=["k1", "k2", "k3"], ws_id=1)
    update_auto_hunter_config(
        paths.db_file,
        1,
        interval_hours=4,
        daily_auto_scan_cap=1,
        quota_reserve_pct=20,
        min_views=10000,
        min_outlier_mult=1.5,
    )

    # Quiet day: only low-view video -> 0 AI analysis jobs queued
    t1 = run_auto_trend_hunter_tick(paths, trigger_kind="scheduled", now_dt=BASE_NOW)
    assert t1[0]["status"] == "queued"
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = ?", (t1[0]["job_id"],))

    quiet_adapter = _RealAdapter(
        [
            TrendItem(
                source="youtube",
                external_id="quiet_v1",
                url="https://youtube.com/shorts/quiet_v1",
                author="NormalCh",
                caption="Bình thường",
                published_at=BASE_NOW - timedelta(hours=6),
                metrics={"views": 250},
            )
        ]
    )
    summary = run_auto_scan_trends_job(
        paths, int(t1[0]["run_id"]), source_overrides={"youtube": quiet_adapter}, now_dt=BASE_NOW
    )
    assert "0 Hot" in summary
    assert "tiết kiệm lượt AI" in summary
    assert query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'analyse_trend'") == []

    # Same day, 5 hours later: interval (4h) is due, but daily_auto_scan_cap=1 blocks 2nd auto scan!
    t2 = run_auto_trend_hunter_tick(
        paths, trigger_kind="scheduled", now_dt=BASE_NOW + timedelta(hours=5)
    )
    assert t2[0]["status"] == "daily_cap_reached"

    # Raise daily cap to 3, then simulate YouTube quota at 6,350 / 8,000 units:
    # With 20% reserve (auto ceiling = 6,400 units), 6350 + 101 > 6400 -> auto scan is quota_guarded!
    update_auto_hunter_config(paths.db_file, 1, daily_auto_scan_cap=3)
    later_dt = BASE_NOW + timedelta(hours=5)
    add_youtube_quota_used(paths.db_file, 6350, youtube_quota_day(later_dt))
    t3 = run_auto_trend_hunter_tick(
        paths, trigger_kind="scheduled", now_dt=later_dt
    )
    assert t3[0]["status"] == "quota_guarded"

    # Manual scan via /api/v1/trends/scan STILL works on the reserved 20% quota!
    with TestClient(app) as client:
        manual_res = client.post("/api/v1/trends/scan", json={"workspace_id": 1})
        assert manual_res.status_code == 200
        assert manual_res.json()["queued"] is True
