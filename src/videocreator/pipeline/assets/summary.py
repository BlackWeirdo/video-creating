"""Read queries and batch progress summaries for `asset_requests`."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from videocreator.db import query_all
from videocreator.db_rows import file_media_url


def list_suggestion_asset_requests(db_file: Path, suggestion_id: int) -> list[dict[str, Any]]:
    """Lists `asset_requests` for `suggestion_id` enriched with each shot's `media_url`."""
    rows = query_all(
        db_file,
        """
        SELECT ar.*, COALESCE(f.path, a.path) AS shot_rel_path
        FROM asset_requests ar
        LEFT JOIN shots s ON ar.shot_id = s.id
        LEFT JOIN footage f ON s.footage_id = f.id
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE ar.suggestion_id = ?
        ORDER BY ar.beat_idx ASC, ar.id ASC
        """,
        (int(suggestion_id),),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        rel = str(r.get("shot_rel_path") or "")
        out.append(
            {
                "id": int(r["id"]),
                "workspace_id": int(r["workspace_id"]),
                "suggestion_id": int(r["suggestion_id"]),
                "beat_idx": int(r["beat_idx"]),
                "role": str(r.get("role") or ""),
                "prompt": str(r.get("prompt") or ""),
                "product_id": int(r["product_id"]) if r.get("product_id") is not None else None,
                "muse_task_id": int(r["muse_task_id"]) if r.get("muse_task_id") is not None else None,
                "papercraft_render_id": (
                    int(r["papercraft_render_id"])
                    if r.get("papercraft_render_id") is not None
                    else None
                ),
                "shot_id": int(r["shot_id"]) if r.get("shot_id") is not None else None,
                "status": str(r.get("status") or "pending"),
                "attempts": int(r.get("attempts") or 0),
                "error": r.get("error"),
                "created_at": str(r.get("created_at") or ""),
                "media_url": file_media_url(rel, empty=None),
            }
        )
    return out


def summarize_asset_requests_by_suggestion(
    db_file: Path, suggestion_ids: list[int]
) -> dict[int, dict[str, int]]:
    """Batch-aggregates scene generation progress counts for `/api/v1/suggestions`."""
    clean_ids = sorted({int(sid) for sid in suggestion_ids if int(sid) > 0})
    if not clean_ids:
        return {}
    placeholders = ", ".join("?" for _ in clean_ids)
    rows = query_all(
        db_file,
        f"""
        SELECT suggestion_id, status, COUNT(*) AS cnt
        FROM asset_requests
        WHERE suggestion_id IN ({placeholders})
        GROUP BY suggestion_id, status
        """,
        clean_ids,
    )
    summary: dict[int, dict[str, int]] = {}
    for r in rows:
        sid = int(r["suggestion_id"])
        st = str(r.get("status") or "pending")
        cnt = int(r["cnt"] or 0)
        bucket = summary.setdefault(
            sid,
            {"total": 0, "ready": 0, "generating": 0, "rejected": 0, "failed": 0},
        )
        bucket["total"] += cnt
        if st == "ready":
            bucket["ready"] += cnt
        elif st in ("pending", "generating"):
            bucket["generating"] += cnt
        elif st == "rejected":
            bucket["rejected"] += cnt
        elif st == "failed":
            bucket["failed"] += cnt
    return summary


__all__ = [
    "list_suggestion_asset_requests",
    "summarize_asset_requests_by_suggestion",
]
