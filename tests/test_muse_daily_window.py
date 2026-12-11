"""Real SQLite tests for the Muse local-day window (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fakes.fake_muse_gateway import FakeMuseGatewayServer
from support.db import make_client, make_paths
from videocreator.config import Settings, load_settings, save_settings
from videocreator.config_ai import MuseGatewayConfig
from videocreator.localday import app_timezone, local_day_window_utc
from videocreator.muse_gateway.capacity import (
    is_daily_account_cap_reached,
)
from videocreator.muse_gateway.store import create_muse_task, update_muse_task
from videocreator.paths import AppPaths
from videocreator.timeutil import UTC_ISO_FORMAT, local_day_start_utc_iso, parse_iso_utc

pytestmark = pytest.mark.local


def test_daily_cap_counts_by_local_day_not_utc_date(tmp_path: Path) -> None:
    paths = make_paths(tmp_path / "app_data")
    settings = Settings()
    settings.schedule.timezone = "Asia/Ho_Chi_Minh"
    save_settings(paths.config_file, settings)

    night = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)  # 01:00 local on 2026-12-09
    day = datetime(2026, 12, 9, 3, 0, tzinfo=timezone.utc)  # 10:00 local on 2026-12-09
    next_day = datetime(2026, 12, 9, 17, 30, tzinfo=timezone.utc)  # 00:30 local on 2026-12-10

    assert local_day_window_utc(paths.db_file, night) == (
        "2026-12-08T17:00:00Z",
        "2026-12-09T17:00:00Z",
    )
    assert local_day_window_utc(paths.db_file, day) == (
        "2026-12-08T17:00:00Z",
        "2026-12-09T17:00:00Z",
    )
    assert local_day_window_utc(paths.db_file, next_day) == (
        "2026-12-09T17:00:00Z",
        "2026-12-10T17:00:00Z",
    )

    cfg = MuseGatewayConfig(daily_cap_video_per_account=2)

    prev = create_muse_task(
        paths.db_file, workspace_id=1, kind="video", prompt="23:59:59 local 08/12"
    )
    update_muse_task(
        paths.db_file,
        int(prev["id"]),
        status="succeeded",
        submitted_at="2026-12-08T16:59:59Z",
    )

    r1 = create_muse_task(
        paths.db_file, workspace_id=1, kind="video", prompt="00:10 local 09/12"
    )
    update_muse_task(
        paths.db_file,
        int(r1["id"]),
        status="submitted",
        submitted_at="2026-12-08T17:10:00Z",
    )

    bad = create_muse_task(
        paths.db_file, workspace_id=1, kind="video", prompt="00:20 local 09/12 failed"
    )
    update_muse_task(
        paths.db_file,
        int(bad["id"]),
        status="failed",
        submitted_at="2026-12-08T17:20:00Z",
    )

    nxt = create_muse_task(
        paths.db_file, workspace_id=1, kind="video", prompt="00:00 local 10/12 upper bound"
    )
    update_muse_task(
        paths.db_file,
        int(nxt["id"]),
        status="submitted",
        submitted_at="2026-12-09T17:00:00Z",
    )

    assert (
        is_daily_account_cap_reached(
            paths.db_file,
            cfg,
            kind="video",
            eligible_accounts=1,
            now_dt=night,
        )
        is False
    )

    fb = create_muse_task(
        paths.db_file,
        workspace_id=1,
        kind="video",
        prompt="00:40 local 09/12 importing fallback created_at",
    )
    update_muse_task(
        paths.db_file,
        int(fb["id"]),
        status="importing",
        submitted_at=None,
        created_at="2026-12-08T17:40:00Z",
    )

    assert (
        is_daily_account_cap_reached(
            paths.db_file,
            cfg,
            kind="video",
            eligible_accounts=1,
            now_dt=night,
        )
        is True
    )
    assert (
        is_daily_account_cap_reached(
            paths.db_file,
            cfg,
            kind="video",
            eligible_accounts=1,
            now_dt=day,
        )
        is True
    )
    assert (
        is_daily_account_cap_reached(
            paths.db_file,
            cfg,
            kind="video",
            eligible_accounts=1,
            now_dt=next_day,
        )
        is False
    )


def test_muse_status_today_counts_local_day(tmp_path: Path) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        app, tc = make_client(tmp_path / "status_app")
        paths: AppPaths = app.state.paths
        cfg = load_settings(paths.config_file)
        cfg.schedule.timezone = "Asia/Ho_Chi_Minh"
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.base_url = gw.base_url
        save_settings(paths.config_file, cfg)

        day_start = local_day_start_utc_iso(app_timezone(paths.db_file))
        day_start_dt = parse_iso_utc(day_start)
        assert day_start_dt is not None

        t_ok = create_muse_task(
            paths.db_file, workspace_id=1, kind="video", prompt="00:01 local today ok"
        )
        update_muse_task(
            paths.db_file,
            int(t_ok["id"]),
            status="succeeded",
            created_at=(day_start_dt + timedelta(minutes=1)).strftime(UTC_ISO_FORMAT),
        )

        t_fail = create_muse_task(
            paths.db_file, workspace_id=1, kind="video", prompt="00:02 local today fail"
        )
        update_muse_task(
            paths.db_file,
            int(t_fail["id"]),
            status="failed",
            created_at=(day_start_dt + timedelta(minutes=2)).strftime(UTC_ISO_FORMAT),
        )

        t_prev = create_muse_task(
            paths.db_file, workspace_id=1, kind="video", prompt="23:59 local yesterday ok"
        )
        update_muse_task(
            paths.db_file,
            int(t_prev["id"]),
            status="succeeded",
            created_at=(day_start_dt - timedelta(minutes=1)).strftime(UTC_ISO_FORMAT),
        )

        with tc as client:
            resp = client.get("/api/v1/muse/status")

        assert resp.status_code == 200
        assert resp.json()["today"] == {
            "videos_succeeded": 1,
            "videos_failed": 1,
            "success_rate": 50.0,
        }


def test_local_day_window_utc_spans_one_local_day_across_dst_changes(tmp_path: Path) -> None:
    paths = make_paths(tmp_path / "dst_data")
    cfg = load_settings(paths.config_file)
    cfg.schedule.timezone = "Europe/Berlin"
    save_settings(paths.config_file, cfg)

    assert local_day_window_utc(
        paths.db_file, datetime(2026, 10, 24, 22, 30, tzinfo=timezone.utc)
    ) == ("2026-10-24T22:00:00Z", "2026-10-25T23:00:00Z")
    assert local_day_window_utc(
        paths.db_file, datetime(2026, 3, 28, 22, 30, tzinfo=timezone.utc)
    ) == ("2026-03-27T23:00:00Z", "2026-03-28T23:00:00Z")
    assert local_day_window_utc(
        paths.db_file, datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    ) == ("2026-05-31T22:00:00Z", "2026-06-01T22:00:00Z")

