"""Papercraft render completion hook and stale papercraft request reconciliation."""
from __future__ import annotations

import logging
from pathlib import Path

from videocreator.db import get_conn, query_all
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND
from videocreator.papercraft.store import get_papercraft_render
from videocreator.paths import AppPaths
from videocreator.pipeline.assets.planning import finalize_suggestion_assets_into_plan

logger = logging.getLogger("videocreator.pipeline.asset_resolver")


def on_papercraft_render_finished(paths: AppPaths, render_id: int) -> None:
    """Updates all `generating` `asset_requests` attached to `render_id` and finalizes affected suggestions (D9)."""
    rid = int(render_id or 0)
    if rid <= 0:
        return

    reqs = query_all(
        paths.db_file,
        """
        SELECT id, suggestion_id
        FROM asset_requests
        WHERE papercraft_render_id = ? AND status = 'generating'
        ORDER BY id ASC
        """,
        (rid,),
    )
    if not reqs:
        return

    render = get_papercraft_render(paths.db_file, rid)
    r_status = str((render or {}).get("status") or "")
    raw_shot_id = (render or {}).get("shot_id")

    if r_status == "succeeded" and raw_shot_id is not None:
        shot_id = int(raw_shot_id)
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                UPDATE asset_requests
                SET shot_id = ?, status = 'ready', error = NULL
                WHERE papercraft_render_id = ? AND status = 'generating'
                """,
                (shot_id, rid),
            )
    else:
        raw_err = str((render or {}).get("error") or "").strip()
        err = (raw_err or f"Lượt cảnh giấy #{rid} không thành công")[:500]
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                UPDATE asset_requests
                SET status = 'failed', error = ?
                WHERE papercraft_render_id = ? AND status = 'generating'
                """,
                (err, rid),
            )

    affected_suggestions = list(dict.fromkeys(int(r["suggestion_id"]) for r in reqs))
    for sug_id in affected_suggestions:
        finalize_suggestion_assets_into_plan(paths, sug_id)


def list_stale_papercraft_render_ids(db_file: Path) -> list[int]:
    """Returns papercraft render IDs referenced by `generating` requests whose render is terminal or lacks an active job (D10)."""
    rows = query_all(
        db_file,
        """
        SELECT DISTINCT ar.papercraft_render_id AS render_id
        FROM asset_requests ar
        LEFT JOIN papercraft_renders pr ON pr.id = ar.papercraft_render_id
        WHERE ar.status = 'generating'
          AND ar.papercraft_render_id IS NOT NULL
          AND (
              pr.id IS NULL
              OR pr.status IN ('succeeded', 'failed')
              OR NOT EXISTS (
                  SELECT 1
                  FROM jobs j
                  WHERE j.kind = ?
                    AND j.ref_id = ar.papercraft_render_id
                    AND j.status IN ('queued', 'running', 'waiting_quota')
              )
          )
        ORDER BY ar.papercraft_render_id ASC
        """,
        (PAPERCRAFT_JOB_KIND,),
    )
    return [int(r["render_id"]) for r in rows if r.get("render_id") is not None]


def reconcile_stale_papercraft_requests(paths: AppPaths, render_ids: list[int]) -> int:
    """Re-runs `on_papercraft_render_finished` for stale papercraft renders still referenced by `generating` requests (D10)."""
    if not render_ids:
        return 0
    currently_stale = set(list_stale_papercraft_render_ids(paths.db_file))
    processed = 0
    for raw_rid in render_ids:
        rid = int(raw_rid)
        if rid not in currently_stale:
            continue
        try:
            on_papercraft_render_finished(paths, rid)
            processed += 1
        except Exception as exc:
            logger.error(
                "Failed to reconcile stale papercraft asset request(s) for render #%d: %s",
                rid,
                exc,
                exc_info=True,
            )
    return processed


__all__ = [
    "list_stale_papercraft_render_ids",
    "on_papercraft_render_finished",
    "reconcile_stale_papercraft_requests",
]
