"""Real SQLite, FastAPI TestClient, and AI router tests for WP-0.1 failed trend analysis retry (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

import pytest
from fastapi.testclient import TestClient

from videocreator.ai.base import AIError
from videocreator.ai.quota import mark_provider_resting
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import AppPaths
from videocreator.trends.analyse_queue import enqueue_top_trends
from videocreator.trends.links import run_analyse_trend_job
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

BASE_NOW = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)


def _seed_offline_trend_item(
    paths: AppPaths,
    *,
    workspace_id: int = 1,
    source: str = "youtube",
    ext_id: str = "v1",
    score: float = 10.0,
) -> int:
    """Inserts a real `trend_items` row plus local reference video & rea cache so `analyse_trend_item`
    runs completely offline without external downloads or rea-video subprocesses."""
    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (workspace_id, source, external_id, url, author, caption, published_at, score)
            VALUES (?, ?, ?, ?, 'chan', 'caption demo', '2026-11-26T00:00:00Z', ?)
            """,
            (workspace_id, source, ext_id, f"https://example.com/{ext_id}", score),
        )
        tid = int(cur.lastrowid or 0)
        rel = f"reference/ref_{tid}.mp4"
        (paths.media_dir / "reference").mkdir(parents=True, exist_ok=True)
        samples_dir = Path(__file__).resolve().parent / "samples"
        shutil.copy2(samples_dir / "clip1_6s.mp4", paths.media_dir / rel)
        rea_dir = paths.media_dir / f"reference/rea_{tid}"
        (rea_dir / "video").mkdir(parents=True, exist_ok=True)
        shutil.copy2(samples_dir / "rea_clip1" / "VIDEO.md", rea_dir / "VIDEO.md")
        shutil.copy2(samples_dir / "rea_clip1" / "breakdown.json", rea_dir / "breakdown.json")
        shutil.copy2(samples_dir / "rea_clip1" / "storyboard.jpg", rea_dir / "storyboard.jpg")
        shutil.copy2(samples_dir / "rea_clip1" / "video" / "timeline.md", rea_dir / "video" / "timeline.md")
        conn.execute(
            "INSERT INTO reference_videos (trend_item_id, path, downloaded_at) VALUES (?, ?, '2026-11-26T10:00:00Z')",
            (tid, rel),
        )
    return tid


def _close_active_analysis_jobs(db_file: Path, *, status: str = "failed") -> None:
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE jobs SET status = ? WHERE kind = 'analyse_trend' AND status IN ('queued', 'running')",
            (status,),
        )


def test_first_failure_schedules_1h_backoff_and_requeues_after_retry_at(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    tid = _seed_offline_trend_item(paths, ext_id="first-fail", score=9.5)

    initial = query_one(
        paths.db_file,
        "SELECT analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert initial == {"analysis_attempts": 0, "analysis_retry_at": None}

    cfg = load_settings(paths.config_file)
    cfg.ai.routes.vision = []
    cfg.ai.routes.writer = []
    save_settings(paths.config_file, cfg)

    with pytest.raises(AIError):
        run_analyse_trend_job(paths, tid, now_dt=BASE_NOW)

    after_fail = query_one(
        paths.db_file,
        "SELECT analysis_status, analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert after_fail == {
        "analysis_status": "failed",
        "analysis_attempts": 1,
        "analysis_retry_at": "2026-11-26T13:00:00Z",
    }

    # Not queued immediately or before backoff elapses
    assert enqueue_top_trends(paths, workspace_id=1, now_dt=BASE_NOW) == []
    assert (
        enqueue_top_trends(
            paths,
            workspace_id=1,
            now_dt=BASE_NOW + timedelta(minutes=59, seconds=59),
        )
        == []
    )

    # Queued once `now_dt >= analysis_retry_at`, preserving attempt counter for the next run
    queued = enqueue_top_trends(
        paths, workspace_id=1, now_dt=BASE_NOW + timedelta(hours=1)
    )
    assert queued == [tid]
    requeued = query_one(
        paths.db_file,
        "SELECT analysis_status, analysis_error, analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert requeued == {
        "analysis_status": "queued",
        "analysis_error": None,
        "analysis_attempts": 1,
        "analysis_retry_at": None,
    }


def test_quota_wait_does_not_count_as_analysis_failure(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    tid = _seed_offline_trend_item(paths, ext_id="quota-wait", score=8.0)

    cfg = load_settings(paths.config_file)
    cfg.ai.routes.vision = ["claude_cli"]
    cfg.ai.policy.api_fallback = "never"
    save_settings(paths.config_file, cfg)
    mark_provider_resting(paths.db_file, "claude_cli", duration_s=3600, error_msg="rate limit")

    with pytest.raises(QuotaWaitRequested):
        run_analyse_trend_job(paths, tid, now_dt=BASE_NOW)

    row = query_one(
        paths.db_file,
        "SELECT analysis_status, analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert row == {
        "analysis_status": "queued",
        "analysis_attempts": 0,
        "analysis_retry_at": None,
    }


def test_backoff_exhausts_after_three_retries_and_retry_failed_endpoint_requeues(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws2 = int(create_workspace(paths.db_file, name="Kênh Khác", niche="tech"))

    tid1 = _seed_offline_trend_item(paths, workspace_id=1, ext_id="exhaust-ws1", score=9.0)
    tid2 = _seed_offline_trend_item(paths, workspace_id=ws2, ext_id="exhaust-ws2", score=9.0)

    cfg = load_settings(paths.config_file)
    cfg.ai.routes.vision = []
    cfg.ai.routes.writer = []
    save_settings(paths.config_file, cfg)

    # Walk tid1 through initial failure + 3 automatic retries (1h -> 6h -> 24h -> NULL)
    cur_t = BASE_NOW
    expected_backoffs_h = (1, 6, 24)
    for step_idx, backoff_h in enumerate(expected_backoffs_h, start=1):
        with pytest.raises(AIError):
            run_analyse_trend_job(paths, tid1, now_dt=cur_t)
        row = query_one(
            paths.db_file,
            "SELECT analysis_status, analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
            (tid1,),
        )
        expected_retry = (cur_t + timedelta(hours=backoff_h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert row == {
            "analysis_status": "failed",
            "analysis_attempts": step_idx,
            "analysis_retry_at": expected_retry,
        }
        assert (
            enqueue_top_trends(
                paths,
                workspace_id=1,
                now_dt=cur_t + timedelta(hours=backoff_h) - timedelta(seconds=1),
            )
            == []
        )
        cur_t = cur_t + timedelta(hours=backoff_h)
        assert enqueue_top_trends(paths, workspace_id=1, now_dt=cur_t) == [tid1]
        _close_active_analysis_jobs(paths.db_file)

    # Failure after 3rd retry stops automatic retries permanently (`analysis_retry_at = NULL`)
    with pytest.raises(AIError):
        run_analyse_trend_job(paths, tid1, now_dt=cur_t)
    exhausted = query_one(
        paths.db_file,
        "SELECT analysis_status, analysis_attempts, analysis_retry_at FROM trend_items WHERE id = ?",
        (tid1,),
    )
    assert exhausted == {
        "analysis_status": "failed",
        "analysis_attempts": 4,
        "analysis_retry_at": None,
    }
    assert (
        enqueue_top_trends(paths, workspace_id=1, now_dt=cur_t + timedelta(days=30))
        == []
    )

    # Put ws2 item into failed exhausted state as well to verify workspace isolation
    with pytest.raises(AIError):
        run_analyse_trend_job(paths, tid2, now_dt=BASE_NOW)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE trend_items SET analysis_attempts = 4, analysis_retry_at = NULL WHERE id = ?",
            (tid2,),
        )

    with TestClient(app) as client:
        resp = client.post("/api/v1/trends/retry-failed", json={"workspace_id": 1})
        assert resp.status_code == 200
        payload = resp.json()
        assert payload == {
            "workspace_id": 1,
            "reset_count": 1,
            "queued_ids": [tid1],
            "queued_count": 1,
        }

        trends_ws1 = client.get("/api/v1/trends?workspace_id=1").json()["trends"]
        assert len(trends_ws1) == 1
        assert trends_ws1[0]["id"] == tid1
        assert trends_ws1[0]["analysis_status"] == "queued"
        assert trends_ws1[0]["analysis_attempts"] == 0
        assert trends_ws1[0]["analysis_retry_at"] is None

        # Workspace 2 failed item remains untouched
        trends_ws2 = client.get(f"/api/v1/trends?workspace_id={ws2}").json()["trends"]
        assert len(trends_ws2) == 1
        assert trends_ws2[0]["id"] == tid2
        assert trends_ws2[0]["analysis_status"] == "failed"
        assert trends_ws2[0]["analysis_attempts"] == 4

    audit_rows = query_all(
        paths.db_file,
        "SELECT action, object_id, detail FROM audit_log WHERE action = 'trends.retry_failed'",
    )
    assert audit_rows == [
        {"action": "trends.retry_failed", "object_id": 1, "detail": "reset=1"}
    ]


def test_retry_failed_queues_only_failed_items_beyond_top_n_and_skips_active_jobs(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Retry Chuẩn", niche="food"))

    cfg = load_settings(paths.config_file)
    cfg.trends.auto_analyse_top_n = 3
    save_settings(paths.config_file, cfg)

    # Seed 3 higher-scored `pending` items and 4 lower-scored `failed` items in the SAME source
    pending_ids = [
        _seed_offline_trend_item(
            paths, workspace_id=ws_id, source="youtube", ext_id=f"pend-{i}", score=95.0 - i
        )
        for i in range(3)
    ]
    failed_ids = [
        _seed_offline_trend_item(
            paths, workspace_id=ws_id, source="youtube", ext_id=f"fail-{i}", score=20.0 - i
        )
        for i in range(4)
    ]
    with get_conn(paths.db_file) as conn:
        for pid in pending_ids:
            conn.execute(
                "UPDATE trend_items SET analysis_status = 'pending' WHERE id = ?",
                (pid,),
            )
        for fid in failed_ids:
            conn.execute(
                """
                UPDATE trend_items
                SET analysis_status = 'failed', analysis_attempts = 4, analysis_retry_at = NULL
                WHERE id = ?
                """,
                (fid,),
            )

    with TestClient(app) as client:
        res = client.post("/api/v1/trends/retry-failed", json={"workspace_id": ws_id})
        assert res.status_code == 200
        body = res.json()
        assert body["workspace_id"] == ws_id
        assert body["reset_count"] == 4
        assert body["queued_count"] == 4
        assert body["queued_ids"] == failed_ids

        # Higher-scored `pending` items were NOT queued by retry-failed
        for pid in pending_ids:
            prow = query_one(
                paths.db_file,
                "SELECT analysis_status FROM trend_items WHERE id = ?",
                (pid,),
            )
            assert prow == {"analysis_status": "pending"}
            pjobs = query_all(
                paths.db_file,
                "SELECT id FROM jobs WHERE kind = 'analyse_trend' AND ref_id = ?",
                (pid,),
            )
            assert pjobs == []

        # Now test deduplication when a failed item already has an active `analyse_trend` job
        _close_active_analysis_jobs(paths.db_file, status="done")
        busy_failed_id = failed_ids[0]
        idle_failed_id = failed_ids[1]
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                UPDATE trend_items
                SET analysis_status = 'failed', analysis_attempts = 2, analysis_retry_at = NULL
                WHERE id IN (?, ?)
                """,
                (busy_failed_id, idle_failed_id),
            )
            conn.execute(
                """
                INSERT INTO jobs (kind, ref_id, status, priority, lane, workspace_id)
                VALUES ('analyse_trend', ?, 'running', 0, 'io', ?)
                """,
                (busy_failed_id, ws_id),
            )

        res2 = client.post("/api/v1/trends/retry-failed", json={"workspace_id": ws_id})
        assert res2.status_code == 200
        body2 = res2.json()
        assert body2["reset_count"] == 2
        assert body2["queued_ids"] == [idle_failed_id]
        assert body2["queued_count"] == 1

        active_jobs_for_busy = query_all(
            paths.db_file,
            "SELECT id FROM jobs WHERE kind = 'analyse_trend' AND ref_id = ? AND status IN ('queued', 'running')",
            (busy_failed_id,),
        )
        assert len(active_jobs_for_busy) == 1
