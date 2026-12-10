"""Real SQLite tests for daily download capacity cap on scan-time trend analysis queuing (no mocks)."""
from __future__ import annotations

from pathlib import Path

import pytest

from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate
from videocreator.paths import get_paths
from videocreator.trends.analyse_queue import (
    ANALYSE_TREND_JOB_KIND,
    enqueue_top_trends,
    enqueue_trend_analysis,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_unanalysed_trends(db_file: Path, ws_id: int, scores: list[float]) -> dict[float, int]:
    by_score: dict[float, int] = {}
    with get_conn(db_file) as conn:
        for idx, sc in enumerate(scores):
            tid = int(
                conn.execute(
                    """
                    INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score)
                    VALUES (?, 'tiktok', ?, ?, '2026-12-10T01:00:00Z', ?)
                    """,
                    (
                        ws_id,
                        f"u4_{ws_id}_{idx}",
                        f"https://www.tiktok.com/@c/video/u4_{ws_id}_{idx}",
                        float(sc),
                    ),
                ).lastrowid
                or 0
            )
            by_score[float(sc)] = tid
    return by_score


def test_scan_queue_stops_at_daily_download_capacity(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Kênh U4 Cap", content_policy="full_ai")

    cfg = load_settings(paths.config_file)
    cfg.trends.download_top_n = 2
    cfg.trends.auto_analyse_top_n = 3
    save_settings(paths.config_file, cfg)

    by_score = _seed_unanalysed_trends(paths.db_file, ws_id, [10.0, 50.0, 30.0, 90.0, 70.0])

    first = enqueue_top_trends(paths, workspace_id=ws_id)
    assert first == [by_score[90.0], by_score[70.0]]

    second = enqueue_top_trends(paths, workspace_id=ws_id)
    assert second == []

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE jobs SET status = 'done' WHERE kind = ? AND ref_id = ?",
            (ANALYSE_TREND_JOB_KIND, by_score[90.0]),
        )
        conn.execute(
            "UPDATE trend_items SET analysis_status = 'done', analysis_json = '{\"hook\": \"ok\"}' WHERE id = ?",
            (by_score[90.0],),
        )

    third = enqueue_top_trends(paths, workspace_id=ws_id)
    assert third == [by_score[50.0]]

    # Direct manual/pinned queuing is not capped by download_top_n
    assert enqueue_trend_analysis(paths, by_score[30.0]) is True


def test_no_cap_when_download_top_n_is_zero(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Kênh U4 Zero", content_policy="full_ai")

    cfg = load_settings(paths.config_file)
    cfg.trends.download_top_n = 0
    cfg.trends.auto_analyse_top_n = 3
    save_settings(paths.config_file, cfg)

    by_score = _seed_unanalysed_trends(paths.db_file, ws_id, [10.0, 50.0, 30.0, 90.0, 70.0])

    queued = enqueue_top_trends(paths, workspace_id=ws_id)
    assert queued == [by_score[90.0], by_score[70.0], by_score[50.0]]
