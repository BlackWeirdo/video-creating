"""Queues one `analyse_trend` job per trend item and tracks its status (queued/running/done/failed)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.jobs import PRIORITY_BACKGROUND, PRIORITY_PINNED, enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now, utc_now_iso

ANALYSE_TREND_JOB_KIND = "analyse_trend"
ANALYSIS_RETRY_BACKOFF_HOURS: tuple[int, ...] = (1, 6, 24)


def compute_analysis_retry_iso(
    attempts: int, now_dt: datetime | None = None
) -> str | None:
    """Returns UTC ISO retry timestamp for 1-based failure count (`1 -> +1h`, `2 -> +6h`, `3 -> +24h`),
    or `None` once all automatic retries are exhausted."""
    if attempts < 1 or attempts > len(ANALYSIS_RETRY_BACKOFF_HOURS):
        return None
    delay_h = ANALYSIS_RETRY_BACKOFF_HOURS[attempts - 1]
    return (utc_now(now_dt) + timedelta(hours=delay_h)).strftime(UTC_ISO_FORMAT)


def set_analysis_status(
    paths: AppPaths,
    trend_item_id: int,
    status: str,
    error: str | None = None,
    *,
    now_dt: datetime | None = None,
) -> None:
    with get_conn(paths.db_file) as conn:
        if status == "failed":
            r1 = compute_analysis_retry_iso(1, now_dt)
            r2 = compute_analysis_retry_iso(2, now_dt)
            r3 = compute_analysis_retry_iso(3, now_dt)
            conn.execute(
                """
                UPDATE trend_items
                SET analysis_status = 'failed',
                    analysis_error = ?,
                    analysis_attempts = COALESCE(analysis_attempts, 0) + 1,
                    analysis_retry_at = CASE COALESCE(analysis_attempts, 0) + 1
                        WHEN 1 THEN ?
                        WHEN 2 THEN ?
                        WHEN 3 THEN ?
                        ELSE NULL
                    END
                WHERE id = ?
                """,
                (error, r1, r2, r3, trend_item_id),
            )
        elif status == "done":
            conn.execute(
                """
                UPDATE trend_items
                SET analysis_status = ?,
                    analysis_error = ?,
                    analysis_attempts = 0,
                    analysis_retry_at = NULL
                WHERE id = ?
                """,
                (status, error, trend_item_id),
            )
        else:
            conn.execute(
                """
                UPDATE trend_items
                SET analysis_status = ?,
                    analysis_error = ?,
                    analysis_retry_at = NULL
                WHERE id = ?
                """,
                (status, error, trend_item_id),
            )


def _has_active_job(paths: AppPaths, trend_item_id: int) -> bool:
    row = query_one(
        paths.db_file,
        "SELECT 1 AS x FROM jobs WHERE kind = ? AND ref_id = ? AND status IN ('queued', 'running', 'waiting_quota') LIMIT 1",
        (ANALYSE_TREND_JOB_KIND, trend_item_id),
    )
    return row is not None


def other_analysis_jobs_pending(paths: AppPaths, trend_item_id: int) -> bool:
    """True while another `analyse_trend` job (not the one for `trend_item_id`) is still to run.

    A job waiting for AI quota does not count: it can wait for hours and must not hold back the
    suggestions of the rest of the batch (it makes its own when it finally ends)."""
    row = query_one(
        paths.db_file,
        """
        SELECT 1 AS x FROM jobs
        WHERE kind = ? AND status IN ('queued', 'running')
          AND COALESCE(ref_id, -1) != ?
        LIMIT 1
        """,
        (ANALYSE_TREND_JOB_KIND, trend_item_id),
    )
    return row is not None


def enqueue_trend_analysis(
    paths: AppPaths, trend_item_id: int, *, allow_reanalyse: bool = False
) -> bool:
    """Queues analysis for one item. No-op (False) if analysed (unless `allow_reanalyse` on `metadata_only`) or has a live job."""
    row = query_one(
        paths.db_file,
        "SELECT workspace_id, analysis_json, json_extract(metrics_json, '$.pinned') AS pinned FROM trend_items WHERE id = ?",
        (trend_item_id,),
    )
    if row is None:
        return False
    raw_analysis = row.get("analysis_json")
    if raw_analysis:
        parsed = loads_or(raw_analysis, {})
        mode = parsed.get("analysis_mode") if isinstance(parsed, dict) else None
        if not (allow_reanalyse and mode == "metadata_only"):
            return False
    if _has_active_job(paths, trend_item_id):
        return False
    priority = PRIORITY_PINNED if row.get("pinned") else PRIORITY_BACKGROUND
    ws_id = int(row.get("workspace_id") or 1)
    enqueue_job(
        paths.db_file,
        ANALYSE_TREND_JOB_KIND,
        ref_id=trend_item_id,
        priority=priority,
        workspace_id=ws_id,
    )
    set_analysis_status(paths, trend_item_id, "queued")
    return True


def enqueue_top_trends(
    paths: AppPaths,
    *,
    top_n: int | None = None,
    workspace_id: int | None = None,
    min_views: int = 0,
    min_outlier_mult: float = 0.0,
    hot_filter_mode: str = "or",
    now_dt: datetime | None = None,
) -> list[int]:
    """Queues the best-scored unanalysed items of every source (including failed items whose
    `analysis_retry_at` backoff has elapsed, and optionally filtering by Hotness thresholds).
    Stops once active `analyse_trend` jobs reach `trends.download_top_n`."""
    from videocreator.trends.auto_hunter import is_trend_item_hot

    settings = load_settings(paths.config_file)
    limit = top_n if top_n is not None else settings.trends.auto_analyse_top_n
    if limit <= 0:
        return []
    room: int | None = None
    download_cap = int(settings.trends.download_top_n)
    if download_cap > 0:
        active_row = query_one(
            paths.db_file,
            """
            SELECT COUNT(*) AS n FROM jobs
            WHERE kind = ? AND status IN ('queued', 'running', 'waiting_quota')
            """,
            (ANALYSE_TREND_JOB_KIND,),
        )
        active = int((active_row or {}).get("n") or 0)
        room = download_cap - active
        if room <= 0:
            return []
    now_iso = utc_now_iso(now_dt)
    use_hot_filter = int(min_views) > 0 or float(min_outlier_mult) > 1.0
    fetch_limit = max(limit * 10, 50) if use_hot_filter else limit
    queued: list[int] = []
    if workspace_id is not None and int(workspace_id) > 0:
        sources = query_all(
            paths.db_file,
            "SELECT DISTINCT source FROM trend_items WHERE workspace_id = ? ORDER BY source ASC",
            (int(workspace_id),),
        )
    else:
        sources = query_all(paths.db_file, "SELECT DISTINCT source FROM trend_items ORDER BY source ASC")
    for s_row in sources:
        src_name = str(s_row["source"])
        if workspace_id is not None and int(workspace_id) > 0:
            candidates = query_all(
                paths.db_file,
                """
                SELECT id, metrics_json FROM trend_items
                WHERE source = ? AND workspace_id = ?
                  AND (
                    (analysis_json IS NULL OR analysis_json = '')
                    OR (json_extract(analysis_json, '$.analysis_mode') = 'metadata_only'
                        AND json_extract(analysis_json, '$.video_status') IS NULL
                        AND source != 'ad_library')
                  )
                  AND (
                    COALESCE(analysis_status, '') != 'failed'
                    OR (analysis_retry_at IS NOT NULL AND analysis_retry_at <= ?)
                  )
                ORDER BY score DESC, id ASC
                LIMIT ?
                """,
                (src_name, int(workspace_id), now_iso, fetch_limit),
            )
        else:
            candidates = query_all(
                paths.db_file,
                """
                SELECT id, metrics_json FROM trend_items
                WHERE source = ?
                  AND (
                    (analysis_json IS NULL OR analysis_json = '')
                    OR (json_extract(analysis_json, '$.analysis_mode') = 'metadata_only'
                        AND json_extract(analysis_json, '$.video_status') IS NULL
                        AND source != 'ad_library')
                  )
                  AND (
                    COALESCE(analysis_status, '') != 'failed'
                    OR (analysis_retry_at IS NOT NULL AND analysis_retry_at <= ?)
                  )
                ORDER BY score DESC, id ASC
                LIMIT ?
                """,
                (src_name, now_iso, fetch_limit),
            )
        taken_for_source = 0
        for c in candidates:
            if taken_for_source >= limit:
                break
            if use_hot_filter and not is_trend_item_hot(
                src_name,
                c.get("metrics_json"),
                min_views=min_views,
                min_outlier_mult=min_outlier_mult,
                hot_filter_mode=hot_filter_mode,
            ):
                continue
            taken_for_source += 1
            if enqueue_trend_analysis(paths, int(c["id"]), allow_reanalyse=True):
                queued.append(int(c["id"]))
                if room is not None and len(queued) >= room:
                    return queued
    return queued


def retry_failed_analyses(
    paths: AppPaths,
    workspace_id: int,
    *,
    actor: str = "api",
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Resets `analysis_attempts = 0` and `analysis_retry_at = now` for all failed items of a
    workspace, then queues `analyse_trend` directly for each of those failed items."""
    ws_id = int(workspace_id)
    now_iso = utc_now_iso(now_dt)
    with get_conn(paths.db_file) as conn:
        failed_rows = conn.execute(
            """
            SELECT id
            FROM trend_items
            WHERE workspace_id = ?
              AND analysis_status = 'failed'
              AND (analysis_json IS NULL OR analysis_json = '')
            ORDER BY score DESC, id ASC
            """,
            (ws_id,),
        ).fetchall()
        failed_ids = [int(r["id"]) for r in failed_rows]
        cur = conn.execute(
            """
            UPDATE trend_items
            SET analysis_attempts = 0,
                analysis_retry_at = ?
            WHERE workspace_id = ?
              AND analysis_status = 'failed'
              AND (analysis_json IS NULL OR analysis_json = '')
            """,
            (now_iso, ws_id),
        )
        reset_count = int(cur.rowcount or 0)
        if reset_count > 0:
            record_audit(
                conn,
                actor=actor,
                action="trends.retry_failed",
                object_type="workspace",
                object_id=ws_id,
                detail=f"reset={reset_count}",
            )
    queued: list[int] = []
    for tid in failed_ids:
        if enqueue_trend_analysis(paths, tid):
            queued.append(tid)
    return {
        "workspace_id": ws_id,
        "reset_count": reset_count,
        "queued_ids": queued,
        "queued_count": len(queued),
    }
