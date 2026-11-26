"""Real SQLite tests for the second review round: auto-hunter retry/lazy readiness, per-workspace
scan/suggestion scoping, channel-aware prompts, shared SSE snapshots and the idle Muse tick (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.api.v1.routes_system import _shared_snapshot_payload
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.paths import AppPaths
from videocreator.pipeline.plan_prompts import build_planner_prompt
from videocreator.secrets_store import SecretsStore
from videocreator.studio.brief import build_brief
from videocreator.studio.plan import build_fallback_captions
from videocreator.trends.auto_hunter import (
    get_auto_hunter_config,
    run_auto_scan_trends_job,
    run_auto_trend_hunter_tick,
    update_auto_hunter_config,
)
from videocreator.trends.readiness import clear_apify_usage_cache
from videocreator.trends.scan_job import _post_scan_for_workspace
from videocreator.trends.suggest import summarize_shot_library
from videocreator.workspaces import channel_label, create_workspace, niche_hashtag

pytestmark = pytest.mark.local

NOW = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)


def _ready_youtube_watch(paths: AppPaths, ws_id: int = 1) -> None:
    SecretsStore(paths.secrets_file).set("YOUTUBE_API_KEY", "AIzaSyA12345678901234567890123456789012")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO watch_items (source, kind, value, enabled, workspace_id) VALUES ('youtube', 'keyword', ?, 1, ?)",
            (f"kenh-{ws_id}", ws_id),
        )


def _seed_shot(paths: AppPaths, ws_id: int, name: str) -> int:
    rel = f"footage/{name}.mp4"
    (paths.media_dir / rel).parent.mkdir(parents=True, exist_ok=True)
    (paths.media_dir / rel).write_bytes(b"\x00" * 64)
    with get_conn(paths.db_file) as conn:
        f_id = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, path, sha256, status) VALUES (?, ?, ?, 'analysed')",
                (ws_id, rel, f"sha_{name}"),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) "
                "VALUES (?, 0, 0.0, 3.0, ?, 0, 4)",
                (f_id, f"Cảnh {name}"),
            ).lastrowid
            or 0
        )


def test_failed_auto_scan_is_retried_next_tick_and_counts_toward_daily_cap(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    _ready_youtube_watch(paths)
    update_auto_hunter_config(paths.db_file, 1, daily_auto_scan_cap=2)

    first = run_auto_trend_hunter_tick(paths, now_dt=NOW)
    assert first[0]["status"] == "queued"
    # Queuing no longer stamps the last scan time; only a finished scan does.
    assert get_auto_hunter_config(paths.db_file, 1)["last_auto_scan_at"] is None

    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_auto_runs SET status = 'failed' WHERE id = ?", (first[0]["run_id"],))
        conn.execute("UPDATE jobs SET status = 'failed' WHERE id = ?", (first[0]["job_id"],))

    retry = run_auto_trend_hunter_tick(paths, now_dt=NOW + timedelta(minutes=10))
    assert retry[0]["status"] == "queued", "a failed scan must not wait a full interval"

    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_auto_runs SET status = 'failed' WHERE id = ?", (retry[0]["run_id"],))
        conn.execute("UPDATE jobs SET status = 'failed' WHERE id = ?", (retry[0]["job_id"],))

    capped = run_auto_trend_hunter_tick(paths, now_dt=NOW + timedelta(minutes=20))
    assert capped[0]["status"] == "daily_cap_reached"


def test_auto_scan_job_with_unknown_run_never_guesses_a_workspace(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws2 = int(create_workspace(paths.db_file, name="Kênh Hai", niche="du lịch"))

    msg = run_auto_scan_trends_job(paths, ws2)
    assert "không tìm thấy" in msg
    assert get_auto_hunter_config(paths.db_file, ws2)["last_auto_status"] == "idle"


def test_tick_skips_source_readiness_when_no_workspace_is_due(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    _ready_youtube_watch(paths)
    update_auto_hunter_config(paths.db_file, 1, enabled=False)

    res = run_auto_trend_hunter_tick(paths, now_dt=NOW)
    assert res == [{"workspace_id": 1, "status": "disabled"}]


def test_scan_post_processing_uses_each_workspace_hot_thresholds(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws2 = int(create_workspace(paths.db_file, name="Kênh Nhỏ", niche="ẩm thực"))
    update_auto_hunter_config(paths.db_file, 1, min_views=10000, min_outlier_mult=0.0)
    update_auto_hunter_config(paths.db_file, ws2, min_views=1000, min_outlier_mult=0.0)
    ids: dict[int, int] = {}
    with get_conn(paths.db_file) as conn:
        for ws in (1, ws2):
            ids[ws] = int(
                conn.execute(
                    "INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, metrics_json) "
                    "VALUES (?, 'youtube', ?, 'https://youtube.com/x', '2026-11-25T00:00:00Z', 10.0, '{\"views\": 5000}')",
                    (ws, f"yt_{ws}"),
                ).lastrowid
                or 0
            )

    hot_ws1, *_ = _post_scan_for_workspace(paths, 1, get_auto_hunter_config(paths.db_file, 1), [ids[1]], 1, False)
    hot_ws2, *_ = _post_scan_for_workspace(paths, ws2, get_auto_hunter_config(paths.db_file, ws2), [ids[ws2]], 1, False)
    assert hot_ws1 == 0
    assert hot_ws2 == 1


def test_shot_summary_and_studio_brief_stay_inside_the_workspace(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws2 = int(create_workspace(paths.db_file, name="Kênh Bếp", niche="ẩm thực"))
    own_shot = _seed_shot(paths, ws2, "bep")
    other_shot = _seed_shot(paths, 1, "khac")

    summary = summarize_shot_library(paths.db_file, ws2)
    assert [s["id"] for s in summary["shots"]] == [own_shot]
    assert summarize_shot_library(paths.db_file)["total_shots"] == 2

    brief, files = build_brief(paths, "Video món mới", {}, workspace_id=ws2)
    assert [s["shot_id"] for s in brief["shots"]] == [own_shot]
    assert other_shot not in [s["shot_id"] for s in brief["shots"]]
    assert brief["channel"] == "Kênh Bếp (ngành hàng: ẩm thực)"
    assert len(files) == 1


def test_prompts_name_the_channel_instead_of_a_fixed_industry(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    ws = int(create_workspace(db_file, name="Gỗ Mộc", niche="Đồ gỗ"))
    label = channel_label(db_file, ws)
    assert label == "Gỗ Mộc (ngành hàng: Đồ gỗ)"
    assert channel_label(db_file, 1) == "Workspace Mặc định"

    prompt = build_planner_prompt(
        shots=[{"id": 1, "start_s": 0.0, "end_s": 3.0, "product_ids": [], "description": "", "tags": []}],
        products=[],
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15,
        channel=label,
    )
    assert "Gỗ Mộc (ngành hàng: Đồ gỗ)" in prompt
    assert "trang sức" not in prompt and "tuổi bạc" not in prompt

    caps = build_fallback_captions("Bàn gỗ mới", [{"text": "Bàn gỗ sồi"}], niche_tag=niche_hashtag("Đồ gỗ"))
    assert "dogo" in " ".join(caps["tiktok"]["hashtags"])
    assert not any("trangsuc" in t or "jewelry" in t for c in caps.values() for t in c["hashtags"])


def test_sse_snapshot_is_shared_between_tabs_within_its_ttl(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    first = _shared_snapshot_payload(paths, None)
    with get_conn(paths.db_file) as conn:
        conn.execute("INSERT INTO jobs (kind, status, lane, workspace_id) VALUES ('render', 'queued', 'compute', 1)")
    assert _shared_snapshot_payload(paths, None) == first, "second tab reuses the snapshot within the TTL"

    with TestClient(app) as client:
        fresh = client.get("/api/v1/events", params={"once": "true"}).text
    assert '"render"' in fresh, "once=true still builds a fresh snapshot"


def test_muse_tick_is_idle_without_tasks_and_makes_no_gateway_call(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path / "app_data")
    paths.ensure_dirs()
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.muse_gateway.enabled = True
    cfg.muse_gateway.base_url = "http://127.0.0.1:9"  # nothing listens here
    save_settings(paths.config_file, cfg)

    res = run_muse_dispatcher_tick(paths)
    assert res.get("idle") is True
    assert "error" not in res


def test_failed_plan_reopened_suggestion_is_not_pushed_to_telegram_again(tmp_path: Path) -> None:
    from videocreator.pipeline.plan_request import run_plan_footage, save_plan_request_params

    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, score, analysis_json) "
            "VALUES (40, 1, 'tiktok', 'tt_40', 'https://tiktok.com/40', '2026-11-26T00:00:00Z', 5.0, '{\"hook\":\"h\"}')"
        )
        conn.execute(
            "INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status) "
            "VALUES (404, 1, 40, 'Ý tưởng', '{\"formula\":\"hook-first\"}', 'accepted')"
        )
    save_plan_request_params(paths, -404, count=1, voice_lang="none", caption_lang="vi", suggestion_id=404, workspace_id=1)
    with pytest.raises(ValueError):
        run_plan_footage(paths, -404)

    row = query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = 404")
    assert row is not None and row["status"] == "sent"  # Telegram only pushes `new` suggestions
