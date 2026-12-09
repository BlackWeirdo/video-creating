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
from videocreator.db import get_conn, migrate, query_one
from videocreator.papercraft.engine import WORLDS
from videocreator.papercraft.planning import (
    MAX_PAPERCRAFT_BEATS,
    PAPERCRAFT_CLIP_S,
    channel_papercraft_worlds,
    normalize_papercraft_beats,
    papercraft_prompt_block,
)
from videocreator.papercraft.store import create_papercraft_render, import_papercraft_clip
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.assembly import render_text_card_shot
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.trends.suggest import SuggestionsBatchSchema, make_suggestions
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
