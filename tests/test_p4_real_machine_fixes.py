"""Real SQLite + FFmpeg tests for P4 real-machine fixes round 1 (R2, R3, R4; no mocks)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.pipeline.styles import get_style_preset
from videocreator.redo import redo_video
from videocreator.secrets_store import SecretsStore
from videocreator.studio.api_agent import can_start_studio_editor
from videocreator.studio.session import list_studio_sessions
from videocreator.trends.suggestion_actions import accept_suggestion
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLE_CLIP = Path(__file__).resolve().parent / "samples" / "clip1_6s.mp4"


def _seed_channel_video_for_redo(paths) -> tuple[int, int, int]:
    ws_id = int(create_workspace(paths.db_file, name="Kênh Làm Lại Riêng", niche="Gia dụng"))
    assert ws_id != 1
    preset = get_style_preset(paths.db_file, "neon_glow")
    assert preset is not None and preset["id"] != "tiktok_karaoke"

    with get_conn(paths.db_file) as conn:
        sug_id = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status)
                VALUES (?, 'Ý tưởng kiểm tra redo', '{"formula":"hook-first"}', 'accepted')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, engine, status, plan_json, captions_json,
                    style_preset, aspect_ratio, target_lang, suggestion_id
                )
                VALUES (?, 'ffmpeg', 'pending_approval', ?, '{}', 'neon_glow', '1:1', 'en', ?)
                """,
                (ws_id, json.dumps({"title": "Gốc", "shots": []}), sug_id),
            ).lastrowid
            or 0
        )
    return ws_id, sug_id, vid


def test_redo_video_preserves_workspace_and_render_settings(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths
    ws_id, sug_id, vid = _seed_channel_video_for_redo(paths)

    new_vid = redo_video(paths.db_file, vid, by="ui")
    assert new_vid is not None

    new_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (new_vid,))
    assert new_row is not None
    assert int(new_row["workspace_id"]) == ws_id
    assert new_row["style_preset"] == "neon_glow"
    assert new_row["aspect_ratio"] == "1:1"
    assert new_row["target_lang"] == "en"
    assert int(new_row["suggestion_id"]) == sug_id
    assert int(new_row["supersedes_id"]) == vid
    assert int(new_row["redo_count"]) == 1
    assert int(new_row["auto_retry_count"]) == 0

    replan_job = query_one(
        paths.db_file,
        "SELECT * FROM jobs WHERE kind = 'replan' AND ref_id = ?",
        (new_vid,),
    )
    assert replan_job is not None


def test_redo_video_auto_retry_preserves_workspace_and_render_settings(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths
    ws_id, sug_id, vid = _seed_channel_video_for_redo(paths)

    new_vid = redo_video(paths.db_file, vid, by="auto_quality", is_auto_retry=True)
    assert new_vid is not None

    new_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (new_vid,))
    assert new_row is not None
    assert int(new_row["workspace_id"]) == ws_id
    assert new_row["style_preset"] == "neon_glow"
    assert new_row["aspect_ratio"] == "1:1"
    assert new_row["target_lang"] == "en"
    assert int(new_row["suggestion_id"]) == sug_id
    assert int(new_row["supersedes_id"]) == vid
    assert int(new_row["redo_count"]) == 0
    assert int(new_row["auto_retry_count"]) == 1

    replan_job = query_one(
        paths.db_file,
        "SELECT * FROM jobs WHERE kind = 'replan' AND ref_id = ?",
        (new_vid,),
    )
    assert replan_job is not None


def test_accept_suggestion_studio_mode_creates_session_in_suggestion_workspace(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    secrets = SecretsStore(paths.secrets_file)
    secrets.set("ANTHROPIC_API_KEY", "sk-ant-test-local-key")

    cfg = load_settings(paths.config_file)
    cfg.ai.policy.api_fallback = "auto"
    cfg.ai.routes.studio = ["claude_api"]
    cfg.trends.render_mode = "studio_preferred"
    save_settings(paths.config_file, cfg)

    ok_ed, which_prov = can_start_studio_editor(paths, cfg, secrets_store=secrets)
    assert ok_ed is True and which_prov == "claude_api"

    ws_id = int(
        create_workspace(
            paths.db_file,
            name="Kênh Studio Riêng",
            niche="Gốm sứ",
            content_policy="strict_footage",
        )
    )
    assert ws_id != 1

    rel_clip = "footage/studio_ws_clip.mp4"
    dest_clip = paths.media_dir / rel_clip
    dest_clip.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP, dest_clip)

    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status)
                VALUES (?, 'sha_studio_ws', ?, 6.0, 360, 640, 'ready')
                """,
                (ws_id, rel_clip),
            ).lastrowid
            or 0
        )
        sid = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 5.0, 'Cận cảnh gốm', 0, 8)",
                (fid,),
            ).lastrowid
            or 0
        )
        tid = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, author, caption, published_at, score, analysis_json)
                VALUES (?, 'tiktok', 'tt_studio_ws', 'https://tiktok.com/1', 'Maker', 'Gốm thủ công', '2026-11-28T00:00:00Z', 90.0, ?)
                """,
                (ws_id, json.dumps({"hook": "Mở đầu", "reference_duration_s": 10.0, "audio_mode": "voiceover"})),
            ).lastrowid
            or 0
        )
        sug_id = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status)
                VALUES (?, ?, 'Ý tưởng studio cho kênh riêng', ?, 'new')
                """,
                (ws_id, tid, json.dumps({"formula": "hook-first", "recommended_shot_ids": [sid]})),
            ).lastrowid
            or 0
        )

    job_id = accept_suggestion(
        paths,
        sug_id,
        count=1,
        auto_render=True,
        actor="conductor",
        render_mode="studio_preferred",
        workspace_id=ws_id,
    )
    assert job_id is not None

    sessions = query_all(paths.db_file, "SELECT * FROM studio_sessions")
    assert len(sessions) == 1
    assert int(sessions[0]["workspace_id"]) == ws_id

    vid_row = query_one(paths.db_file, "SELECT workspace_id, engine FROM videos WHERE id = ?", (int(sessions[0]["video_id"]),))
    assert vid_row is not None
    assert int(vid_row["workspace_id"]) == ws_id
    assert vid_row["engine"] == "studio"

    ws_sessions = list_studio_sessions(paths.db_file, workspace_id=ws_id)
    assert len(ws_sessions) == 1 and int(ws_sessions[0]["id"]) == int(sessions[0]["id"])
    assert list_studio_sessions(paths.db_file, workspace_id=1) == []

