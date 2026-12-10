"""Real SQLite + FastAPI TestClient tests for campaign hold reasons (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.campaigns import (
    campaign_hold_reason,
    create_campaign,
    get_campaign,
    pause_campaign,
    run_conductor_tick,
)
from videocreator.db import get_conn, migrate, query_all
from videocreator.paths import get_paths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.timeutil import utc_now_iso
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class _ForbidWriter(AIProvider):
    """Deterministic AIProvider asserting the writer is never invoked while a campaign is held."""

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
    rel = f"footage/u2_ws_{ws_id}.mp4"
    _make_sample_video(paths.media_dir / rel)
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, ?, 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_u2_{ws_id}", rel),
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


def test_hold_no_footage_until_a_shot_exists(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    # Default content_policy of create_workspace is 'strict_footage'
    ws_id = create_workspace(paths.db_file, name="Kênh U2 Strict")
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch U2 No Footage", daily_target=2)
    cid = int(camp["id"])

    hold = campaign_hold_reason(paths.db_file, camp)
    assert hold is not None
    assert hold[0] == "no_footage"

    stats = run_conductor_tick(paths, writer_provider=_ForbidWriter())
    assert stats["held_no_footage"] == 1
    assert stats["created"] == 0
    assert (
        query_all(paths.db_file, "SELECT id FROM content_items WHERE campaign_id = ?", (cid,))
        == []
    )

    with TestClient(app) as client:
        resp = client.get(f"/api/v1/campaigns?workspace_id={ws_id}")
        assert resp.status_code == 200
        camps = resp.json()["campaigns"]
        matched = next(c for c in camps if int(c["id"]) == cid)
        assert "Kho Footage" in str(matched.get("hold_reason") or "")

    _seed_real_shot(paths, ws_id)
    assert campaign_hold_reason(paths.db_file, camp) is None


def test_hold_backlog_message_follows_accounts_and_clears(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    ws_id = create_workspace(paths.db_file, name="Kênh U2 Backlog", content_policy="full_ai")
    _seed_real_shot(paths, ws_id)
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch U2 Backlog", daily_target=1)
    cid = int(camp["id"])

    fixed_now = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)
    yesterday_iso = utc_now_iso(fixed_now - timedelta(days=1))

    with get_conn(paths.db_file) as conn:
        v_ready = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, caption_lang) VALUES (?, 'pending_approval', 'vi')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        v_approved = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, caption_lang) VALUES (?, 'approved', 'vi')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        item_ready_id = int(
            conn.execute(
                """
                INSERT INTO content_items (campaign_id, workspace_id, kind, stage, video_id, created_at, updated_at)
                VALUES (?, ?, 'growth', 'ready', ?, ?, ?)
                """,
                (cid, ws_id, v_ready, yesterday_iso, yesterday_iso),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO content_items (campaign_id, workspace_id, kind, stage, video_id, created_at, updated_at)
            VALUES (?, ?, 'growth', 'approved', ?, ?, ?)
            """,
            (cid, ws_id, v_approved, yesterday_iso, yesterday_iso),
        )

    stats = run_conductor_tick(paths, now_dt=fixed_now, writer_provider=_ForbidWriter())
    assert stats["held_backlog"] == 1
    assert stats["created"] == 0

    c_no_acc = get_campaign(paths.db_file, cid)
    assert c_no_acc is not None
    assert "chưa nối tài khoản" in str(c_no_acc.get("hold_reason") or "")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO accounts (workspace_id, platform, external_id, name, lang, enabled, secret_key)
            VALUES (?, 'tiktok', 'tt_ext_u2', 'tt_u2', 'vi', 1, 'TIKTOK_TOKEN_U2')
            """,
            (ws_id,),
        )

    c_with_acc = get_campaign(paths.db_file, cid)
    assert c_with_acc is not None
    assert "Duyệt hoặc từ chối bớt" in str(c_with_acc.get("hold_reason") or "")

    # Change ready item to posted -> backlog drops below 2 * daily_target (1 < 2), hold clears
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE content_items SET stage = 'posted' WHERE id = ?",
            (item_ready_id,),
        )
    assert campaign_hold_reason(paths.db_file, camp) is None

    # Restore backlog to 2 items, then pause campaign -> serialized hold_reason is None even with backlog
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE content_items SET stage = 'ready' WHERE id = ?",
            (item_ready_id,),
        )
    assert campaign_hold_reason(paths.db_file, camp) is not None
    paused = pause_campaign(paths.db_file, cid)
    assert paused["status"] == "paused"
    assert paused["hold_reason"] is None
    c_paused = get_campaign(paths.db_file, cid)
    assert c_paused is not None and c_paused["hold_reason"] is None
