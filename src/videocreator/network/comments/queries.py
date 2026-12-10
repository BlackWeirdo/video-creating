"""Read queries for `comment_replies` and `comment_fetch_error:*` notices."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one
from videocreator.network.comments import (
    COMMENT_FETCH_ERROR_PREFIX,
    COMMENT_STATUSES,
)


def get_comment(db_file: Path, comment_id: int) -> dict[str, Any] | None:
    return query_one(
        db_file,
        """
        SELECT
            cr.*,
            a.name AS account_name,
            a.external_id AS account_external_id,
            p.permalink AS post_permalink,
            p.external_post_id,
            w.name AS workspace_name
        FROM comment_replies cr
        JOIN accounts a ON a.id = cr.account_id
        JOIN posts p ON p.id = cr.post_id
        JOIN workspaces w ON w.id = cr.workspace_id
        WHERE cr.id = ?
        """,
        (int(comment_id),),
    )


def list_comments(
    db_file: Path,
    *,
    workspace_id: int | None = None,
    status: str | None = "drafted",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Lists comments joined with post permalink, account name, and workspace name."""
    where_parts: list[str] = []
    params: list[Any] = []
    if workspace_id is not None:
        where_parts.append("cr.workspace_id = ?")
        params.append(int(workspace_id))
    if status is not None and status != "all" and status != "":
        if status not in COMMENT_STATUSES:
            raise ValueError(f"Trạng thái bình luận không hợp lệ: '{status}'.")
        where_parts.append("cr.status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
    params.append(max(1, min(int(limit), 200)))

    return query_all(
        db_file,
        f"""
        SELECT
            cr.*,
            a.name AS account_name,
            p.permalink AS post_permalink,
            p.external_post_id,
            w.name AS workspace_name
        FROM comment_replies cr
        JOIN accounts a ON a.id = cr.account_id
        JOIN posts p ON p.id = cr.post_id
        JOIN workspaces w ON w.id = cr.workspace_id
        {where_sql}
        ORDER BY cr.id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def list_comment_fetch_errors(
    db_file: Path,
    *,
    workspace_id: int | None = None,
) -> list[dict[str, Any]]:
    """Lists active `comment_fetch_error:<account_id>` notices recorded in `settings`."""
    rows = query_all(
        db_file,
        "SELECT key, value FROM settings WHERE key LIKE ?",
        (f"{COMMENT_FETCH_ERROR_PREFIX}%",),
    )
    if not rows:
        return []
    acc_ids: list[int] = []
    msg_by_id: dict[int, str] = {}
    for r in rows:
        suffix = str(r["key"])[len(COMMENT_FETCH_ERROR_PREFIX) :]
        if suffix.isdigit() and str(r.get("value") or "").strip():
            aid = int(suffix)
            acc_ids.append(aid)
            msg_by_id[aid] = str(r["value"]).strip()
    if not acc_ids:
        return []

    placeholders = ", ".join("?" for _ in acc_ids)
    sql = f"""
        SELECT a.id AS account_id, a.platform, a.name AS account_name, a.workspace_id, w.name AS workspace_name
        FROM accounts a
        JOIN workspaces w ON w.id = a.workspace_id
        WHERE a.id IN ({placeholders})
    """
    params: list[Any] = list(acc_ids)
    if workspace_id is not None:
        sql += " AND a.workspace_id = ?"
        params.append(int(workspace_id))
    sql += " ORDER BY a.id ASC"

    acc_rows = query_all(db_file, sql, tuple(params))
    return [
        {
            "account_id": int(a["account_id"]),
            "platform": str(a["platform"]),
            "account_name": str(a["account_name"]),
            "workspace_id": int(a["workspace_id"]),
            "workspace_name": str(a["workspace_name"]),
            "message": msg_by_id[int(a["account_id"])],
        }
        for a in acc_rows
    ]


__all__ = [
    "get_comment",
    "list_comment_fetch_errors",
    "list_comments",
]
