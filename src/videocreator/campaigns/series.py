"""Recurring series CRUD & local-day cadence scheduler (WP-3.2, D9, D10)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from videocreator.ai.budget import app_timezone
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.timeutil import (
    local_day_start_utc_iso,
    parse_iso_utc,
    utc_now,
    zone_or_default,
)
from videocreator.workspaces import require_workspace

VALID_SERIES_CADENCES: tuple[str, ...] = ("daily", "weekdays", "weekly")
MAX_SERIES_NAME_LEN = 120
MAX_TITLE_TEMPLATE_LEN = 120
ALLOWED_SERIES_PATCH_KEYS: frozenset[str] = frozenset(
    {"name", "format_id", "cadence", "title_template", "enabled"}
)


def _validate_series_name(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Tên series không được để trống.")
    return raw.strip()[:MAX_SERIES_NAME_LEN]


def _validate_cadence(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ValueError("Nhịp series chỉ nhận 'daily', 'weekdays' hoặc 'weekly'.")
    clean = raw.strip().lower()
    if clean not in VALID_SERIES_CADENCES:
        raise ValueError("Nhịp series chỉ nhận 'daily', 'weekdays' hoặc 'weekly'.")
    return clean


def _validate_title_template(raw: Any) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ValueError("Mẫu tiêu đề tập phải là chuỗi văn bản.")
    clean = raw.strip()
    if len(clean) > MAX_TITLE_TEMPLATE_LEN:
        raise ValueError(f"Mẫu tiêu đề tập tối đa {MAX_TITLE_TEMPLATE_LEN} ký tự.")
    if clean and "{n}" not in clean:
        raise ValueError("Mẫu tiêu đề tập phải chứa '{n}' để điền số tập.")
    return clean


def _validate_format_id(db_file: Path, workspace_id: int, raw: Any) -> int | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
        raise ValueError("format_id không hợp lệ.")
    fmt = query_one(
        db_file,
        "SELECT id, workspace_id FROM formats WHERE id = ?",
        (int(raw),),
    )
    if fmt is None or int(fmt["workspace_id"]) != int(workspace_id):
        raise ValueError("Format được chọn không thuộc kênh này.")
    return int(raw)


def _serialize_series(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "workspace_id": int(row["workspace_id"]),
        "name": str(row.get("name") or ""),
        "format_id": int(row["format_id"]) if row.get("format_id") is not None else None,
        "format_name": str(row["format_name"]) if row.get("format_name") else None,
        "cadence": str(row.get("cadence") or "daily"),
        "title_template": str(row.get("title_template") or ""),
        "next_number": int(row.get("next_number") or 1),
        "enabled": bool(row.get("enabled")),
        "created_at": str(row.get("created_at") or ""),
    }


def list_series(db_file: Path, workspace_id: int) -> list[dict[str, Any]]:
    """Lists all recurring series belonging to `workspace_id` ordered by ID ascending."""
    ws_id = int(workspace_id)
    rows = query_all(
        db_file,
        """
        SELECT s.*, f.name AS format_name
        FROM series s
        LEFT JOIN formats f ON f.id = s.format_id
        WHERE s.workspace_id = ?
        ORDER BY s.id ASC
        """,
        (ws_id,),
    )
    return [_serialize_series(r) for r in rows]


def get_series(db_file: Path, series_id: int) -> dict[str, Any] | None:
    """Fetches a single recurring series by ID."""
    row = query_one(
        db_file,
        """
        SELECT s.*, f.name AS format_name
        FROM series s
        LEFT JOIN formats f ON f.id = s.format_id
        WHERE s.id = ?
        """,
        (int(series_id),),
    )
    return _serialize_series(row) if row is not None else None


def create_series(
    db_file: Path,
    workspace_id: int,
    *,
    name: str,
    format_id: int | None = None,
    cadence: str = "daily",
    title_template: str = "",
    actor: str = "api",
) -> dict[str, Any]:
    """Creates a recurring series for `workspace_id` and records an audit entry."""
    ws_id = int(workspace_id)
    require_workspace(db_file, ws_id)

    clean_name = _validate_series_name(name)
    clean_fmt = _validate_format_id(db_file, ws_id, format_id)
    clean_cadence = _validate_cadence(cadence)
    clean_tpl = _validate_title_template(title_template)

    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO series (
                workspace_id, name, format_id, cadence, title_template
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (ws_id, clean_name, clean_fmt, clean_cadence, clean_tpl),
        )
        sid = int(cur.lastrowid or 0)
        record_audit(
            conn,
            actor=actor,
            action="series.created",
            object_type="series",
            object_id=sid,
            detail=json.dumps(
                {
                    "workspace_id": ws_id,
                    "name": clean_name,
                    "format_id": clean_fmt,
                    "cadence": clean_cadence,
                },
                ensure_ascii=False,
            ),
        )

    created = get_series(db_file, sid)
    assert created is not None
    return created


def update_series(
    db_file: Path,
    series_id: int,
    patch: dict[str, Any],
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Updates an existing recurring series (`name`, `format_id`, `cadence`, `title_template`, `enabled`)."""
    sid = int(series_id)
    existing = query_one(db_file, "SELECT * FROM series WHERE id = ?", (sid,))
    if existing is None:
        raise LookupError(f"Không tìm thấy series #{sid}")
    if not isinstance(patch, dict):
        raise ValueError("Dữ liệu cập nhật series phải là object JSON.")

    unknown = sorted(str(k) for k in patch.keys() if k not in ALLOWED_SERIES_PATCH_KEYS)
    if unknown:
        raise ValueError(f"Trường cập nhật series không hợp lệ: {', '.join(unknown)}.")

    ws_id = int(existing["workspace_id"])
    next_name = str(existing["name"])
    if "name" in patch and patch["name"] is not None:
        next_name = _validate_series_name(patch["name"])

    next_fmt = int(existing["format_id"]) if existing.get("format_id") is not None else None
    if "format_id" in patch:
        next_fmt = _validate_format_id(db_file, ws_id, patch["format_id"])

    next_cadence = str(existing["cadence"])
    if "cadence" in patch and patch["cadence"] is not None:
        next_cadence = _validate_cadence(patch["cadence"])

    next_tpl = str(existing.get("title_template") or "")
    if "title_template" in patch:
        next_tpl = _validate_title_template(patch["title_template"])

    next_enabled = int(existing.get("enabled") or 0)
    if "enabled" in patch and patch["enabled"] is not None:
        if not isinstance(patch["enabled"], bool):
            raise ValueError("enabled phải là true hoặc false.")
        next_enabled = 1 if patch["enabled"] else 0

    with get_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE series
            SET name = ?, format_id = ?, cadence = ?, title_template = ?, enabled = ?
            WHERE id = ?
            """,
            (next_name, next_fmt, next_cadence, next_tpl, next_enabled, sid),
        )
        record_audit(
            conn,
            actor=actor,
            action="series.updated",
            object_type="series",
            object_id=sid,
            detail=json.dumps(
                {
                    "name": next_name,
                    "format_id": next_fmt,
                    "cadence": next_cadence,
                    "enabled": bool(next_enabled),
                },
                ensure_ascii=False,
            ),
        )

    updated = get_series(db_file, sid)
    assert updated is not None
    return updated


def delete_series(db_file: Path, series_id: int, *, actor: str = "api") -> None:
    """Deletes a recurring series and records an audit entry."""
    sid = int(series_id)
    existing = query_one(db_file, "SELECT id, name FROM series WHERE id = ?", (sid,))
    if existing is None:
        raise LookupError(f"Không tìm thấy series #{sid}")

    with get_conn(db_file) as conn:
        conn.execute("DELETE FROM series WHERE id = ?", (sid,))
        record_audit(
            conn,
            actor=actor,
            action="series.deleted",
            object_type="series",
            object_id=sid,
            detail=str(existing.get("name") or ""),
        )


def render_episode_title(title_template: str, next_number: int) -> str:
    """Substitutes `{n}` with `next_number` when `title_template` is configured."""
    clean = str(title_template or "").strip()
    if not clean:
        return ""
    return clean.replace("{n}", str(int(next_number)))


def due_series(
    db_file: Path,
    workspace_id: int,
    *,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Returns enabled series of `workspace_id` due today that have no item created today yet (D9)."""
    ws_id = int(workspace_id)
    tz_name = app_timezone(db_file)
    tz = zone_or_default(tz_name)
    now_utc = utc_now(now_dt)
    local_now = now_utc.astimezone(tz)
    local_wd = local_now.weekday()  # Mon=0 .. Sun=6

    day_start = local_day_start_utc_iso(tz_name, now_dt=now_utc)
    next_day_start = local_day_start_utc_iso(
        tz_name, now_dt=now_utc + timedelta(days=1)
    )

    rows = query_all(
        db_file,
        """
        SELECT s.*, f.name AS format_name
        FROM series s
        LEFT JOIN formats f ON f.id = s.format_id
        WHERE s.workspace_id = ?
          AND s.enabled = 1
          AND NOT EXISTS (
              SELECT 1 FROM content_items ci
              WHERE ci.series_id = s.id
                AND ci.created_at >= ?
                AND ci.created_at < ?
          )
        ORDER BY s.id ASC
        """,
        (ws_id, day_start, next_day_start),
    )

    out: list[dict[str, Any]] = []
    for row in rows:
        cadence = str(row.get("cadence") or "daily").strip().lower()
        if cadence == "daily":
            out.append(_serialize_series(row))
        elif cadence == "weekdays":
            if local_wd < 5:
                out.append(_serialize_series(row))
        elif cadence == "weekly":
            created_utc = parse_iso_utc(row.get("created_at"))
            if created_utc is not None and created_utc.astimezone(tz).weekday() == local_wd:
                out.append(_serialize_series(row))
    return out
