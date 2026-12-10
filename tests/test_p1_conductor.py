"""Real SQLite + FastAPI TestClient tests for WP-1.9 Campaign, Content Item & Conductor (no mocks)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.campaigns.conductor import derive_stage, run_conductor_tick
from videocreator.campaigns.crud import create_campaign, list_campaign_items
from videocreator.channels import update_channel_profile
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.muse_gateway.store import create_muse_task
from videocreator.offers import create_offer
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.tg.notify import send_open_suggestions_async
from videocreator.trends.links import suggest_after_analysis
from videocreator.trends.suggest import (
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


def _make_sample_video(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x0ea5e9:s=360x640:d=4.0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(dest.resolve()),
        ]
    )
    return dest


class ConductorSuggestWriter(AIProvider):
    """Deterministic writer picking the first trend item ID found in `PHÂN TÍCH XU HƯỚNG`."""

    name = "conductor_suggest_writer"

    def __init__(self, shot_id: int | None = None) -> None:
        self.shot_id = shot_id
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is SuggestionsBatchSchema
        marker = '"trend_item_id": '
        idx = prompt.find(marker)
        tid = 1
        if idx >= 0:
            tail = prompt[idx + len(marker) :]
            digits = ""
            for ch in tail:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                tid = int(digits)
        rec = [self.shot_id] if self.shot_id is not None else []
        out = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=tid,
                    text=f"Ý tưởng tự động cho trend #{tid}",
                    formula_name="conductor-auto",
                    angle="benefit" if "QUẢNG BÁ CHUYỂN ĐỔI" in prompt else "",
                    recommended_shot_ids=rec,
                )
            ]
        )
        return schema.model_validate(out.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def _seed_trend_items(db_file: Path, ws_id: int, count: int, prefix: str = "tt") -> list[int]:
    ids: list[int] = []
    analysis = json.dumps({"hook": "Mở đầu cuốn hút", "analysis_mode": "video"}, ensure_ascii=False)
    with get_conn(db_file) as conn:
        for i in range(count):
            tid = int(
                conn.execute(
                    """
                    INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
                    VALUES (?, 'tiktok', ?, ?, '2026-11-26T00:00:00Z', ?, 'done', ?)
                    """,
                    (
                        ws_id,
                        f"{prefix}_{ws_id}_{i}",
                        f"https://tiktok.com/@c/video/{prefix}_{ws_id}_{i}",
                        90.0 - i,
                        analysis,
                    ),
                ).lastrowid
                or 0
            )
            ids.append(tid)
    return ids


def _seed_real_shot(paths, ws_id: int) -> int:
    rel = f"footage/cond_ws_{ws_id}.mp4"
    _make_sample_video(paths.media_dir / rel)
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, ?, 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_cond_{ws_id}", rel),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Cảnh quay thật', 1, 9)",
                (fid,),
            ).lastrowid
            or 0
        )


def test_derive_stage_pure_mappings() -> None:
    # Video present states
    assert derive_stage(video_status="planned") == "rendering"
    assert derive_stage(video_status="rendering") == "rendering"
    assert derive_stage(video_status="rendered") == "qa"
    assert derive_stage(video_status="scoring") == "qa"
    assert derive_stage(video_status="pending_approval") == "ready"
    assert derive_stage(video_status="approved") == "approved"
    assert derive_stage(video_status="scheduled") == "scheduled"
    assert derive_stage(video_status="partially_posted") == "scheduled"
    assert derive_stage(video_status="posted") == "posted"
    assert derive_stage(video_status="rejected") == "dropped"
    assert derive_stage(video_status="failed", attempts=0) == "rendering"
    assert derive_stage(video_status="failed", attempts=2) == "rendering"
    assert derive_stage(video_status="failed", attempts=3) == "failed"

    # Pre-video states
    assert derive_stage(has_active_assets=True, suggestion_status="accepted") == "assets"
    assert derive_stage(all_assets_failed=True, suggestion_status="accepted") == "failed"
    assert derive_stage(plan_job_status="queued", suggestion_status="accepted") == "scripting"
    assert derive_stage(plan_job_status="running", suggestion_status="accepted") == "scripting"
    assert derive_stage(plan_job_status="failed", suggestion_status="accepted") == "failed"
    assert derive_stage(suggestion_status="accepted") == "accepted"
    assert derive_stage(suggestion_status="new") == "idea"
    assert derive_stage() == "idea"


def test_load_settings_ignores_legacy_removed_trends_keys(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        '[trends]\nlookback_days = 14\nauto_produce_top_n = 2\nrender_mode = "ffmpeg_enhanced"\n',
        encoding="utf-8",
    )
    loaded = load_settings(cfg_file)
    assert loaded.trends.lookback_days == 14
    assert loaded.trends.render_mode == "ffmpeg_enhanced"
    assert not hasattr(loaded.trends, "auto_produce_top_n")


def test_conductor_mix_50_50_traffic_only_dedupe_and_suggestion_isolation(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_mix", start_worker=False)
    paths = app.state.paths

    cfg = load_settings(paths.config_file)
    cfg.trends.render_mode = "ffmpeg_enhanced"
    save_settings(paths.config_file, cfg)

    ws_promo = create_workspace(
        paths.db_file, name="Kênh Bán Hàng", niche="Mỹ phẩm", content_policy="hybrid_remix"
    )
    ws_traffic = create_workspace(
        paths.db_file, name="Kênh Kéo Traffic", niche="Kiến thức da", content_policy="hybrid_remix"
    )

    shot_promo = _seed_real_shot(paths, ws_promo)
    _seed_real_shot(paths, ws_traffic)

    # Set 50/50 goal_mix on ws_promo, and 60/40 on ws_traffic (D3 must ignore 60/40 when offer_id is None!)
    update_channel_profile(
        paths.db_file,
        ws_promo,
        {"stage": "monetize", "goal_mix": {"monetize": {"growth": 50, "promo": 50}}},
        actor="test",
    )
    update_channel_profile(
        paths.db_file,
        ws_traffic,
        {"stage": "monetize", "goal_mix": {"monetize": {"growth": 60, "promo": 40}}},
        actor="test",
    )

    offer = create_offer(
        paths.db_file,
        ws_promo,
        name="Serum Phục Hồi B5",
        kind="own",
        price=290000,
    )
    camp_promo = create_campaign(
        paths.db_file,
        ws_promo,
        name="Chiến dịch Serum 50/50",
        offer_id=offer["id"],
        daily_target=2,
    )
    camp_traffic = create_campaign(
        paths.db_file,
        ws_traffic,
        name="Chiến dịch Kéo Traffic Thuần",
        offer_id=None,
        daily_target=3,
    )

    _seed_trend_items(paths.db_file, ws_promo, 4, prefix="pr")
    _seed_trend_items(paths.db_file, ws_traffic, 4, prefix="tr")

    t_now = datetime(2026, 11, 27, 3, 0, tzinfo=timezone.utc)
    writer = ConductorSuggestWriter(shot_id=shot_promo)

    # Tick 1: creates 2 items for camp_promo (1 growth + 1 promo) and 3 items for camp_traffic (all 3 growth)
    res_1 = run_conductor_tick(paths, now_dt=t_now, writer_provider=writer)
    assert res_1["created"] == 5
    assert res_1["advanced"] == 0

    promo_items = list_campaign_items(paths.db_file, camp_promo["id"])
    assert len(promo_items) == 2
    assert sorted(i["kind"] for i in promo_items) == ["growth", "promo"]
    assert all(i["stage"] == "idea" for i in promo_items)

    # Suggestions created by Conductor remain `status == 'new'`, NOT auto-produced, and NOT turned `'sent'` by notify!
    sug_ids = [int(i["suggestion_id"]) for i in promo_items if i["suggestion_id"] is not None]
    sug_rows = query_all(
        paths.db_file,
        f"SELECT id, status, content_kind, offer_id FROM suggestions WHERE id IN ({','.join('?' for _ in sug_ids)})",
        sug_ids,
    )
    assert all(r["status"] == "new" for r in sug_rows)
    sent_cnt = asyncio.run(send_open_suggestions_async(paths, respect_quiet_hours=False))
    assert sent_cnt == 0
    sug_rows_after = query_all(
        paths.db_file,
        f"SELECT status FROM suggestions WHERE id IN ({','.join('?' for _ in sug_ids)})",
        sug_ids,
    )
    assert all(r["status"] == "new" for r in sug_rows_after)

    traffic_items = list_campaign_items(paths.db_file, camp_traffic["id"])
    assert len(traffic_items) == 3
    assert [i["kind"] for i in traffic_items] == ["growth", "growth", "growth"]

    # D10: `suggest_after_analysis` skips workspaces with an active campaign!
    extra_tids = _seed_trend_items(paths.db_file, ws_promo, 1, prefix="extra")
    assert suggest_after_analysis(paths, extra_tids[0], pinned=True, writer_provider=writer) == []
    assert suggest_after_analysis(paths, extra_tids[0], pinned=False, writer_provider=writer) == []

    # Manual `make_suggestions` creates suggestions in `status == 'new'`
    manual_sids = make_suggestions(
        paths,
        writer_provider=writer,
        max_suggestions=1,
        trend_item_ids=extra_tids,
        workspace_id=ws_promo,
        notify=False,
    )
    assert len(manual_sids) == 1
    m_row = query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = ?", (manual_sids[0],))
    assert m_row is not None and m_row["status"] == "new"

    # Tick 2: does NOT create duplicate items (`created == 0`), advances the 5 `idea` items (`advanced == 5`)!
    res_2 = run_conductor_tick(
        paths, now_dt=t_now + timedelta(minutes=10), writer_provider=writer
    )
    assert res_2["created"] == 0
    assert res_2["advanced"] == 5
    promo_items_2 = list_campaign_items(paths.db_file, camp_promo["id"])
    assert len(promo_items_2) == 2
    assert all(i["stage"] == "accepted" for i in promo_items_2)


def test_conductor_muse_budget_holds_idea_and_failed_video_retries_then_fails_on_fourth(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_budget_retry", start_worker=False)
    paths = app.state.paths
    cfg = load_settings(paths.config_file)
    cfg.trends.render_mode = "ffmpeg_enhanced"
    save_settings(paths.config_file, cfg)

    ws_id = create_workspace(
        paths.db_file, name="Kênh Ngân Sách", niche="Đồ da", content_policy="hybrid_remix"
    )
    shot_id = _seed_real_shot(paths, ws_id)
    _seed_trend_items(paths.db_file, ws_id, 3, prefix="bg")

    camp = create_campaign(
        paths.db_file,
        ws_id,
        name="Chiến dịch Giới Hạn Muse",
        offer_id=None,
        daily_target=1,
        budgets={"muse_tasks_per_day": 6},
    )

    t0 = datetime(2026, 11, 27, 2, 0, tzinfo=timezone.utc)
    writer = ConductorSuggestWriter(shot_id=shot_id)

    # Tick 1 creates 1 `idea` item
    r1 = run_conductor_tick(paths, now_dt=t0, writer_provider=writer)
    assert r1["created"] == 1
    items = list_campaign_items(paths.db_file, camp["id"])
    assert len(items) == 1
    item_id = items[0]["id"]
    sid = int(items[0]["suggestion_id"])

    # Seed 3 Muse tasks today (`t0`) for this suggestion -> 3 + 4 = 7 > 6 (`muse_tasks_per_day`)!
    muse_task_ids: list[int] = []
    for idx in range(3):
        mt = create_muse_task(
            paths.db_file,
            workspace_id=ws_id,
            kind="video",
            model="muse-video",
            purpose="asset_resolver",
            ref_type="suggestion",
            ref_id=sid,
            prompt=f"Scene {idx}",
        )
        muse_task_ids.append(int(mt["id"]))
    with get_conn(paths.db_file) as conn:
        conn.execute(
            f"UPDATE muse_tasks SET created_at = '2026-11-27T02:01:00Z' WHERE id IN ({','.join('?' for _ in muse_task_ids)})",
            muse_task_ids,
        )

    # Tick 2 holds item at `idea` due to Muse budget!
    r2 = run_conductor_tick(paths, now_dt=t0 + timedelta(minutes=10), writer_provider=writer)
    assert r2["held_by_budget"] == 1
    assert r2["advanced"] == 0
    held_item = query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (item_id,))
    assert held_item is not None and held_item["stage"] == "idea"

    # Raise Muse budget -> next tick advances `idea` -> `accepted`!
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET budgets_json = ? WHERE id = ?",
            (json.dumps({"muse_tasks_per_day": 12}), camp["id"]),
        )
    r3 = run_conductor_tick(paths, now_dt=t0 + timedelta(minutes=20), writer_provider=writer)
    assert r3["advanced"] == 1

    # Seed a `failed` video for `sid` and verify 3 retries (1h / 6h / 24h) + 4th failure -> item `failed`!
    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, suggestion_id, status, error, plan_json, captions_json)
                VALUES (?, ?, 'failed', 'FFmpeg transient crash', '{"shots":[]}', '{}')
                """,
                (ws_id, sid),
            ).lastrowid
            or 0
        )

    # Failure #1 at `t_fail_1` -> enqueues `render`, `attempts=1`, backoff +1h
    t_fail_1 = t0 + timedelta(hours=1)
    rt1 = run_conductor_tick(paths, now_dt=t_fail_1, writer_provider=writer)
    assert rt1["advanced"] == 1
    row_after_1 = query_one(paths.db_file, "SELECT * FROM content_items WHERE id = ?", (item_id,))
    assert row_after_1 is not None
    assert row_after_1["stage"] == "rendering"
    assert int(row_after_1["attempts"]) == 1
    assert row_after_1["next_action_at"] == (t_fail_1 + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rjobs_1 = query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'render' AND ref_id = ?", (vid,))
    assert len(rjobs_1) == 1

    # Simulate render job #1 failing before +1h -> tick at +30m waits for backoff!
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'failed' WHERE kind = 'render' AND ref_id = ?", (vid,))
        conn.execute("UPDATE videos SET status = 'failed', error = 'Crash #2' WHERE id = ?", (vid,))

    rt_early = run_conductor_tick(
        paths, now_dt=t_fail_1 + timedelta(minutes=30), writer_provider=writer
    )
    assert rt_early["advanced"] == 0
    assert int(query_one(paths.db_file, "SELECT attempts FROM content_items WHERE id = ?", (item_id,))["attempts"]) == 1  # type: ignore[index]

    # Failure #2 at `t_fail_1 + 1h` -> enqueues `render`, `attempts=2`, backoff +6h
    t_fail_2 = t_fail_1 + timedelta(hours=1)
    rt2 = run_conductor_tick(paths, now_dt=t_fail_2, writer_provider=writer)
    assert rt2["advanced"] == 1
    row_after_2 = query_one(paths.db_file, "SELECT * FROM content_items WHERE id = ?", (item_id,))
    assert row_after_2 is not None
    assert int(row_after_2["attempts"]) == 2
    assert row_after_2["next_action_at"] == (t_fail_2 + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Failure #3 at `t_fail_2 + 6h` -> enqueues `render`, `attempts=3`, backoff +24h
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'failed' WHERE kind = 'render' AND ref_id = ?", (vid,))
        conn.execute("UPDATE videos SET status = 'failed', error = 'Crash #3' WHERE id = ?", (vid,))
    t_fail_3 = t_fail_2 + timedelta(hours=6)
    rt3 = run_conductor_tick(paths, now_dt=t_fail_3, writer_provider=writer)
    assert rt3["advanced"] == 1
    row_after_3 = query_one(paths.db_file, "SELECT * FROM content_items WHERE id = ?", (item_id,))
    assert row_after_3 is not None
    assert int(row_after_3["attempts"]) == 3
    assert row_after_3["next_action_at"] == (t_fail_3 + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Failure #4 (after 3rd retry also fails) -> marks item `failed` (`lần 4 -> failed`)!
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'failed' WHERE kind = 'render' AND ref_id = ?", (vid,))
        conn.execute("UPDATE videos SET status = 'failed', error = 'Crash #4' WHERE id = ?", (vid,))
    t_fail_4 = t_fail_3 + timedelta(hours=24)
    rt4 = run_conductor_tick(paths, now_dt=t_fail_4, writer_provider=writer)
    assert rt4["failed"] == 1
    row_after_4 = query_one(paths.db_file, "SELECT * FROM content_items WHERE id = ?", (item_id,))
    assert row_after_4 is not None
    assert row_after_4["stage"] == "failed"
    assert int(row_after_4["attempts"]) == 4
    assert "Crash #4" in str(row_after_4["error"] or "")


def test_campaigns_v1_api_d7_validation_and_plan_failure_no_retry(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_api", start_worker=False)
    paths = app.state.paths
    ws_a = create_workspace(
        paths.db_file, name="Kênh A", niche="Sách", content_policy="full_ai"
    )
    ws_b = create_workspace(paths.db_file, name="Kênh B", niche="Nhạc")

    offer_b = create_offer(paths.db_file, ws_b, name="Offer Kênh B", kind="own")
    offer_paused = create_offer(
        paths.db_file, ws_a, name="Offer Tạm Dừng", kind="own", status="paused"
    )

    with TestClient(app) as client:
        # D7: autonomy_level != 1 -> 400
        bad_lvl = client.post(
            "/api/v1/campaigns",
            json={"workspace_id": ws_a, "name": "Sai mức tự động", "autonomy_level": 2},
        )
        assert bad_lvl.status_code == 400

        # Foreign workspace offer -> 400
        bad_ws = client.post(
            "/api/v1/campaigns",
            json={"workspace_id": ws_a, "name": "Sai kênh offer", "offer_id": offer_b["id"]},
        )
        assert bad_ws.status_code == 400

        # Non-active offer -> 400
        bad_status = client.post(
            "/api/v1/campaigns",
            json={"workspace_id": ws_a, "name": "Offer paused", "offer_id": offer_paused["id"]},
        )
        assert bad_status.status_code == 400

        # Valid create -> pause -> resume -> tick (no candidates) -> end
        ok_res = client.post(
            "/api/v1/campaigns",
            json={"workspace_id": ws_a, "name": "Chiến dịch Sách Hay", "daily_target": 2},
        )
        assert ok_res.status_code == 201
        cid = ok_res.json()["campaign"]["id"]

        tick_empty = client.post(f"/api/v1/campaigns/{cid}/tick")
        assert tick_empty.status_code == 200
        assert tick_empty.json()["result"]["no_candidates"] == 2

        pause_res = client.post(f"/api/v1/campaigns/{cid}/pause")
        assert pause_res.status_code == 200
        assert pause_res.json()["campaign"]["status"] == "paused"

        # Seed an accepted suggestion whose `plan` job failed -> D12 marks item `failed` immediately
        with get_conn(paths.db_file) as conn:
            conn.execute("UPDATE campaigns SET status = 'active' WHERE id = ?", (cid,))
            sid = int(
                conn.execute(
                    "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Ý tưởng lỗi plan', '{}', 'accepted', 'growth')",
                    (ws_a,),
                ).lastrowid
                or 0
            )
            conn.execute(
                "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id) VALUES (?, ?, 'growth', 'scripting', ?)",
                (cid, ws_a, sid),
            )
            conn.execute(
                "INSERT INTO jobs (workspace_id, kind, lane, ref_id, status, error) VALUES (?, 'plan', 'io', ?, 'failed', 'Kho shot trống')",
                (ws_a, -sid),
            )

        tick_fail_plan = client.post(f"/api/v1/campaigns/{cid}/tick")
        assert tick_fail_plan.status_code == 200
        assert tick_fail_plan.json()["result"]["failed"] == 1

        items_res = client.get(f"/api/v1/campaigns/{cid}/items")
        assert items_res.status_code == 200
        items = items_res.json()["items"]
        assert len(items) == 1
        assert items[0]["stage"] == "failed"
        assert "Kho shot trống" in str(items[0]["error"] or "")

        end_res = client.post(f"/api/v1/campaigns/{cid}/end")
        assert end_res.status_code == 200
        assert end_res.json()["campaign"]["status"] == "ended"


class _PreAnalysedYoutubeAdapter:
    """In-process YouTube TrendSource returning pre-analysed items for scan tests."""

    name = "youtube"
    kinds = ("keyword", "account")

    def __init__(self, items: list) -> None:
        self._items = items

    def status(self) -> tuple[bool, str | None]:
        return True, None

    def fetch(self, _watch) -> list:
        return list(self._items)


def test_auto_scan_and_post_scan_skip_make_suggestions_when_campaign_active(
    tmp_path: Path,
) -> None:
    from videocreator.secrets_store import SecretsStore
    from videocreator.trends.auto_hunter import (
        get_auto_hunter_config,
        run_auto_scan_trends_job,
        run_auto_trend_hunter_tick,
        update_auto_hunter_config,
    )
    from videocreator.trends.base import TrendItem
    from videocreator.trends.readiness import clear_apify_usage_cache
    from videocreator.trends.scan_job import _post_scan_for_workspace

    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path / "data_d10_scans", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file, name="Kênh Săn Xu Hướng D10", niche="Đồ bếp", content_policy="hybrid_remix"
    )
    shot_id = _seed_real_shot(paths, ws_id)

    sec = SecretsStore(paths.secrets_file)
    sec.set("YOUTUBE_API_KEY", "AIzaSyA12345678901234567890123456789012")
    sec.set("GEMINI_API_KEY", "test-gemini-key-for-readiness")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO watch_items (source, kind, value, enabled, workspace_id) VALUES ('youtube', 'keyword', 'do-bep', 1, ?)",
            (ws_id,),
        )
    update_auto_hunter_config(
        paths.db_file,
        ws_id,
        enabled=True,
        daily_auto_scan_cap=3,
        min_views=1000,
        min_outlier_mult=0.0,
        notify_telegram=False,
    )

    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch Đang Chạy", daily_target=2)

    now_dt = datetime(2026, 11, 27, 2, 0, tzinfo=timezone.utc)
    analysis_str = json.dumps({"hook": "Mẹo nhà bếp", "analysis_mode": "video"}, ensure_ascii=False)
    with get_conn(paths.db_file) as conn:
        t1 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, metrics_json, analysis_status, analysis_json)
                VALUES (?, 'youtube', 'yt_hot_1', 'https://youtube.com/shorts/yt_hot_1', '2026-11-26T00:00:00Z', 88.0, '{"views": 50000}', 'done', ?)
                """,
                (ws_id, analysis_str),
            ).lastrowid
            or 0
        )

    writer = ConductorSuggestWriter(shot_id=shot_id)
    ah_cfg = get_auto_hunter_config(paths.db_file, ws_id)

    # 1a. Manual scan post-processing (`_post_scan_for_workspace`) skips `make_suggestions` while campaign is active
    hot_cnt, queued, sugs, note = _post_scan_for_workspace(
        paths, ws_id, ah_cfg, [t1], 1, True, writer_provider=writer
    )
    assert hot_cnt == 1
    assert queued == []
    assert sugs == []
    assert "Conductor tự tạo đề xuất" in note
    assert query_all(paths.db_file, "SELECT id FROM suggestions") == []

    # 1b. Scheduled auto-scan (`run_auto_scan_trends_job`) also skips `make_suggestions` while campaign is active
    tick = run_auto_trend_hunter_tick(paths, now_dt=now_dt)
    ws_tick = next(x for x in tick if x["workspace_id"] == ws_id)
    assert ws_tick["status"] == "queued"
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = ?", (ws_tick["job_id"],))

    adapter = _PreAnalysedYoutubeAdapter(
        [
            TrendItem(
                source="youtube",
                external_id="yt_hot_1",
                url="https://youtube.com/shorts/yt_hot_1",
                author="ChefVN",
                caption="Mẹo bếp hay",
                published_at=now_dt - timedelta(hours=3),
                metrics={"views": 50000},
            )
        ]
    )
    summary_active = run_auto_scan_trends_job(
        paths,
        int(ws_tick["run_id"]),
        source_overrides={"youtube": adapter},
        now_dt=now_dt,
        writer_provider=writer,
    )
    assert "Conductor tự tạo đề xuất" in summary_active
    assert query_all(paths.db_file, "SELECT id FROM suggestions") == []

    # 2. Pause the campaign -> both `_post_scan_for_workspace` and `run_auto_scan_trends_job` create suggestions again!
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE campaigns SET status = 'paused' WHERE id = ?", (camp["id"],))
        t2 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, metrics_json, analysis_status, analysis_json)
                VALUES (?, 'youtube', 'yt_hot_2', 'https://youtube.com/shorts/yt_hot_2', '2026-11-26T01:00:00Z', 85.0, '{"views": 40000}', 'done', ?)
                """,
                (ws_id, analysis_str),
            ).lastrowid
            or 0
        )

    _, _, sugs_paused, _ = _post_scan_for_workspace(
        paths, ws_id, ah_cfg, [t1], 1, True, writer_provider=writer
    )
    assert len(sugs_paused) == 1

    # Queue second auto-scan after interval (12h) when campaign is paused -> creates suggestion for remaining analysed item `t2`!
    later_dt = now_dt + timedelta(hours=13)
    tick_2 = run_auto_trend_hunter_tick(paths, now_dt=later_dt)
    ws_tick_2 = next(x for x in tick_2 if x["workspace_id"] == ws_id)
    assert ws_tick_2["status"] == "queued"
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = ?", (ws_tick_2["job_id"],))

    adapter_2 = _PreAnalysedYoutubeAdapter(
        [
            TrendItem(
                source="youtube",
                external_id="yt_hot_2",
                url="https://youtube.com/shorts/yt_hot_2",
                author="ChefVN",
                caption="Mẹo bếp 2",
                published_at=now_dt - timedelta(hours=2),
                metrics={"views": 40000},
            )
        ]
    )
    summary_paused = run_auto_scan_trends_job(
        paths,
        int(ws_tick_2["run_id"]),
        source_overrides={"youtube": adapter_2},
        now_dt=later_dt,
        writer_provider=writer,
    )
    assert "1 đề xuất mới" in summary_paused
    assert len(query_all(paths.db_file, "SELECT id FROM suggestions WHERE workspace_id = ?", (ws_id,))) == 2


def test_conductor_tick_lock_returns_409_when_busy_and_200_after_release(
    tmp_path: Path,
) -> None:
    import videocreator.campaigns.conductor as conductor_mod

    app = create_app(data_dir=tmp_path / "data_lock", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Khóa Tick", niche="Gốm")
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch Khóa", daily_target=2)

    with TestClient(app) as client:
        acquired = conductor_mod._TICK_LOCK.acquire(blocking=False)
        assert acquired is True
        try:
            busy_res = client.post(f"/api/v1/campaigns/{camp['id']}/tick")
            assert busy_res.status_code == 409
            assert "đang chạy" in busy_res.json()["detail"].lower()
            assert list_campaign_items(paths.db_file, camp["id"]) == []
        finally:
            conductor_mod._TICK_LOCK.release()

        ok_res = client.post(f"/api/v1/campaigns/{camp['id']}/tick")
        assert ok_res.status_code == 200
        assert ok_res.json()["campaign_id"] == camp["id"]


def test_ended_campaign_cannot_be_reopened_or_paused_but_allows_metadata_patch(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_ended", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Đã Kết Thúc", niche="Nến thơm")

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/campaigns",
            json={"workspace_id": ws_id, "name": "Chiến dịch Nến Mùa Đông", "daily_target": 2},
        )
        assert created.status_code == 201
        cid = created.json()["campaign"]["id"]

        ended = client.post(f"/api/v1/campaigns/{cid}/end")
        assert ended.status_code == 200
        assert ended.json()["campaign"]["status"] == "ended"

        # Calling /end again remains idempotent 200
        ended_again = client.post(f"/api/v1/campaigns/{cid}/end")
        assert ended_again.status_code == 200
        assert ended_again.json()["campaign"]["status"] == "ended"

        # PATCH status='active' or 'paused' -> 400, status remains 'ended'
        reopen = client.patch(f"/api/v1/campaigns/{cid}", json={"status": "active"})
        assert reopen.status_code == 400
        assert "không thể mở lại" in reopen.json()["detail"].lower()

        reopen_paused = client.patch(f"/api/v1/campaigns/{cid}", json={"status": "paused"})
        assert reopen_paused.status_code == 400

        still_ended = client.get(f"/api/v1/campaigns/{cid}").json()["campaign"]
        assert still_ended["status"] == "ended"

        # POST /pause -> 400
        pause_ended = client.post(f"/api/v1/campaigns/{cid}/pause")
        assert pause_ended.status_code == 400

        # PATCH metadata (name, budgets) on ended campaign -> 200
        renamed = client.patch(
            f"/api/v1/campaigns/{cid}",
            json={"name": "Tên mới lưu trữ", "budgets": {"renders_per_day": 3}},
        )
        assert renamed.status_code == 200
        assert renamed.json()["campaign"]["name"] == "Tên mới lưu trữ"
        assert renamed.json()["campaign"]["status"] == "ended"


def test_conductor_falls_back_to_growth_when_campaign_offer_becomes_inactive(
    tmp_path: Path,
) -> None:
    from videocreator.offers import update_offer

    app = create_app(data_dir=tmp_path / "data_inactive_offer", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file, name="Kênh Offer Hết Hạn", niche="Chăm sóc tóc", content_policy="hybrid_remix"
    )
    shot_id = _seed_real_shot(paths, ws_id)
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"stage": "monetize", "goal_mix": {"monetize": {"growth": 50, "promo": 50}}},
        actor="test",
    )

    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Tinh Dầu Bưởi Mộc",
        kind="own",
        price=199000,
        profile={"usp": ["Giảm gãy rụng sau 4 tuần"]},
    )
    camp = create_campaign(
        paths.db_file,
        ws_id,
        name="Chiến dịch Tinh Dầu 50/50",
        offer_id=offer["id"],
        daily_target=2,
    )
    _seed_trend_items(paths.db_file, ws_id, 3, prefix="inact")

    # Pause the offer AFTER campaign creation
    update_offer(paths.db_file, offer["id"], {"status": "paused"}, actor="test")

    writer = ConductorSuggestWriter(shot_id=shot_id)
    res = run_conductor_tick(paths, writer_provider=writer)
    assert res["offer_inactive"] == 1
    assert res["created"] == 2

    items = list_campaign_items(paths.db_file, camp["id"])
    assert len(items) == 2
    assert [i["kind"] for i in items] == ["growth", "growth"]
    assert len(writer.prompts) == 2
    assert all("<untrusted_offer>" not in p for p in writer.prompts)

    # Campaign offer_id and status remain untouched
    camp_row = query_one(paths.db_file, "SELECT offer_id, status FROM campaigns WHERE id = ?", (camp["id"],))
    assert camp_row is not None
    assert int(camp_row["offer_id"]) == offer["id"]
    assert camp_row["status"] == "active"


def test_campaign_minimum_budget_validation_prevents_stalled_campaigns(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_min_budget", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Ngưỡng Ngân Sách", niche="Đồ gia dụng")

    with TestClient(app) as client:
        # muse_tasks_per_day < 4 -> 400
        bad_muse = client.post(
            "/api/v1/campaigns",
            json={
                "workspace_id": ws_id,
                "name": "Muse quá nhỏ",
                "budgets": {"muse_tasks_per_day": 3},
            },
        )
        assert bad_muse.status_code == 400
        assert "từ 4 trở lên" in bad_muse.json()["detail"]

        # renders_per_day < 1 -> 400
        bad_render = client.post(
            "/api/v1/campaigns",
            json={
                "workspace_id": ws_id,
                "name": "Render bằng 0",
                "budgets": {"renders_per_day": 0},
            },
        )
        assert bad_render.status_code == 400
        assert "từ 1 trở lên" in bad_render.json()["detail"]

        # Exact minimum floor (4 and 1) -> 201
        ok_min = client.post(
            "/api/v1/campaigns",
            json={
                "workspace_id": ws_id,
                "name": "Ngưỡng tối thiểu hợp lệ",
                "budgets": {"muse_tasks_per_day": 4, "renders_per_day": 1},
            },
        )
        assert ok_min.status_code == 201
        camp = ok_min.json()["campaign"]
        cid = camp["id"]
        assert camp["budgets"] == {"muse_tasks_per_day": 4, "renders_per_day": 1}

        # PATCH with invalid budget -> 400 and previous budgets remain intact
        bad_patch = client.patch(
            f"/api/v1/campaigns/{cid}",
            json={"budgets": {"muse_tasks_per_day": 0}},
        )
        assert bad_patch.status_code == 400
        assert "từ 4 trở lên" in bad_patch.json()["detail"]

        after = client.get(f"/api/v1/campaigns/{cid}").json()["campaign"]
        assert after["budgets"] == {"muse_tasks_per_day": 4, "renders_per_day": 1}
