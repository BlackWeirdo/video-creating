"""Real SQLite tests for the approved content stage and conductor slot assignment (no mocks)."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Type, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign, pause_campaign, update_campaign
from videocreator.config import load_settings, save_settings
from videocreator.db import DEFAULT_MIGRATIONS_DIR, get_conn, migrate, query_all, query_one
from videocreator.paths import get_paths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class _ForbidWriter(AIProvider):
    """Deterministic AIProvider asserting the writer is never invoked."""

    name = "forbid_writer"

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        raise AssertionError("writer must not be called")

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise AssertionError("vision must not be called")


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


def _seed_real_shot(paths, ws_id: int) -> int:
    rel = f"footage/u1_ws_{ws_id}.mp4"
    _make_sample_video(paths.media_dir / rel)
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, ?, 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_u1_{ws_id}", rel),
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


def test_migration_052_adds_approved_stage_and_keeps_rows(tmp_path: Path) -> None:
    migs_upto_51 = tmp_path / "migs_51"
    migs_upto_51.mkdir(parents=True, exist_ok=True)
    for sql_file in sorted(DEFAULT_MIGRATIONS_DIR.glob("*.sql")):
        num = int(sql_file.name.split("_", 1)[0])
        if num <= 51:
            shutil.copy2(sql_file, migs_upto_51 / sql_file.name)

    db_file = tmp_path / "app.db"
    assert migrate(db_file, migrations_dir=migs_upto_51) == 51

    ws_id = create_workspace(db_file, name="Kênh U1 Mig 052", content_policy="full_ai")
    camp = create_campaign(db_file, ws_id, name="Chiến dịch Mig 052")
    cid = int(camp["id"])

    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO content_items (
                id, campaign_id, workspace_id, kind, stage,
                suggestion_id, video_id, format_id, angle, attempts,
                next_action_at, error, created_at, updated_at,
                series_id, promotion_id, chosen_video_id, cross_promotion_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                101,
                cid,
                ws_id,
                "growth",
                "scheduled",
                501,
                601,
                701,
                "hook_curiosity",
                1,
                "2026-12-10T05:00:00Z",
                "warn-1",
                "2026-12-01T01:02:03Z",
                "2026-12-02T01:02:03Z",
                11,
                21,
                601,
                31,
            ),
        )
        conn.execute(
            """
            INSERT INTO content_items (
                id, campaign_id, workspace_id, kind, stage,
                suggestion_id, video_id, format_id, angle, attempts,
                next_action_at, error, created_at, updated_at,
                series_id, promotion_id, chosen_video_id, cross_promotion_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                102,
                cid,
                ws_id,
                "promo",
                "ready",
                502,
                602,
                702,
                "benefit_proof",
                2,
                "2026-12-10T06:00:00Z",
                "warn-2",
                "2026-12-03T01:02:03Z",
                "2026-12-04T01:02:03Z",
                12,
                22,
                602,
                32,
            ),
        )

    before_rows = query_all(db_file, "SELECT * FROM content_items ORDER BY id ASC")
    assert len(before_rows) == 2

    ver = migrate(db_file)
    assert ver >= 52

    after_rows = query_all(db_file, "SELECT * FROM content_items ORDER BY id ASC")
    assert after_rows == before_rows

    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id)
            VALUES (?, ?, 'growth', 'approved', 503)
            """,
            (cid, ws_id),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO content_items (campaign_id, workspace_id, kind, stage)
                VALUES (?, ?, 'growth', 'bogus')
                """,
                (cid, ws_id),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id)
                VALUES (?, ?, 'growth', 'approved', 501)
                """,
                (cid, ws_id),
            )
        idx_names = {
            str(r["name"])
            for r in conn.execute("PRAGMA index_list(content_items)").fetchall()
        }
        assert "idx_content_items_campaign_stage" in idx_names


def test_conductor_shows_approved_without_posts_and_schedules_once_account_exists(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    ws_id = create_workspace(paths.db_file, name="Kênh U1", content_policy="full_ai")
    _seed_real_shot(paths, ws_id)
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch U1")
    cid = int(camp["id"])

    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, caption_lang)
                VALUES (?, 'approved', 'vi')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        iid = int(
            conn.execute(
                """
                INSERT INTO content_items (campaign_id, workspace_id, kind, stage, video_id)
                VALUES (?, ?, 'growth', 'scheduled', ?)
                """,
                (cid, ws_id, vid),
            ).lastrowid
            or 0
        )

    fixed_now = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)
    forbid_writer = _ForbidWriter()

    # 1. Tick without any account: item moves to 'approved', 0 posts, auto_scheduled == 0
    stats1 = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=forbid_writer)
    assert stats1["created"] == 0
    item1 = query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid,))
    assert item1 is not None and item1["stage"] == "approved"
    assert query_all(paths.db_file, "SELECT id FROM posts") == []
    assert stats1["auto_scheduled"] == 0

    # 2. schedule.auto = False, add enabled 'vi' account in same workspace -> still 'approved', 0 posts
    cfg = load_settings(paths.config_file)
    cfg.schedule.auto = False
    save_settings(paths.config_file, cfg)

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO accounts (workspace_id, platform, external_id, name, lang, enabled, secret_key)
            VALUES (?, 'tiktok', 'tt_ext_u1', 'tt_u1', 'vi', 1, 'TIKTOK_TOKEN_U1')
            """,
            (ws_id,),
        )

    stats2 = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=forbid_writer)
    assert stats2["created"] == 0
    item2 = query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid,))
    assert item2 is not None and item2["stage"] == "approved"
    assert query_all(paths.db_file, "SELECT id FROM posts") == []
    assert stats2["auto_scheduled"] == 0

    # 3. schedule.auto = True, but campaign is paused -> still 'approved', 0 posts, auto_scheduled == 0
    cfg = load_settings(paths.config_file)
    cfg.schedule.auto = True
    save_settings(paths.config_file, cfg)
    pause_campaign(paths.db_file, cid)

    stats3 = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=forbid_writer)
    assert stats3["created"] == 0
    item3 = query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid,))
    assert item3 is not None and item3["stage"] == "approved"
    assert query_all(paths.db_file, "SELECT id FROM posts") == []
    assert stats3["auto_scheduled"] == 0

    # 4. Resume campaign to 'active' -> 1 scheduled post, video 'scheduled', item 'scheduled', auto_scheduled == 1
    update_campaign(paths.db_file, cid, {"status": "active"})
    stats4 = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=forbid_writer)
    assert stats4["created"] == 0
    posts4 = query_all(
        paths.db_file, "SELECT id, status, scheduled_at FROM posts WHERE video_id = ?", (vid,)
    )
    assert len(posts4) == 1
    assert posts4[0]["status"] == "scheduled"
    assert posts4[0]["scheduled_at"] is not None
    v4 = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vid,))
    assert v4 is not None and v4["status"] == "scheduled"
    item4 = query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid,))
    assert item4 is not None and item4["stage"] == "scheduled"
    assert stats4["auto_scheduled"] == 1

    # 5. Tick again -> idempotent (still 1 post, auto_scheduled == 0)
    stats5 = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=forbid_writer)
    assert stats5["created"] == 0
    posts5 = query_all(paths.db_file, "SELECT id FROM posts WHERE video_id = ?", (vid,))
    assert len(posts5) == 1
    assert stats5["auto_scheduled"] == 0
