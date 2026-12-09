"""Real SQLite + FastAPI TestClient + FFmpeg + Chrome GPU tests for Papercraft P3 auto paper beats (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.approval_queue import list_pending_approval_videos
from videocreator.channels import update_channel_profile
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.job_handlers import register_job_handlers
from videocreator.jobs import JobRegistry, enqueue_job, get_job
from videocreator.papercraft.engine import WORLDS, probe_papercraft_gpu
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND
from videocreator.papercraft.planning import (
    MAX_PAPERCRAFT_BEATS,
    PAPERCRAFT_CLIP_S,
    channel_papercraft_worlds,
    normalize_papercraft_beats,
    papercraft_prompt_block,
)
from videocreator.papercraft.store import (
    create_papercraft_render,
    import_papercraft_clip,
    mark_papercraft_render,
)
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.assembly import render_text_card_shot
from videocreator.pipeline.asset_resolver import (
    RESOLVE_ASSETS_JOB_KIND,
    list_stale_papercraft_render_ids,
    list_suggestion_asset_requests,
    on_papercraft_render_finished,
    plan_missing_beats,
    reconcile_stale_papercraft_requests,
    request_assets,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.trends.suggest import SuggestionsBatchSchema, make_suggestions
from videocreator.trends.suggestion_actions import accept_suggestion
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _synthesize_vertical_mp4(dest: Path, *, duration_s: float = 8.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=#d8c39e:s=1080x1920:r=30:d={duration_s}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            str(dest),
        ]
    )
    return dest


class _PapercraftSuggestionWriter:
    """Deterministic in-process writer capturing prompts and returning paper beats for D4/D5 verification."""

    name = "claude_api"
    route_kind = "api"

    def __init__(self, *, trend_item_id: int = 1) -> None:
        self.trend_item_id = trend_item_id
        self.prompts: list[str] = []

    def generate_json(
        self, prompt: str, schema: type[SuggestionsBatchSchema]
    ) -> SuggestionsBatchSchema:
        self.prompts.append(prompt)
        return schema.model_validate(
            {
                "suggestions": [
                    {
                        "trend_item_id": self.trend_item_id,
                        "text": "Gợi ý trang sức bạc kết hợp cảnh phố đèn lồng bằng giấy",
                        "formula_name": "hook-atmosphere-payoff",
                        "angle": "benefit",
                        "recommended_shot_ids": [],
                        "beat_shot_map": [],
                        "beats": [
                            {
                                "role": "hook",
                                "duration_s": 3.0,
                                "visual_source": "papercraft",
                                "description": "Cảnh mở đầu lồng đèn (sẽ bị D5 chuyển sang ai_broll vì ở nhịp 0)",
                                "shot_id": None,
                                "product_visible": False,
                                "papercraft_world": "lantern_street",
                                "papercraft_preset": "glide",
                                "papercraft_mood": "night",
                            },
                            {
                                "role": "demo",
                                "duration_s": 4.0,
                                "visual_source": "product_motion",
                                "description": "Cận cảnh lắc tay bạc lấp lánh",
                                "shot_id": None,
                                "product_visible": True,
                            },
                            {
                                "role": "setup",
                                "duration_s": 3.5,
                                "visual_source": "papercraft",
                                "description": "Chuyển cảnh phố đèn lồng đêm",
                                "shot_id": 999,
                                "product_visible": True,
                                "papercraft_world": "lantern_street",
                                "papercraft_preset": "glide",
                                "papercraft_mood": "night",
                            },
                            {
                                "role": "cta",
                                "duration_s": 2.5,
                                "visual_source": "text_card",
                                "description": "Thẻ chữ kết video",
                                "shot_id": None,
                                "product_visible": False,
                            },
                            {
                                "role": "payoff",
                                "duration_s": 3.5,
                                "visual_source": "papercraft",
                                "description": "Thế giới làng quê không nằm trong danh sách kênh",
                                "shot_id": None,
                                "product_visible": False,
                                "papercraft_world": "countryside",
                                "papercraft_preset": "rise",
                                "papercraft_mood": "day",
                            },
                        ],
                        "missing_shots": "",
                    }
                ]
            }
        )


def test_channel_profile_papercraft_worlds_api_validation(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "app_data", start_worker=False)
    paths: AppPaths = app.state.paths

    strict_ws = 1  # Default workspace #1 is strict_footage
    hybrid_ws = create_workspace(
        paths.db_file, name="Hybrid Kênh 2", content_policy="hybrid_remix"
    )
    full_ai_ws = create_workspace(
        paths.db_file, name="Full AI Kênh 3", content_policy="full_ai"
    )

    with TestClient(app) as client:
        # 1. full_ai channel saves and reads back papercraft_worlds preserving user order (deduplicated)
        chosen_order = [
            "lantern_street",
            "silver_night_garden",
            "gift_shop",
            "lantern_street",
            "vanity_corner",
        ]
        expected_order = [
            "lantern_street",
            "silver_night_garden",
            "gift_shop",
            "vanity_corner",
        ]
        put_ok = client.put(
            f"/api/v1/workspaces/{full_ai_ws}/channel-profile",
            json={"papercraft_worlds": chosen_order},
        )
        assert put_ok.status_code == 200, put_ok.text
        assert put_ok.json()["profile"]["papercraft_worlds"] == expected_order

        get_ok = client.get(f"/api/v1/workspaces/{full_ai_ws}/channel-profile")
        assert get_ok.status_code == 200
        assert get_ok.json()["profile"]["papercraft_worlds"] == expected_order

        # 2. Unknown world ID -> 400 listing all valid world IDs
        put_unknown = client.put(
            f"/api/v1/workspaces/{full_ai_ws}/channel-profile",
            json={"papercraft_worlds": ["lantern_street", " Atlantis_paper "]},
        )
        assert put_unknown.status_code == 400
        detail_unknown = put_unknown.json()["detail"]
        for valid_wid in WORLDS:
            assert valid_wid in detail_unknown

        # 3. strict_footage and hybrid_remix channels saving non-empty list -> 400
        for non_full_ws in (strict_ws, hybrid_ws):
            resp_bad = client.put(
                f"/api/v1/workspaces/{non_full_ws}/channel-profile",
                json={"papercraft_worlds": ["lantern_street"]},
            )
            assert resp_bad.status_code == 400
            assert "Full AI" in resp_bad.json()["detail"]

        # 4. Saving [] always succeeds on every content_policy
        for any_ws in (strict_ws, hybrid_ws, full_ai_ws):
            resp_empty = client.put(
                f"/api/v1/workspaces/{any_ws}/channel-profile",
                json={"papercraft_worlds": []},
            )
            assert resp_empty.status_code == 200, resp_empty.text
            assert resp_empty.json()["profile"]["papercraft_worlds"] == []


def test_normalize_papercraft_beats_all_d5_cases() -> None:
    assert PAPERCRAFT_CLIP_S == 8
    assert MAX_PAPERCRAFT_BEATS == 2

    allowed = ["countryside", "lantern_street", "vanity_corner"]
    raw_beats: list[dict[str, Any]] = [
        # Index 0: papercraft forbidden at opening beat -> downgraded to ai_broll
        {
            "role": "hook",
            "duration_s": 3.0,
            "visual_source": "papercraft",
            "description": "Mở đầu đèn lồng",
            "shot_id": 12,
            "product_visible": True,
            "papercraft_world": "lantern_street",
            "papercraft_preset": "glide",
            "papercraft_mood": "night",
        },
        # Index 1: regular footage beat with stray papercraft_* fields -> stripped
        {
            "role": "demo",
            "duration_s": 4.0,
            "visual_source": "footage",
            "description": "Cảnh quay thật",
            "shot_id": 5,
            "product_visible": True,
            "papercraft_world": "lantern_street",
            "papercraft_preset": "rise",
            "papercraft_mood": "day",
        },
        # Index 2: valid world with glide, invalid preset & invalid mood -> glide + day, product_visible=False, shot_id=None
        {
            "role": "setup",
            "duration_s": 3.5,
            "visual_source": "papercraft",
            "description": "Phố cổ giấy",
            "shot_id": 88,
            "product_visible": True,
            "papercraft_world": "lantern_street",
            "papercraft_preset": "orbit_invalid",
            "papercraft_mood": "golden",
        },
        # Index 3: valid world WITHOUT glide ('countryside'), invalid preset -> first preset ('rise')
        {
            "role": "reveal",
            "duration_s": 4.0,
            "visual_source": "papercraft",
            "description": "Làng quê giấy",
            "shot_id": None,
            "product_visible": False,
            "papercraft_world": "countryside",
            "papercraft_preset": "glide",
            "papercraft_mood": "dusk",
        },
        # Index 4: 3rd papercraft beat (exceeds MAX_PAPERCRAFT_BEATS = 2) -> downgraded to ai_broll
        {
            "role": "payoff",
            "duration_s": 3.5,
            "visual_source": "papercraft",
            "description": "Bàn trang điểm thứ 3",
            "shot_id": None,
            "product_visible": False,
            "papercraft_world": "vanity_corner",
            "papercraft_preset": "glide",
            "papercraft_mood": "night",
        },
        # Index 5: disallowed world -> downgraded to ai_broll
        {
            "role": "cta",
            "duration_s": 3.0,
            "visual_source": "papercraft",
            "description": "Tiệm quà không bật",
            "shot_id": None,
            "product_visible": False,
            "papercraft_world": "gift_shop",
            "papercraft_preset": "rise",
            "papercraft_mood": "day",
        },
    ]

    norm = normalize_papercraft_beats(raw_beats, allowed)
    assert len(norm) == 6

    # Beat 0 -> ai_broll, description preserved, papercraft_* stripped
    assert norm[0]["visual_source"] == "ai_broll"
    assert norm[0]["description"] == "Mở đầu đèn lồng"
    assert "papercraft_world" not in norm[0]
    assert "papercraft_preset" not in norm[0]
    assert "papercraft_mood" not in norm[0]

    # Beat 1 -> footage unchanged, stray papercraft_* stripped
    assert norm[1]["visual_source"] == "footage"
    assert norm[1]["shot_id"] == 5
    assert "papercraft_world" not in norm[1]

    # Beat 2 -> kept #1: lantern_street defaults invalid preset->'glide', invalid mood 'golden'->'day'
    assert norm[2]["visual_source"] == "papercraft"
    assert norm[2]["papercraft_world"] == "lantern_street"
    assert norm[2]["papercraft_preset"] == "glide"
    assert norm[2]["papercraft_mood"] == "day"
    assert norm[2]["product_visible"] is False
    assert norm[2]["shot_id"] is None

    # Beat 3 -> kept #2: countryside has no 'glide', falls back to first preset 'rise', keeps valid 'dusk'
    assert norm[3]["visual_source"] == "papercraft"
    assert norm[3]["papercraft_world"] == "countryside"
    assert norm[3]["papercraft_preset"] == "rise"
    assert norm[3]["papercraft_mood"] == "dusk"
    assert norm[3]["product_visible"] is False
    assert norm[3]["shot_id"] is None

    # Beat 4 & Beat 5 -> downgraded to ai_broll
    for downgraded_idx in (4, 5):
        assert norm[downgraded_idx]["visual_source"] == "ai_broll"
        assert "papercraft_world" not in norm[downgraded_idx]
        assert "papercraft_preset" not in norm[downgraded_idx]
        assert "papercraft_mood" not in norm[downgraded_idx]

    # Empty allowed_worlds downgrades every papercraft beat
    all_off = normalize_papercraft_beats(raw_beats, [])
    assert all(b["visual_source"] != "papercraft" for b in all_off)


def test_papercraft_prompt_block_respects_channel_policy_and_selection(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "prompt_block_p3")
    migrate(paths.db_file)

    strict_ws = 1
    full_ws_on = create_workspace(
        paths.db_file, name="Trang sức bạc Full AI", content_policy="full_ai"
    )
    full_ws_off = create_workspace(
        paths.db_file, name="Kênh Full AI tắt giấy", content_policy="full_ai"
    )

    assert channel_papercraft_worlds(paths.db_file, strict_ws) == []
    assert papercraft_prompt_block(paths.db_file, strict_ws) == ""
    assert papercraft_prompt_block(paths.db_file, full_ws_off) == ""

    selected = ["silver_night_garden", "lantern_street"]
    update_channel_profile(
        paths.db_file, full_ws_on, {"papercraft_worlds": selected}, actor="test"
    )

    block = papercraft_prompt_block(paths.db_file, full_ws_on)
    assert block != ""
    assert "silver_night_garden" in block
    assert WORLDS["silver_night_garden"]["label"] in block
    assert "lantern_street" in block
    assert WORLDS["lantern_street"]["label"] in block
    for unselected in ("countryside", "gift_shop", "vanity_corner"):
        assert unselected not in block


def test_make_suggestions_injects_papercraft_block_and_normalizes_beats(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "suggest_p3")
    migrate(paths.db_file)

    full_ws_on = create_workspace(
        paths.db_file, name="Trang sức bạc Full AI", content_policy="full_ai"
    )
    full_ws_off = create_workspace(
        paths.db_file, name="Kênh Full AI tắt giấy", content_policy="full_ai"
    )

    update_channel_profile(
        paths.db_file,
        full_ws_on,
        {"papercraft_worlds": ["silver_night_garden", "lantern_street"]},
        actor="test",
    )

    analysis_payload = json.dumps(
        {
            "hook": "Cận cảnh chế tác bạc thủ công",
            "analysis_mode": "video",
            "reference_duration_s": 16.0,
        },
        ensure_ascii=False,
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (
                id, workspace_id, source, external_id, url, author,
                caption, published_at, score, analysis_json, analysis_status
            )
            VALUES
                (1, ?, 'tiktok', 'tt_p3_on', 'https://tiktok.com/@a/video/1', 'a',
                 'Nhẫn bạc', '2026-12-08T00:00:00Z', 90.0, ?, 'done'),
                (2, ?, 'tiktok', 'tt_p3_off', 'https://tiktok.com/@b/video/2', 'b',
                 'Nhẫn bạc 2', '2026-12-08T00:00:00Z', 85.0, ?, 'done')
            """,
            (full_ws_on, analysis_payload, full_ws_off, analysis_payload),
        )

    writer_on = _PapercraftSuggestionWriter()
    created_on = make_suggestions(
        paths,
        writer_provider=writer_on,
        workspace_id=full_ws_on,
        content_kind="growth",
        notify=False,
        auto_produce=False,
    )
    assert len(created_on) == 1
    assert len(writer_on.prompts) == 1
    assert "visual_source='papercraft'" in writer_on.prompts[0]
    assert "lantern_street" in writer_on.prompts[0]
    assert "countryside" not in writer_on.prompts[0]

    sug_row = query_one(
        paths.db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (created_on[0],)
    )
    assert sug_row is not None
    saved_formula = json.loads(str(sug_row["formula_json"]))
    beats = saved_formula["beats"]
    assert len(beats) == 5

    # Beat 0 (was papercraft at index 0) -> downgraded to ai_broll
    assert beats[0]["visual_source"] == "ai_broll"
    assert "papercraft_world" not in beats[0]

    # Beat 2 (lantern_street) -> preserved, product_visible forced False, shot_id forced None
    assert beats[2]["visual_source"] == "papercraft"
    assert beats[2]["papercraft_world"] == "lantern_street"
    assert beats[2]["papercraft_preset"] == "glide"
    assert beats[2]["papercraft_mood"] == "night"
    assert beats[2]["product_visible"] is False
    assert beats[2]["shot_id"] is None

    # Beat 4 (countryside not enabled on channel) -> downgraded to ai_broll
    assert beats[4]["visual_source"] == "ai_broll"
    assert "papercraft_world" not in beats[4]

    # Channel with papercraft disabled: prompt has NO papercraft block
    writer_off = _PapercraftSuggestionWriter(trend_item_id=2)
    created_off = make_suggestions(
        paths,
        writer_provider=writer_off,
        workspace_id=full_ws_off,
        content_kind="growth",
        notify=False,
        auto_produce=False,
    )
    assert len(created_off) == 1
    assert "visual_source='papercraft'" not in writer_off.prompts[0]
    sug_off = query_one(
        paths.db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (created_off[0],)
    )
    assert sug_off is not None
    beats_off = json.loads(str(sug_off["formula_json"]))["beats"]
    assert all(b["visual_source"] != "papercraft" for b in beats_off)


def test_approval_queue_excludes_papercraft_from_ai_broll_flag(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "approval_p3")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Full AI Approval", content_policy="full_ai"
    )

    sample_mp4 = _synthesize_vertical_mp4(tmp_path / "paper_src.mp4", duration_s=8.0)
    render_row = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="lantern_street",
        preset="glide",
        mood="night",
        duration_s=8.0,
    )
    _paper_asset_id, paper_shot_id = import_papercraft_clip(
        paths,
        render_row,
        sample_mp4,
        gpu_renderer="ANGLE D3D11",
        render_s=42.0,
    )
    tc_shot_id = render_text_card_shot(paths, ws_id, "9:16", seed=77)

    # Also insert a genuine AI B-roll shot (from Muse)
    with get_conn(paths.db_file) as conn:
        ai_asset_id = int(
            conn.execute(
                """
                INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)
                VALUES (?, 'broll', 'assets/muse_ai.mp4', 5.0, '{"source": "muse"}')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        ai_shot_id = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, asset_id, idx, start_s, end_s, description, tags_json, has_product, product_ids_json, quality)
                VALUES (NULL, ?, 0, 0.0, 5.0, 'Cảnh AI Muse', '["ai_broll"]', 0, '[]', 4)
                """,
                (ai_asset_id,),
            ).lastrowid
            or 0
        )

        paper_plan = json.dumps(
            {
                "title": "Video chỉ có cảnh giấy và thẻ chữ",
                "formula": "paper-only",
                "shots": [
                    {"shot_id": tc_shot_id, "start_s": 0.0, "duration_s": 2.5},
                    {"shot_id": paper_shot_id, "start_s": 0.0, "duration_s": 4.5},
                ],
            },
            ensure_ascii=False,
        )
        ai_plan = json.dumps(
            {
                "title": "Video có cảnh AI B-roll",
                "formula": "ai-mix",
                "shots": [
                    {"shot_id": paper_shot_id, "start_s": 0.0, "duration_s": 3.5},
                    {"shot_id": ai_shot_id, "start_s": 0.0, "duration_s": 3.5},
                ],
            },
            ensure_ascii=False,
        )
        paper_vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, plan_json, captions_json)
                VALUES (?, 'pending_approval', ?, '{}')
                """,
                (ws_id, paper_plan),
            ).lastrowid
            or 0
        )
        ai_vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, plan_json, captions_json)
                VALUES (?, 'pending_approval', ?, '{}')
                """,
                (ws_id, ai_plan),
            ).lastrowid
            or 0
        )

    pending = {
        int(v["id"]): v
        for v in list_pending_approval_videos(paths.db_file, workspace_id=ws_id)
    }
    assert pending[paper_vid]["has_ai_broll"] is False
    assert pending[paper_vid]["has_stock_broll"] is False
    assert pending[ai_vid]["has_ai_broll"] is True
    assert pending[ai_vid]["has_stock_broll"] is False


def _insert_suggestion_with_beats(
    db_file: Path,
    *,
    workspace_id: int,
    beats: list[dict[str, Any]],
    status: str = "sent",
    text: str = "Ý tưởng thử nghiệm cảnh giấy tự dựng",
) -> int:
    formula = {
        "formula": "hook-paper-cta",
        "content_kind": "growth",
        "recommended_shot_ids": [],
        "beat_shot_map": [],
        "beats": beats,
    }
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
            VALUES (?, ?, ?, ?, 'growth')
            """,
            (workspace_id, text, json.dumps(formula, ensure_ascii=False), status),
        )
        return int(cur.lastrowid or 0)


def test_request_assets_reuses_existing_papercraft_clip_and_enqueues_plan(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "reuse_p3")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Bạc Dùng Lại Giấy", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street", "silver_night_garden"]},
        actor="test",
    )

    sample_mp4 = _synthesize_vertical_mp4(tmp_path / "reuse_paper.mp4", duration_s=8.0)
    existing_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="lantern_street",
        preset="glide",
        mood="night",
        duration_s=8.0,
    )
    _asset_id, existing_shot_id = import_papercraft_clip(
        paths,
        existing_render,
        sample_mp4,
        gpu_renderer="ANGLE D3D11",
        render_s=45.0,
    )

    sug_id = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Thẻ chữ mở đầu",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Phố đèn lồng đêm bằng giấy",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )

    created_generating = request_assets(paths, sug_id, auto_render=True, actor="test")
    assert created_generating == 0

    reqs = list_suggestion_asset_requests(paths.db_file, sug_id)
    assert len(reqs) == 2
    paper_req = reqs[1]
    assert paper_req["status"] == "ready"
    assert paper_req["shot_id"] == existing_shot_id
    assert paper_req["papercraft_render_id"] == int(existing_render["id"])
    assert paper_req["product_id"] is None
    assert paper_req["prompt"] == (
        "Cảnh giấy: Phố đèn lồng — Camera lướt chậm qua cảnh, đêm, đèn lồng sáng"
    )

    renders = query_all(paths.db_file, "SELECT id FROM papercraft_renders")
    assert len(renders) == 1
    paper_jobs = query_all(
        paths.db_file, "SELECT id FROM jobs WHERE kind = ?", (PAPERCRAFT_JOB_KIND,)
    )
    assert paper_jobs == []

    plan_job = query_one(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sug_id,),
    )
    assert plan_job is not None
    assert plan_job["status"] == "queued"

    audit = query_one(
        paths.db_file,
        "SELECT detail FROM audit_log WHERE action = 'asset_resolver.papercraft_reused' AND object_id = ?",
        (paper_req["id"],),
    )
    assert audit is not None


def test_request_assets_attaches_to_active_render_and_hook_handles_success_and_failure(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "attach_p3")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Bạc Gắn Lượt Đang Chạy", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street", "gift_shop"]},
        actor="test",
    )

    # Case A: Queued render + queued job -> attaches without creating a new render; succeeds -> ready + plan
    queued_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="lantern_street",
        preset="rise",
        mood="dusk",
        duration_s=8.0,
    )
    queued_rid = int(queued_render["id"])
    enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=queued_rid,
        workspace_id=ws_id,
        dedupe_active=True,
    )

    sug_ok = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Mở đầu thẻ chữ",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Phố đèn lồng hoàng hôn",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "rise",
                "papercraft_mood": "dusk",
            },
        ],
    )
    created_ok = request_assets(paths, sug_ok, auto_render=False, actor="test")
    assert created_ok == 1

    # No duplicate render or job was created
    assert len(query_all(paths.db_file, "SELECT id FROM papercraft_renders")) == 1
    assert (
        len(
            query_all(
                paths.db_file,
                "SELECT id FROM jobs WHERE kind = ?",
                (PAPERCRAFT_JOB_KIND,),
            )
        )
        == 1
    )
    reqs_before = list_suggestion_asset_requests(paths.db_file, sug_ok)
    assert reqs_before[1]["status"] == "generating"
    assert reqs_before[1]["papercraft_render_id"] == queued_rid
    assert (
        query_one(
            paths.db_file,
            "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = ?",
            (-sug_ok,),
        )
        is None
    )

    # Mark render succeeded with real shot, then call finish hook
    sample_mp4 = _synthesize_vertical_mp4(tmp_path / "attached_ok.mp4", duration_s=8.0)
    _a_id, new_shot_id = import_papercraft_clip(
        paths,
        queued_render,
        sample_mp4,
        gpu_renderer="ANGLE D3D11",
        render_s=50.2,
    )
    on_papercraft_render_finished(paths, queued_rid)

    reqs_after = list_suggestion_asset_requests(paths.db_file, sug_ok)
    assert reqs_after[1]["status"] == "ready"
    assert reqs_after[1]["shot_id"] == new_shot_id
    plan_ok = query_one(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sug_ok,),
    )
    assert plan_ok is not None
    assert plan_ok["status"] == "queued"

    # Case B: Failure path -> render failed -> request becomes failed, plan job STILL enqueued with remaining beats
    failing_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="gift_shop",
        preset="glide",
        mood="day",
        duration_s=8.0,
    )
    failing_rid = int(failing_render["id"])
    enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=failing_rid,
        workspace_id=ws_id,
        dedupe_active=True,
    )
    sug_fail = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Mở đầu còn dùng được",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "payoff",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Tiệm quà ban ngày",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "gift_shop",
                "papercraft_preset": "glide",
                "papercraft_mood": "day",
            },
        ],
    )
    assert request_assets(paths, sug_fail, actor="test") == 1
    mark_papercraft_render(
        paths.db_file,
        failing_rid,
        status="failed",
        error="WebGL context crashed during capture",
    )
    on_papercraft_render_finished(paths, failing_rid)

    reqs_fail = list_suggestion_asset_requests(paths.db_file, sug_fail)
    assert reqs_fail[0]["status"] == "ready"
    assert reqs_fail[1]["status"] == "failed"
    assert "WebGL context crashed" in str(reqs_fail[1]["error"] or "")
    plan_fail = query_one(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sug_fail,),
    )
    assert plan_fail is not None
    assert plan_fail["status"] == "queued"


def test_reconcile_stale_papercraft_requests_marks_orphaned_render_failed(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "reconcile_p3")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Đối Soát Khởi Động", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street", "vanity_corner"]},
        actor="test",
    )

    # Orphaned render: status='running' in papercraft_renders, but its job exhausted retries and is 'failed'
    orphan_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="lantern_street",
        preset="glide",
        mood="day",
        duration_s=8.0,
    )
    orphan_rid = int(orphan_render["id"])
    orphan_jid = enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=orphan_rid,
        workspace_id=ws_id,
    )

    # Healthy render: status='running' and job is still 'running' (must NOT be considered stale)
    healthy_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="vanity_corner",
        preset="glide",
        mood="night",
        duration_s=8.0,
    )
    healthy_rid = int(healthy_render["id"])
    healthy_jid = enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=healthy_rid,
        workspace_id=ws_id,
    )

    sug_orphan = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Thẻ chữ mở đầu",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Phố đèn lồng ban ngày",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "day",
            },
        ],
    )
    sug_healthy = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Thẻ chữ 2",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Bàn trang điểm đêm",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "vanity_corner",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )
    assert request_assets(paths, sug_orphan, actor="test") == 1
    assert request_assets(paths, sug_healthy, actor="test") == 1

    mark_papercraft_render(paths.db_file, orphan_rid, status="running")
    mark_papercraft_render(paths.db_file, healthy_rid, status="running")
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE jobs SET status = 'failed' WHERE id = ?", (orphan_jid,))
        conn.execute("UPDATE jobs SET status = 'running' WHERE id = ?", (healthy_jid,))

    stale_ids = list_stale_papercraft_render_ids(paths.db_file)
    assert stale_ids == [orphan_rid]

    done = reconcile_stale_papercraft_requests(paths, stale_ids)
    assert done == 1

    orphan_reqs = list_suggestion_asset_requests(paths.db_file, sug_orphan)
    assert orphan_reqs[1]["status"] == "failed"
    assert f"#{orphan_rid}" in str(orphan_reqs[1]["error"] or "")
    assert (
        query_one(
            paths.db_file,
            "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = ?",
            (-sug_orphan,),
        )
        is not None
    )

    healthy_reqs = list_suggestion_asset_requests(paths.db_file, sug_healthy)
    assert healthy_reqs[1]["status"] == "generating"


def test_plan_missing_beats_downgrades_papercraft_when_channel_disables_worlds(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "setting_changed_p3")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Đổi Thiết Lập Sau Lập Ý Tưởng", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street"]},
        actor="test",
    )

    sug_id = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Mở đầu",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Cảnh phố cổ giấy",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )

    before_off = plan_missing_beats(paths, sug_id)
    assert len(before_off) == 2
    assert before_off[1]["visual_source"] == "papercraft"
    assert before_off[1]["papercraft_world"] == "lantern_street"

    # Disable papercraft on the channel after the suggestion was created
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": []},
        actor="test",
    )

    after_off = plan_missing_beats(paths, sug_id)
    assert len(after_off) == 2
    assert after_off[1]["visual_source"] == "ai_broll"
    assert "papercraft_world" not in after_off[1]


def test_accept_suggestion_uses_asset_resolver_for_papercraft_and_text_card_when_muse_disabled(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "accept_no_muse_p3")
    migrate(paths.db_file)

    cfg = load_settings(paths.config_file)
    cfg.muse_gateway.enabled = False
    save_settings(paths.config_file, cfg)

    gpu = probe_papercraft_gpu()
    assert gpu["available"] is True, f"Expected GPU available on test host, got: {gpu}"

    ws_id = create_workspace(
        paths.db_file, name="Kênh Không Muse Có GPU", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street"]},
        actor="test",
    )

    sug_paper_only = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Thẻ chữ mở đầu",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Phố đèn lồng",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )
    jid = accept_suggestion(paths, sug_paper_only, auto_render=True, workspace_id=ws_id)
    assert jid is not None
    job_row = get_job(paths.db_file, jid)
    assert job_row is not None
    assert job_row["kind"] == RESOLVE_ASSETS_JOB_KIND

    # Converse: when a Muse beat (ai_broll) is also missing and Muse is disabled, keep non-resolver path
    sug_needs_muse = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 3.0,
                "visual_source": "ai_broll",
                "description": "Cảnh AI cần Muse",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.0,
                "visual_source": "papercraft",
                "description": "Phố đèn lồng",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )
    jid_fallback = accept_suggestion(
        paths, sug_needs_muse, auto_render=False, workspace_id=ws_id
    )
    assert jid_fallback is not None
    job_fallback = get_job(paths.db_file, jid_fallback)
    assert job_fallback is not None
    assert job_fallback["kind"] == "plan"


@pytest.mark.slow
def test_end_to_end_papercraft_auto_beat_real_gpu_render_via_job_handlers(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "e2e_slow_p3")
    migrate(paths.db_file)

    gpu = probe_papercraft_gpu(refresh=True)
    assert gpu["available"] is True, f"Chrome GPU unavailable for slow E2E test: {gpu}"

    ws_id = create_workspace(
        paths.db_file, name="Kênh E2E Cảnh Giấy Thật", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street"]},
        actor="test",
    )

    sug_id = _insert_suggestion_with_beats(
        paths.db_file,
        workspace_id=ws_id,
        beats=[
            {
                "role": "hook",
                "duration_s": 2.5,
                "visual_source": "text_card",
                "description": "Mở đầu thẻ chữ trang sức bạc",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "setup",
                "duration_s": 4.5,
                "visual_source": "papercraft",
                "description": "Chuyển cảnh phố đèn lồng đêm bằng giấy",
                "shot_id": None,
                "product_visible": False,
                "papercraft_world": "lantern_street",
                "papercraft_preset": "glide",
                "papercraft_mood": "night",
            },
        ],
    )

    created = request_assets(paths, sug_id, auto_render=True, actor="test")
    assert created == 1

    reqs_initial = list_suggestion_asset_requests(paths.db_file, sug_id)
    assert len(reqs_initial) == 2
    assert reqs_initial[0]["status"] == "ready"
    assert reqs_initial[1]["status"] == "generating"
    render_id = reqs_initial[1]["papercraft_render_id"]
    assert render_id is not None

    paper_job = query_one(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = ? AND ref_id = ?",
        (PAPERCRAFT_JOB_KIND, render_id),
    )
    assert paper_job is not None
    assert paper_job["status"] == "queued"

    # Execute through the exact handler registered in job_handlers.py
    reg = JobRegistry()
    register_job_handlers(reg, paths)
    handler = reg.get(PAPERCRAFT_JOB_KIND)
    assert handler is not None
    summary = handler(render_id)
    assert f"papercraft #{render_id}:" in str(summary)

    reqs_final = list_suggestion_asset_requests(paths.db_file, sug_id)
    assert reqs_final[1]["status"] == "ready"
    final_shot_id = reqs_final[1]["shot_id"]
    assert final_shot_id is not None

    shot_row = query_one(
        paths.db_file,
        """
        SELECT s.id, s.has_product, a.path AS asset_path
        FROM shots s
        JOIN assets a ON s.asset_id = a.id
        WHERE s.id = ?
        """,
        (final_shot_id,),
    )
    assert shot_row is not None
    assert int(shot_row["has_product"]) == 0
    assert (paths.media_dir / str(shot_row["asset_path"])).is_file()

    plan_job = query_one(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sug_id,),
    )
    assert plan_job is not None
    assert plan_job["status"] == "queued"
