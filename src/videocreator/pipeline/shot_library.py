"""Workspace-scoped shot library queries (`shots` joined with `footage` and `assets`)."""
from __future__ import annotations

from pathlib import Path

from videocreator.db import query_one


def count_workspace_shots(db_file: Path, workspace_id: int) -> int:
    """Count available footage/asset shots belonging to `workspace_id`."""
    row = query_one(
        db_file,
        """
        SELECT COUNT(*) AS c
        FROM shots s
        LEFT JOIN footage f ON s.footage_id = f.id
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
        """,
        (int(workspace_id),),
    )
    return int(row["c"]) if row else 0
