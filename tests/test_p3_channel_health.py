"""Real SQLite + FastAPI TestClient tests for WP-3.1 channel health stats, alerts & `min_followers` (no mocks)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.ai.budget import app_timezone
from videocreator.app import create_app
from videocreator.channels import (
    count_workspace_followers,
    evaluate_stage_transition,
    get_channel_profile,
    update_channel_profile,
)
from videocreator.db import get_conn, query_all, query_one
from videocreator.network import (
    collect_channel_stats,
    detect_follower_drop,
    detect_reach_drop,
    fetch_follower_count,
    network_overview,
    send_network_alerts,
)
from videocreator.posting.accounts import upsert_account
from videocreator.posting.metrics import record_post_metric
from videocreator.scheduler import AppScheduler
from videocreator.timeutil import local_day
from videocreator.workspaces import archive_workspace, create_workspace

pytestmark = pytest.mark.local


def _seed_posted_video_with_72h(
    db_file: Path,
    ws_id: int,
    acc_id: int,
    *,
    posted_at_dt: datetime,
    views: int | None,
) -> int:
    posted_iso = posted_at_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with get_conn(db_file) as conn:
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, plan_json, captions_json, status) VALUES (?, '{}', '{}', 'posted')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        pid = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)",
                (vid, acc_id, posted_iso, posted_iso),
            ).lastrowid
            or 0
        )
    if views is not None:
        record_post_metric(
            db_file,
            post_id=pid,
            checkpoint="72h",
            metrics={"views": views, "likes": 10, "comments": 1, "shares": 2},
            fetched_at_iso=(posted_at_dt + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
    return pid


def test_collect_channel_stats_idempotent_and_isolates_follower_reader_errors(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_collect", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Sức Khỏe", niche="Sức khỏe")

    acc_yt = upsert_account(
        paths,
        platform="youtube",
        external_id="yt_ch_1",
        name="YT Health",
        access_token="tok_yt",
        workspace_id=ws_id,
    )
    acc_tt = upsert_account(
        paths,
        platform="tiktok",
        external_id="tt_ch_1",
        name="TT Health",
        access_token="tok_tt",
        workspace_id=ws_id,
    )

    # Without network / unsupported platform -> `fetch_follower_count` safely returns `None`
    assert (
        fetch_follower_count(
            paths, {"id": acc_tt, "platform": "tiktok", "secret_key": "sec"}
        )
        is None
    )
    assert (
        fetch_follower_count(
            paths, {"id": acc_yt, "platform": "youtube", "secret_key": "missing_key"}
        )
        is None
    )

    # Seed 2 posts on local day `2026-11-27` (`+07:00`) + 3 recent posts in `[day_end - 10d, day_end - 3d)`
    ref_day = "2026-11-27"
    day_utc = datetime(2026, 11, 27, 4, 0, tzinfo=timezone.utc)  # 11:00 ICT
    _seed_posted_video_with_72h(
        paths.db_file, ws_id, acc_yt, posted_at_dt=day_utc, views=None
    )
    _seed_posted_video_with_72h(
        paths.db_file,
        ws_id,
        acc_yt,
        posted_at_dt=day_utc + timedelta(hours=2),
        views=None,
    )
    for d_ago, v in ((4, 400), (6, 800), (8, 1200)):
        _seed_posted_video_with_72h(
            paths.db_file,
            ws_id,
            acc_yt,
            posted_at_dt=day_utc - timedelta(days=d_ago),
            views=v,
        )

    def _flaky_reader(acc: dict) -> int | None:
        if int(acc["id"]) == acc_tt:
            raise RuntimeError("Simulated API outage for TikTok follower endpoint")
        return 12500

    n1 = collect_channel_stats(
        paths, day=ref_day, now_dt=day_utc, follower_reader=_flaky_reader
    )
    assert n1 == 2

    # Second run on same day updates row cleanly without duplicate
    n2 = collect_channel_stats(
        paths,
        day=ref_day,
        now_dt=day_utc + timedelta(hours=1),
        follower_reader=lambda acc: 12550 if int(acc["id"]) == acc_yt else None,
    )
    assert n2 == 2

    yt_rows = query_all(
        paths.db_file,
        "SELECT * FROM channel_stats WHERE account_id = ? AND day = ?",
        (acc_yt, ref_day),
    )
    assert len(yt_rows) == 1
    assert int(yt_rows[0]["posts"]) == 2
    assert float(yt_rows[0]["median_views_72h"]) == pytest.approx(800.0)
    assert int(yt_rows[0]["followers"]) == 12550

    tt_row = query_one(
        paths.db_file,
        "SELECT * FROM channel_stats WHERE account_id = ? AND day = ?",
        (acc_tt, ref_day),
    )
    assert tt_row is not None
    assert tt_row["followers"] is None
    assert int(tt_row["posts"]) == 0


def test_reach_and_follower_drop_alerts_thresholds_and_7d_cooldown(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_alerts", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Cảnh Báo", niche="Ẩm thực")
    acc_id = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_alert_1",
        name="Page Bếp Ngon",
        access_token="tok_fb",
        workspace_id=ws_id,
    )

    now_utc = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)  # 10:00 ICT on 2026-11-28

    # 10 baseline posts in [-30d .. -11d] with views=1000
    for idx in range(10):
        _seed_posted_video_with_72h(
            paths.db_file,
            ws_id,
            acc_id,
            posted_at_dt=now_utc - timedelta(days=12 + idx),
            views=1000,
        )

    # Only 2 recent posts in [-10d .. -3d) -> MUST NOT alert yet (< 3 recent posts per D5)
    _seed_posted_video_with_72h(
        paths.db_file, ws_id, acc_id, posted_at_dt=now_utc - timedelta(days=5), views=250
    )
    _seed_posted_video_with_72h(
        paths.db_file, ws_id, acc_id, posted_at_dt=now_utc - timedelta(days=6), views=350
    )
    assert detect_reach_drop(paths.db_file, acc_id, now_dt=now_utc) is None

    # 3rd recent post with views=300 -> triggers reach drop (`median=300` < 50% of `1000`)!
    _seed_posted_video_with_72h(
        paths.db_file, ws_id, acc_id, posted_at_dt=now_utc - timedelta(days=7), views=300
    )
    reach = detect_reach_drop(paths.db_file, acc_id, now_dt=now_utc)
    assert reach is not None
    assert reach["median_recent"] == pytest.approx(300.0)
    assert reach["median_baseline"] == pytest.approx(1000.0)
    assert reach["pct"] == 30

    # Follower series: first equal consecutive day (`100 -> 99 -> 99 -> 98`) -> NO alert
    with get_conn(paths.db_file) as conn:
        for d_str, fol in (
            ("2026-11-24", 100),
            ("2026-11-25", 99),
            ("2026-11-26", 99),
            ("2026-11-27", 98),
        ):
            conn.execute(
                "INSERT INTO channel_stats (account_id, day, followers, posts) VALUES (?, ?, ?, 0)",
                (acc_id, d_str, fol),
            )
    assert detect_follower_drop(paths.db_file, acc_id, day="2026-11-27") is None

    # Strictly decreasing 4 days (`100 -> 99 -> 98 -> 97`) -> triggers follower alert!
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE channel_stats SET followers = 98 WHERE account_id = ? AND day = '2026-11-26'",
            (acc_id,),
        )
        conn.execute(
            "UPDATE channel_stats SET followers = 97 WHERE account_id = ? AND day = '2026-11-27'",
            (acc_id,),
        )
    assert detect_follower_drop(paths.db_file, acc_id, day="2026-11-27") is not None

    sent_msgs: list[str] = []
    sent_1 = send_network_alerts(
        paths, now_dt=now_utc, sender=lambda m: sent_msgs.append(m) or True
    )
    assert sent_1 == 2
    assert len(sent_msgs) == 2
    assert any("giảm tiếp cận" in m and "30%" in m for m in sent_msgs)
    assert any("follower giảm 3 ngày liền" in m and "100 → 99 → 98 → 97" in m for m in sent_msgs)

    # Calling again within 7 days -> 0 messages due to D7 cooldown
    sent_within_7d = send_network_alerts(
        paths,
        now_dt=now_utc + timedelta(days=3),
        sender=lambda m: sent_msgs.append(m) or True,
    )
    assert sent_within_7d == 0
    assert len(sent_msgs) == 2

    # NULL on one day prevents follower alert
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE channel_stats SET followers = NULL WHERE account_id = ? AND day = '2026-11-25'",
            (acc_id,),
        )
    assert detect_follower_drop(paths.db_file, acc_id, day="2026-11-27") is None


def test_min_followers_stage_transition_and_network_api_and_nightly_tick(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_net_api", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(paths.db_file, name="Kênh Tăng Trưởng", niche="Thể thao")
    ws_archived = create_workspace(paths.db_file, name="Kênh Đã Lưu Trữ", niche="Cũ")
    archive_workspace(paths.db_file, ws_archived)

    acc_1 = upsert_account(
        paths,
        platform="youtube",
        external_id="yt_net_1",
        name="YT Sport",
        access_token="t1",
        workspace_id=ws_id,
    )
    acc_2 = upsert_account(
        paths,
        platform="instagram",
        external_id="ig_net_2",
        name="IG Sport",
        access_token="t2",
        workspace_id=ws_id,
    )

    with TestClient(app) as client:
        # Unknown stage_rules key -> 400 with exact supported-keys message
        bad_rule = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={"stage_rules": {"growth": {"min_revenue": 500}}},
        )
        assert bad_rule.status_code == 400
        assert "chỉ hỗ trợ 'min_posts', 'min_followers'" in bad_rule.json()["detail"]

        # Require BOTH min_posts=2 AND min_followers=1000 to advance to `growth`
        ok_rule = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={"stage_rules": {"growth": {"min_posts": 2, "min_followers": 1000}}},
        )
        assert ok_rule.status_code == 200

        # Seed followers total = 700 + 400 = 1100 (>= 1000), but only 1 posted post (< 2) -> NO suggestion yet!
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "INSERT INTO channel_stats (account_id, day, followers, posts) VALUES (?, '2026-11-26', 700, 1), (?, '2026-11-27', 400, 0)",
                (acc_1, acc_2),
            )
        assert count_workspace_followers(paths.db_file, ws_id) == 1100
        assert evaluate_stage_transition(paths.db_file, ws_id) == ""

        now_utc = datetime(2026, 11, 28, 2, 0, tzinfo=timezone.utc)
        _seed_posted_video_with_72h(
            paths.db_file, ws_id, acc_1, posted_at_dt=now_utc - timedelta(days=1), views=500
        )
        assert evaluate_stage_transition(paths.db_file, ws_id) == ""

        # Second posted post -> BOTH `min_posts` (2) and `min_followers` (1100 >= 1000) met -> suggests `'growth'`!
        _seed_posted_video_with_72h(
            paths.db_file, ws_id, acc_1, posted_at_dt=now_utc - timedelta(hours=12), views=700
        )
        assert evaluate_stage_transition(paths.db_file, ws_id) == "growth"
        assert get_channel_profile(paths.db_file, ws_id)["stage_suggestion"] == "growth"

        # GET /api/v1/network returns expected shape and omits archived workspace
        net_res = client.get("/api/v1/network")
        assert net_res.status_code == 200
        ch_list = net_res.json()["channels"]
        ws_ids_returned = {int(c["workspace_id"]) for c in ch_list}
        assert ws_id in ws_ids_returned
        assert ws_archived not in ws_ids_returned

        ch_obj = next(c for c in ch_list if int(c["workspace_id"]) == ws_id)
        assert set(ch_obj.keys()) >= {
            "workspace_id",
            "name",
            "niche",
            "stage",
            "stage_suggestion",
            "mix",
            "accounts",
        }
        assert len(ch_obj["accounts"]) == 2
        assert set(ch_obj["accounts"][0].keys()) >= {
            "account_id",
            "platform",
            "name",
            "followers",
            "followers_delta_28d",
            "median_recent",
            "median_baseline",
            "series_28d",
            "alerts",
        }

        # Clear test tokens before calling /network/refresh & nightly tick so zero real HTTP requests fire
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE accounts SET secret_key = '' WHERE id IN (?, ?)",
                (acc_1, acc_2),
            )

        # POST /api/v1/network/refresh writes today's `channel_stats` rows safely (no tokens -> followers NULL)
        ref_res = client.post("/api/v1/network/refresh")
        assert ref_res.status_code == 200
        assert ref_res.json()["accounts"] == 2

        today_str = local_day(app_timezone(paths.db_file))
        for aid in (acc_1, acc_2):
            row = query_one(
                paths.db_file,
                "SELECT followers FROM channel_stats WHERE account_id = ? AND day = ?",
                (aid, today_str),
            )
            assert row is not None
            assert row["followers"] is None

    # Direct `network_overview` + nightly scheduler tick smoke check (runs collect -> stage transition)
    ov = network_overview(paths.db_file, now_dt=now_utc)
    assert any(int(c["workspace_id"]) == ws_id for c in ov)
    sched = AppScheduler(paths)
    asyncio.run(sched._tick_nightly_backup())


def test_send_network_alerts_quiet_hours_falsy_result_retries_until_sent(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_quiet_retry", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Im Lặng", niche="Công nghệ")
    acc_id = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_quiet_1",
        name="Page Tech",
        access_token="tok_q",
        workspace_id=ws_id,
    )

    now_utc = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)
    for idx in range(10):
        _seed_posted_video_with_72h(
            paths.db_file,
            ws_id,
            acc_id,
            posted_at_dt=now_utc - timedelta(days=12 + idx),
            views=1000,
        )
    for d_ago in (5, 6, 7):
        _seed_posted_video_with_72h(
            paths.db_file,
            ws_id,
            acc_id,
            posted_at_dt=now_utc - timedelta(days=d_ago),
            views=300,
        )

    # Dropped during quiet hours (`[]` falsy) -> returns 0 and no cooldown timestamp saved
    assert send_network_alerts(paths, now_dt=now_utc, sender=lambda _m: []) == 0
    cooldown_key = f"network_alert:{acc_id}:reach"
    assert query_one(paths.db_file, "SELECT value FROM settings WHERE key = ?", (cooldown_key,)) is None

    # Next tick succeeds (`[1]` truthy) -> returns 1 and persists cooldown timestamp
    assert (
        send_network_alerts(
            paths,
            now_dt=now_utc + timedelta(hours=1),
            sender=lambda _m: [1],
        )
        == 1
    )
    saved = query_one(paths.db_file, "SELECT value FROM settings WHERE key = ?", (cooldown_key,))
    assert saved is not None and str(saved["value"])

    # Third call within 7 days respects cooldown
    assert (
        send_network_alerts(
            paths,
            now_dt=now_utc + timedelta(days=2),
            sender=lambda _m: [2],
        )
        == 0
    )


def test_tiktok_and_threads_follower_parsers_and_fetch(tmp_path: Path) -> None:
    import httpx

    from videocreator.network.followers import (
        FOLLOWER_SUPPORTED_PLATFORMS,
        parse_threads_follower_count,
        parse_tiktok_follower_count,
    )

    assert {"tiktok", "threads"}.issubset(FOLLOWER_SUPPORTED_PLATFORMS)

    # Pure TikTok parser
    assert parse_tiktok_follower_count(
        {"data": {"user": {"follower_count": 4250}}, "error": {"code": "ok"}}
    ) == 4250
    assert parse_tiktok_follower_count({"data": {"user": {}}, "error": {"code": "ok"}}) is None
    assert parse_tiktok_follower_count({"error": {"code": "scope_not_authorized"}}) is None
    assert parse_tiktok_follower_count("bad") is None

    # Pure Threads parser
    assert parse_threads_follower_count(
        {"data": [{"name": "followers_count", "total_value": {"value": 1980}}]}
    ) == 1980
    assert parse_threads_follower_count({"data": []}) is None
    assert parse_threads_follower_count({"error": {"message": "OAuthException"}}) is None
    assert parse_threads_follower_count({"data": [{"name": "followers_count", "total_value": {}}]}) is None

    # End-to-end fetch via in-process httpx.MockTransport (no real network)
    app = create_app(data_dir=tmp_path / "data_tt_th", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh TT/TH")
    acc_tt = upsert_account(
        paths,
        platform="tiktok",
        external_id="tt_u1",
        name="TT",
        access_token="tok_tt",
        workspace_id=ws_id,
    )
    acc_th = upsert_account(
        paths,
        platform="threads",
        external_id="th_u1",
        name="TH",
        access_token="tok_th",
        workspace_id=ws_id,
    )
    tt_row = query_one(paths.db_file, "SELECT * FROM accounts WHERE id = ?", (acc_tt,))
    th_row = query_one(paths.db_file, "SELECT * FROM accounts WHERE id = ?", (acc_th,))
    assert tt_row is not None and th_row is not None

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "open.tiktokapis.com/v2/user/info/" in url:
            return httpx.Response(
                200,
                json={"data": {"user": {"follower_count": 12345}}, "error": {"code": "ok"}},
            )
        if "graph.threads.net/v1.0/th_u1/threads_insights" in url:
            return httpx.Response(
                200,
                json={"data": [{"name": "followers_count", "total_value": {"value": 678}}]},
            )
        return httpx.Response(404, json={"error": "not found"})

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        assert fetch_follower_count(paths, tt_row, http_client=client) == 12345
        assert fetch_follower_count(paths, th_row, http_client=client) == 678

    def _err_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"code": "access_denied"}})

    with httpx.Client(transport=httpx.MockTransport(_err_handler)) as err_client:
        assert fetch_follower_count(paths, tt_row, http_client=err_client) is None
        assert fetch_follower_count(paths, th_row, http_client=err_client) is None

