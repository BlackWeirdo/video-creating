"""Workspace-scoped shot library queries (`shots` joined with `footage` and `assets`)."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one

WORKSPACE_SHOTS_FROM = (
    "FROM shots s "
    "LEFT JOIN footage f ON s.footage_id = f.id "
    "LEFT JOIN assets a ON s.asset_id = a.id"
)
WORKSPACE_SHOT_EXPR = "COALESCE(f.workspace_id, a.workspace_id, 1)"
WORKSPACE_SHOT_WHERE = f"{WORKSPACE_SHOT_EXPR} = ?"


def count_workspace_shots(db_file: Path, workspace_id: int) -> int:
    """Count available footage/asset shots belonging to `workspace_id`."""
    row = query_one(
        db_file,
        f"SELECT COUNT(*) AS c {WORKSPACE_SHOTS_FROM} WHERE {WORKSPACE_SHOT_WHERE}",
        (int(workspace_id),),
    )
    return int(row["c"]) if row else 0


def get_workspace_shot(db_file: Path, shot_id: int) -> dict[str, Any] | None:
    """Fetch one shot joined with its backing footage/asset paths and resolved workspace ID."""
    return query_one(
        db_file,
        f"""
        SELECT s.*,
               f.path AS footage_path,
               a.path AS asset_path,
               a.meta_json AS asset_meta_json,
               COALESCE(f.path, a.path) AS media_path,
               COALESCE(f.workspace_id, a.workspace_id, 1) AS workspace_id,
               COALESCE(f.workspace_id, a.workspace_id, 1) AS ws_id
        {WORKSPACE_SHOTS_FROM}
        WHERE s.id = ?
        """,
        (int(shot_id),),
    )


def list_workspace_shots(
    db_file: Path,
    workspace_id: int,
    *,
    columns: str = "s.*",
    extra_where: str = "",
    params: Sequence[Any] = (),
    order_by: str = "s.id ASC",
) -> list[dict[str, Any]]:
    """List shots belonging to `workspace_id` with optional additional predicates and ordering."""
    where_sql = WORKSPACE_SHOT_WHERE
    if extra_where.strip():
        where_sql = f"{where_sql} AND ({extra_where})"
    order_sql = f" ORDER BY {order_by}" if order_by.strip() else ""
    return query_all(
        db_file,
        f"SELECT {columns} {WORKSPACE_SHOTS_FROM} WHERE {where_sql}{order_sql}",
        [int(workspace_id), *params],
    )
