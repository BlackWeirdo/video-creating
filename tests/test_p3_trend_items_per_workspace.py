"""Real SQLite tests for WP-3.0 `trend_items` per-workspace uniqueness and migration 044 (no mocks)."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from videocreator.app import create_app
from videocreator.db import DEFAULT_MIGRATIONS_DIR, get_conn, migrate, query_all, query_one
from videocreator.trends.base import TrendItem, WatchItem
from videocreator.trends.scan import scan_all, upsert_trend_item
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


class _FixedVideoSource:
    """In-process TrendSource returning one deterministic item for testing per-workspace isolation."""

    name = "youtube"
    kinds = ("keyword", "account")

    def __init__(self, item: TrendItem) -> None:
        self._item = item

    def status(self) -> tuple[bool, str | None]:
        return True, None

    def fetch(self, _watch: WatchItem) -> list[TrendItem]:
        return [self._item]


def test_two_workspaces_scanning_same_video_keep_isolated_rows_and_analyses(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_ws_trends", start_worker=False)
    paths = app.state.paths

    ws_a = create_workspace(paths.db_file, name="Kênh Gia Dụng A", niche="Bếp")
    ws_b = create_workspace(paths.db_file, name="Kênh Công Nghệ B", niche="Tech")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO watch_items (workspace_id, source, kind, value, enabled) VALUES (?, 'youtube', 'keyword', 'meo-hay', 1)",
            (ws_a,),
        )
        conn.execute(
            "INSERT INTO watch_items (workspace_id, source, kind, value, enabled) VALUES (?, 'youtube', 'keyword', 'meo-hay', 1)",
            (ws_b,),
        )
        fmt_b = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, hook_type, structure_json, trend_score, status) VALUES (?, 'Format B', 'Hook B', '[]', 2.0, 'active')",
                (ws_b,),
            ).lastrowid
            or 0
        )

    pub_dt = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    shared_item = TrendItem(
        source="youtube",
        external_id="yt_shared_123",
        url="https://youtube.com/shorts/yt_shared_123",
        author="ChannelX",
        caption="Video ban đầu",
        published_at=pub_dt,
        metrics={"views": 5000, "likes": 100},
    )

    res_a = scan_all(
        paths,
        workspace_id=ws_a,
        source_overrides={"youtube": _FixedVideoSource(shared_item)},
        now_dt=pub_dt,
    )
    res_b = scan_all(
        paths,
        workspace_id=ws_b,
        source_overrides={"youtube": _FixedVideoSource(shared_item)},
        now_dt=pub_dt,
    )
    assert res_a["upserted"] == 1
    assert res_b["upserted"] == 1

    rows = query_all(
        paths.db_file,
        "SELECT * FROM trend_items WHERE source = 'youtube' AND external_id = 'yt_shared_123' ORDER BY id ASC",
    )
    assert len(rows) == 2
    by_ws = {int(r["workspace_id"]): r for r in rows}
    assert set(by_ws.keys()) == {ws_a, ws_b}
    id_a = int(by_ws[ws_a]["id"])
    id_b = int(by_ws[ws_b]["id"])
    assert id_a != id_b

    # Attach analysis & format to workspace B's row; re-scanning A updates ONLY A's row
    b_analysis = '{"hook": "Mở đầu riêng của kênh B", "analysis_mode": "video"}'
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE trend_items SET analysis_json = ?, analysis_status = 'done', format_id = ? WHERE id = ?",
            (b_analysis, fmt_b, id_b),
        )

    updated_item_for_a = TrendItem(
        source="youtube",
        external_id="yt_shared_123",
        url="https://youtube.com/shorts/yt_shared_123",
        author="ChannelX",
        caption="Video cập nhật ở kênh A",
        published_at=pub_dt,
        metrics={"views": 95000, "likes": 1200},
    )
    res_a2 = scan_all(
        paths,
        workspace_id=ws_a,
        source_overrides={"youtube": _FixedVideoSource(updated_item_for_a)},
        now_dt=pub_dt,
    )
    assert res_a2["upserted"] == 1
    assert res_a2["new_items"] == 0

    row_a_after = query_one(paths.db_file, "SELECT * FROM trend_items WHERE id = ?", (id_a,))
    row_b_after = query_one(paths.db_file, "SELECT * FROM trend_items WHERE id = ?", (id_b,))
    assert row_a_after is not None and row_b_after is not None
    assert int(row_a_after["workspace_id"]) == ws_a
    assert row_a_after["caption"] == "Video cập nhật ở kênh A"
    assert int(row_b_after["workspace_id"]) == ws_b
    assert row_b_after["caption"] == "Video ban đầu"
    assert row_b_after["analysis_json"] == b_analysis
    assert int(row_b_after["format_id"]) == fmt_b

    # Direct `upsert_trend_item` also respects per-workspace isolation without overwriting
    direct_item = TrendItem(
        source="tiktok",
        external_id="tt_same_99",
        url="https://tiktok.com/@u/video/99",
        author="AuthorTT",
        caption="TT A",
        published_at=pub_dt,
        metrics={"views": 1000},
    )
    tid_a = upsert_trend_item(paths.db_file, direct_item, workspace_id=ws_a, now_dt=pub_dt)
    tid_b = upsert_trend_item(paths.db_file, direct_item, workspace_id=ws_b, now_dt=pub_dt)
    assert tid_a != tid_b


def test_migration_044_preserves_ids_foreign_keys_and_cascade_children(
    tmp_path: Path,
) -> None:
    mig_dir = tmp_path / "migs_043"
    mig_dir.mkdir()
    for sql_file in sorted(DEFAULT_MIGRATIONS_DIR.glob("*.sql")):
        prefix = sql_file.stem.split("_", 1)[0]
        if prefix.isdigit() and int(prefix) <= 43:
            shutil.copy2(sql_file, mig_dir / sql_file.name)

    db_file = tmp_path / "legacy_043.db"
    ver_before = migrate(db_file, migrations_dir=mig_dir)
    assert ver_before == 43

    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (
                id, source, external_id, url, author, caption,
                published_at, metrics_json, score, analysis_json,
                analysis_status, workspace_id, analysis_attempts, format_id
            )
            VALUES
                (10, 'youtube', 'ext_10', 'https://youtube.com/shorts/ext_10', 'Au1', 'Cap 10', '2026-11-20T00:00:00Z', '{"views":100}', 50.0, '{"hook":"h10"}', 'done', 1, 1, NULL),
                (25, 'tiktok', 'ext_25', 'https://tiktok.com/@a/video/25', 'Au2', 'Cap 25', '2026-11-21T00:00:00Z', '{"views":200}', 60.0, '{"hook":"h25"}', 'done', 1, 2, NULL)
            """
        )
        conn.execute(
            "INSERT INTO suggestions (id, trend_item_id, text, status, workspace_id) VALUES (101, 10, 'Gợi ý 101', 'new', 1)"
        )
        conn.execute(
            "INSERT INTO reference_videos (id, trend_item_id, path) VALUES (201, 10, 'refs/ref_10.mp4')"
        )
        conn.execute(
            "INSERT INTO studio_sessions (id, prompt, ref_item_id, status, workspace_id) VALUES (301, 'Studio prompt', 25, 'done', 1)"
        )

    # Apply real migrations (>= 044)
    ver_after = migrate(db_file)
    assert ver_after >= 44

    raw_conn = sqlite3.connect(str(db_file))
    try:
        fk_errors = raw_conn.execute("PRAGMA foreign_key_check;").fetchall()
        integrity = raw_conn.execute("PRAGMA integrity_check;").fetchone()[0]
    finally:
        raw_conn.close()

    assert fk_errors == []
    assert integrity == "ok"

    assert [
        int(r["id"])
        for r in query_all(db_file, "SELECT id FROM trend_items ORDER BY id ASC")
    ] == [10, 25]
    sug = query_one(db_file, "SELECT trend_item_id FROM suggestions WHERE id = 101")
    ref = query_one(db_file, "SELECT trend_item_id, path FROM reference_videos WHERE id = 201")
    ses = query_one(db_file, "SELECT ref_item_id FROM studio_sessions WHERE id = 301")
    assert sug is not None and int(sug["trend_item_id"]) == 10
    assert ref is not None and int(ref["trend_item_id"]) == 10 and ref["path"] == "refs/ref_10.mp4"
    assert ses is not None and int(ses["ref_item_id"]) == 25
