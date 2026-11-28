"""Real SQLite + real FFmpeg tests for Muse trend motion-remix (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_all
from videocreator.muse_gateway.refs import resolve_task_refs_to_data_urls
from videocreator.paths import AppPaths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _make_sample_ref_clip(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=3:size=320x568:rate=24",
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


def _insert_trend(
    paths: AppPaths,
    *,
    workspace_id: int,
    ext_id: str,
    with_ref_row: bool = True,
    deleted_at: str | None = None,
    create_file: bool = True,
) -> int:
    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (workspace_id, source, external_id, url, author, caption, published_at, score)
            VALUES (?, 'tiktok', ?, ?, 'maker', 'Mẫu trang sức bạc 925', '2026-11-28T00:00:00Z', 90.0)
            """,
            (workspace_id, ext_id, f"https://tiktok.com/@maker/video/{ext_id}"),
        )
        tid = int(cur.lastrowid or 0)
        if with_ref_row:
            rel = f"reference/ref_{tid}.mp4"
            if create_file:
                _make_sample_ref_clip(paths.media_dir / rel)
            conn.execute(
                """
                INSERT INTO reference_videos (trend_item_id, path, downloaded_at, deleted_at)
                VALUES (?, ?, '2026-11-28T02:24:20Z', ?)
                """,
                (tid, rel, deleted_at),
            )
    return tid


def test_trend_motion_remix_endpoints_and_data_url_resolution(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    ws_full_ai = int(
        create_workspace(
            paths.db_file,
            name="Full AI Remix WS",
            niche="jewelry",
            content_policy="full_ai",
        )
    )
    ws_other_ai = int(
        create_workspace(
            paths.db_file,
            name="Other Full AI WS",
            niche="fashion",
            content_policy="full_ai",
        )
    )
    ws_strict = int(
        create_workspace(
            paths.db_file,
            name="Strict Remix WS",
            niche="jewelry",
            content_policy="strict_footage",
        )
    )

    tid_live = _insert_trend(paths, workspace_id=ws_full_ai, ext_id="live_1", with_ref_row=True, create_file=True)
    tid_no_row = _insert_trend(paths, workspace_id=ws_full_ai, ext_id="norow_2", with_ref_row=False)
    tid_deleted = _insert_trend(
        paths,
        workspace_id=ws_full_ai,
        ext_id="del_3",
        with_ref_row=True,
        deleted_at="2026-11-28T05:00:00Z",
        create_file=False,
    )
    tid_missing_file = _insert_trend(
        paths,
        workspace_id=ws_full_ai,
        ext_id="miss_4",
        with_ref_row=True,
        create_file=False,
    )
    tid_foreign = _insert_trend(paths, workspace_id=ws_other_ai, ext_id="foreign_5", with_ref_row=True, create_file=True)
    tid_strict = _insert_trend(paths, workspace_id=ws_strict, ext_id="strict_6", with_ref_row=True, create_file=True)

    with TestClient(app) as client:
        # 1. full_ai + same workspace + live reference_videos + file exists -> 201 + 1 muse_task
        r1 = client.post(
            f"/api/v1/muse/trends/{tid_live}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "Remix chuyển động", "rights_confirmed": True},
        )
        assert r1.status_code == 201, r1.text
        tasks_1 = query_all(
            paths.db_file,
            "SELECT * FROM muse_tasks WHERE purpose = 'trend_remix' AND ref_type = 'trend_item' AND ref_id = ?",
            (tid_live,),
        )
        assert len(tasks_1) == 1
        refs_1 = json.loads(str(tasks_1[0]["refs_json"] or "[]"))
        assert any(r.get("type") == "trend_clip" and int(r.get("id") or 0) == tid_live for r in refs_1)

        # 2. Missing reference_videos row -> 400
        r2 = client.post(
            f"/api/v1/muse/trends/{tid_no_row}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "No row", "rights_confirmed": True},
        )
        assert r2.status_code == 400
        assert "chưa có video tham chiếu" in r2.json()["detail"]

        # 3. reference_videos.deleted_at IS NOT NULL -> 400
        r3 = client.post(
            f"/api/v1/muse/trends/{tid_deleted}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "Deleted row", "rights_confirmed": True},
        )
        assert r3.status_code == 400

        # 4. reference_videos row exists but file deleted from disk -> 400
        r4 = client.post(
            f"/api/v1/muse/trends/{tid_missing_file}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "Missing file", "rights_confirmed": True},
        )
        assert r4.status_code == 400

        # 5. Trend belongs to another workspace -> 404, no task created
        r5 = client.post(
            f"/api/v1/muse/trends/{tid_foreign}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "Cross ws", "rights_confirmed": True},
        )
        assert r5.status_code == 404
        assert (
            query_all(
                paths.db_file,
                "SELECT id FROM muse_tasks WHERE ref_type = 'trend_item' AND ref_id = ?",
                (tid_foreign,),
            )
            == []
        )

        # 6. Workspace strict_footage -> 403, no task created
        r6 = client.post(
            f"/api/v1/muse/trends/{tid_strict}/remix",
            json={"workspace_id": ws_strict, "prompt": "Strict ws", "rights_confirmed": True},
        )
        assert r6.status_code == 403
        assert (
            query_all(
                paths.db_file,
                "SELECT id FROM muse_tasks WHERE ref_type = 'trend_item' AND ref_id = ?",
                (tid_strict,),
            )
            == []
        )

        # 7. rights_confirmed=False -> 403
        r7 = client.post(
            f"/api/v1/muse/trends/{tid_live}/remix",
            json={"workspace_id": ws_full_ai, "prompt": "No consent", "rights_confirmed": False},
        )
        assert r7.status_code == 403

    # 8. resolve_task_refs_to_data_urls with real clip -> 1 data:video/mp4;base64, URL
    urls = resolve_task_refs_to_data_urls(
        paths,
        workspace_id=ws_full_ai,
        refs=[{"type": "trend_clip", "id": tid_live, "rights_confirmed": True, "max_seconds": 12}],
    )
    assert len(urls) == 1
    assert urls[0].startswith("data:video/mp4;base64,")
