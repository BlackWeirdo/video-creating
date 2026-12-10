"""Muse Gateway downstream hook, product fidelity retry, and stale task reconciliation."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from videocreator.ai import AIProvider
from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.muse_gateway.refs import validate_muse_refs_policy
from videocreator.muse_gateway.store import create_muse_task, get_muse_task
from videocreator.paths import AppPaths
from videocreator.pipeline.assets import (
    ASSET_RESOLVER_PURPOSE,
    FIDELITY_UNCHECKED_PREFIX,
    MAX_FIDELITY_ATTEMPTS,
)
from videocreator.pipeline.assets.planning import finalize_suggestion_assets_into_plan
from videocreator.pipeline.fidelity import check_product_fidelity
from videocreator.catalog.products import get_product

logger = logging.getLogger("videocreator.pipeline.asset_resolver")


def _enqueue_fidelity_retry_task(
    paths: AppPaths,
    req_row: dict[str, Any],
    task_row: dict[str, Any],
    reason: str,
) -> int | None:
    """Queues at most one retry `muse_task` with an augmented prompt explaining the fidelity mismatch."""
    req_id = int(req_row["id"])
    ws_id = int(req_row["workspace_id"])
    suggestion_id = int(req_row["suggestion_id"])
    pid = int(req_row["product_id"])
    next_attempts = int(req_row.get("attempts") or 1) + 1

    prod = get_product(paths.db_file, pid)
    if prod is None or not prod.get("images"):
        return None
    prod_refs = [{"type": "product", "id": pid, "path": str(prod["images"][0]).strip()}]
    validate_muse_refs_policy(paths, workspace_id=ws_id, refs=prod_refs, actor="fidelity_retry")

    base_prompt = str(req_row.get("prompt") or task_row.get("prompt") or "").strip()
    retry_prompt = (
        f"{base_prompt} "
        f"[Product fidelity correction — previous attempt rejected because: {reason[:200]}. "
        f"Strictly preserve the exact shape, proportions, color, and material of the attached reference product image.]"
    )[:900]

    prev_params = dict(task_row.get("params") or {})
    cfg = load_settings(paths.config_file).muse_gateway
    chosen_model = str(task_row.get("model") or cfg.default_video_model or "muse-video")

    new_task = create_muse_task(
        paths.db_file,
        workspace_id=ws_id,
        kind="video",
        model=chosen_model,
        purpose=ASSET_RESOLVER_PURPOSE,
        ref_type="suggestion",
        ref_id=suggestion_id,
        prompt=retry_prompt,
        params={
            "duration": int(prev_params.get("duration") or 5),
            "ratio": str(prev_params.get("ratio") or "9:16"),
            "new_chat": True,
            "beat_idx": int(req_row["beat_idx"]),
            "asset_request_id": req_id,
            "fidelity_retry": True,
        },
        refs=prod_refs,
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            UPDATE asset_requests
            SET muse_task_id = ?, attempts = ?, prompt = ?
            WHERE id = ?
            """,
            (int(new_task["id"]), next_attempts, retry_prompt, req_id),
        )
        record_audit(
            conn,
            actor="fidelity_check",
            action="asset_resolver.fidelity_retried",
            object_type="asset_request",
            object_id=req_id,
            detail=f"attempt={next_attempts} new_task={new_task['id']} reason={reason[:140]}",
        )
    return int(new_task["id"])


def _handle_fidelity_rejection(
    paths: AppPaths,
    *,
    req_row: dict[str, Any],
    task_row: dict[str, Any],
    shot_id: int,
    reason: str,
) -> bool:
    """Records fidelity rejection and queues one retry when eligible. Returns True if retry is in flight."""
    req_id = int(req_row["id"])
    attempts = int(req_row.get("attempts") or 1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            UPDATE assets
            SET meta_json = json_set(COALESCE(meta_json, '{}'), '$.fidelity_rejected', json('true'))
            WHERE id = (SELECT asset_id FROM shots WHERE id = ?)
            """,
            (shot_id,),
        )
        conn.execute(
            "UPDATE shots SET quality = 1, has_product = 0, product_ids_json = '[]' WHERE id = ?",
            (shot_id,),
        )
        conn.execute(
            "UPDATE asset_requests SET shot_id = ?, status = 'rejected', error = ? WHERE id = ?",
            (shot_id, reason[:500], req_id),
        )
        record_audit(
            conn,
            actor="fidelity_check",
            action="asset_resolver.fidelity_rejected",
            object_type="asset_request",
            object_id=req_id,
            detail=f"shot={shot_id} attempt={attempts} reason={reason[:160]}",
        )
    if attempts < MAX_FIDELITY_ATTEMPTS:
        try:
            retry_tid = _enqueue_fidelity_retry_task(paths, req_row, task_row, reason)
        except Exception as exc:
            retry_tid = None
            combined_err = f"{reason[:280]} | retry_failed: {str(exc)[:200]}"[:500]
            logger.error(
                "Failed to enqueue fidelity retry task for request #%d (shot #%d): %s",
                req_id,
                shot_id,
                exc,
            )
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE asset_requests SET status = 'rejected', error = ? WHERE id = ?",
                    (combined_err, req_id),
                )
                record_audit(
                    conn,
                    actor="fidelity_check",
                    action="asset_resolver.fidelity_retry_failed",
                    object_type="asset_request",
                    object_id=req_id,
                    detail=f"shot={shot_id} err={str(exc)[:160]}",
                )
        if retry_tid is not None:
            return True
    return False


def _handle_succeeded_muse_shot(
    paths: AppPaths,
    *,
    req_row: dict[str, Any],
    task_row: dict[str, Any],
    vision_provider: AIProvider | None,
) -> bool:
    """Evaluates product fidelity on a succeeded Muse shot and updates `asset_requests`. Returns True to finalize."""
    req_id = int(req_row["id"])
    shot_id = int(task_row["shot_id"])
    pid = int(req_row["product_id"]) if req_row.get("product_id") is not None else None
    if pid is not None:
        try:
            passed, reason = check_product_fidelity(
                paths,
                shot_id,
                pid,
                vision_provider=vision_provider,
            )
        except Exception as exc:
            err_msg = f"{FIDELITY_UNCHECKED_PREFIX} {str(exc)[:300]}"
            logger.warning(
                "Product fidelity check failed on shot #%d (request #%d); keeping shot for manual review: %s",
                shot_id,
                req_id,
                exc,
            )
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE asset_requests SET shot_id = ?, status = 'ready', error = ? WHERE id = ?",
                    (shot_id, err_msg, req_id),
                )
                record_audit(
                    conn,
                    actor="fidelity_check",
                    action="asset_resolver.fidelity_unchecked",
                    object_type="asset_request",
                    object_id=req_id,
                    detail=f"shot={shot_id} err={str(exc)[:160]}",
                )
            return True

        if not passed:
            retry_in_flight = _handle_fidelity_rejection(
                paths,
                req_row=req_row,
                task_row=task_row,
                shot_id=shot_id,
                reason=reason,
            )
            return not retry_in_flight

    with get_conn(paths.db_file) as conn:
        if pid is not None:
            conn.execute(
                "UPDATE shots SET has_product = 1, product_ids_json = ? WHERE id = ?",
                (json.dumps([pid]), shot_id),
            )
        conn.execute(
            "UPDATE asset_requests SET shot_id = ?, status = 'ready', error = NULL WHERE id = ?",
            (shot_id, req_id),
        )
    return True


def on_muse_task_finished(
    paths: AppPaths,
    task_row: dict[str, Any],
    *,
    vision_provider: AIProvider | None = None,
) -> None:
    """Downstream hook updating `asset_requests`, running fidelity check, and enqueueing `plan`."""
    if str(task_row.get("purpose") or "") != ASSET_RESOLVER_PURPOSE:
        return
    task_id = int(task_row.get("id") or 0)
    if task_id <= 0:
        return

    req_row = query_one(
        paths.db_file,
        "SELECT * FROM asset_requests WHERE muse_task_id = ?",
        (task_id,),
    )
    if req_row is None:
        return

    req_id = int(req_row["id"])
    suggestion_id = int(req_row["suggestion_id"])
    t_status = str(task_row.get("status") or "")

    if t_status == "succeeded" and task_row.get("shot_id") is not None:
        should_finalize = _handle_succeeded_muse_shot(
            paths,
            req_row=req_row,
            task_row=task_row,
            vision_provider=vision_provider,
        )
        if not should_finalize:
            return
    elif t_status in ("failed", "cancelled"):
        err = str(task_row.get("error") or f"Muse task {t_status}")[:500]
        next_status = "rejected" if str(req_row.get("status") or "") == "rejected" else "failed"
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE asset_requests SET status = ?, error = ? WHERE id = ?",
                (next_status, err, req_id),
            )
    else:
        return

    finalize_suggestion_assets_into_plan(paths, suggestion_id)


def list_stale_asset_request_task_ids(db_file: Path) -> list[int]:
    """Returns terminal `asset_resolver` Muse task IDs still referenced by `generating` asset requests."""
    rows = query_all(
        db_file,
        """
        SELECT DISTINCT mt.id
        FROM asset_requests ar
        JOIN muse_tasks mt ON mt.id = ar.muse_task_id
        WHERE ar.status = 'generating'
          AND mt.purpose = ?
          AND mt.status IN ('succeeded', 'failed', 'cancelled')
        ORDER BY mt.id ASC
        """,
        (ASSET_RESOLVER_PURPOSE,),
    )
    return [int(r["id"]) for r in rows]


def reconcile_stale_asset_requests(paths: AppPaths, task_ids: list[int]) -> int:
    """Re-runs `on_muse_task_finished` for stale terminal tasks that still have `generating` requests."""
    processed = 0
    for raw_tid in task_ids:
        tid = int(raw_tid)
        task_row = get_muse_task(paths.db_file, tid)
        if task_row is None:
            continue
        still_generating = query_one(
            paths.db_file,
            """
            SELECT 1 AS c
            FROM asset_requests
            WHERE muse_task_id = ? AND status = 'generating'
            LIMIT 1
            """,
            (tid,),
        )
        if still_generating is None:
            continue
        try:
            on_muse_task_finished(paths, task_row)
            processed += 1
        except Exception as exc:
            logger.error(
                "Failed to reconcile stale asset request for Muse task #%d: %s",
                tid,
                exc,
                exc_info=True,
            )
    return processed


__all__ = [
    "list_stale_asset_request_task_ids",
    "on_muse_task_finished",
    "reconcile_stale_asset_requests",
]
