"""Real SQLite + FFmpeg tests for P4 real-machine fixes round 1 (R2, R3, R4; no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.pipeline.styles import get_style_preset
from videocreator.redo import redo_video
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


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
