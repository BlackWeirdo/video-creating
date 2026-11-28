"""Cross-promotion pairings and weekly ISO cadence scheduler across channels (WP-4.3, D8–D9)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from videocreator.ai.budget import app_timezone
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now, zone_or_default
from videocreator.workspaces import require_workspace

VALID_CROSS_PROMO_STATUSES: tuple[str, ...] = ("active", "paused", "ended")


def _serialize_cross_promo(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "source_workspace_id": int(row["source_workspace_id"]),
        "source_workspace_name": str(row.get("source_workspace_name") or ""),
        "target_workspace_id": int(row["target_workspace_id"]),
        "target_workspace_name": str(row.get("target_workspace_name") or ""),
        "target_niche": str(row.get("target_niche") or "general"),
        "status": str(row.get("status") or "active"),
        "created_at": str(row.get("created_at") or ""),
    }


def list_cross_promotions(db_file: Path) -> list[dict[str, Any]]:
    """Lists all cross-promotion pairings with source and target workspace metadata."""
    rows = query_all(
        db_file,
        """
        SELECT cp.*,
               sw.name AS source_workspace_name,
               tw.name AS target_workspace_name,
               tw.niche AS target_niche
        FROM cross_promotions cp
        LEFT JOIN workspaces sw ON sw.id = cp.source_workspace_id
        LEFT JOIN workspaces tw ON tw.id = cp.target_workspace_id
        ORDER BY CASE cp.status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END ASC, cp.id DESC
        """,
    )
    return [_serialize_cross_promo(r) for r in rows]


def get_cross_promotion(db_file: Path, cross_promo_id: int) -> dict[str, Any] | None:
    row = query_one(
        db_file,
        """
        SELECT cp.*,
               sw.name AS source_workspace_name,
               tw.name AS target_workspace_name,
               tw.niche AS target_niche
        FROM cross_promotions cp
        LEFT JOIN workspaces sw ON sw.id = cp.source_workspace_id
        LEFT JOIN workspaces tw ON tw.id = cp.target_workspace_id
        WHERE cp.id = ?
        """,
        (int(cross_promo_id),),
    )
    return _serialize_cross_promo(row) if row is not None else None


def create_cross_promotion(
    db_file: Path,
    *,
    source_workspace_id: int,
    target_workspace_id: int,
    actor: str = "api",
) -> dict[str, Any]:
    """Creates an active cross-promotion from `source_workspace_id` to `target_workspace_id` (D8)."""
    if isinstance(source_workspace_id, bool) or not isinstance(source_workspace_id, int) or source_workspace_id <= 0:
        raise ValueError("Kênh nguồn không hợp lệ.")
    if isinstance(target_workspace_id, bool) or not isinstance(target_workspace_id, int) or target_workspace_id <= 0:
        raise ValueError("Kênh đích không hợp lệ.")
    src_id = int(source_workspace_id)
    tgt_id = int(target_workspace_id)
    if src_id == tgt_id:
        raise ValueError("Kênh nguồn và kênh đích phải khác nhau.")

    require_workspace(db_file, src_id)
    require_workspace(db_file, tgt_id)

    try:
        with get_conn(db_file) as conn:
            cur = conn.execute(
                """
                INSERT INTO cross_promotions (source_workspace_id, target_workspace_id, status)
                VALUES (?, ?, 'active')
                """,
                (src_id, tgt_id),
            )
            cp_id = int(cur.lastrowid or 0)
            record_audit(
                conn,
                actor=actor,
                action="cross_promo.created",
                object_type="cross_promotion",
                object_id=cp_id,
                detail=json.dumps(
                    {"source_workspace_id": src_id, "target_workspace_id": tgt_id},
                    ensure_ascii=False,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("Cặp quảng bá chéo giữa hai kênh này đã tồn tại.") from exc

    created = get_cross_promotion(db_file, cp_id)
    assert created is not None
    return created


def update_cross_promotion(
    db_file: Path,
    cross_promo_id: int,
    *,
    status: str,
    actor: str = "api",
) -> dict[str, Any]:
    """Updates cross-promotion status (`active`, `paused`, `ended`) and records audit."""
    cp_id = int(cross_promo_id)
    existing = query_one(
        db_file, "SELECT id, status FROM cross_promotions WHERE id = ?", (cp_id,)
    )
    if existing is None:
        raise LookupError(f"Không tìm thấy đợt quảng bá chéo #{cp_id}")

    clean_status = str(status or "").strip().lower()
    if clean_status not in VALID_CROSS_PROMO_STATUSES:
        raise ValueError(
            f"Trạng thái quảng bá chéo phải thuộc {VALID_CROSS_PROMO_STATUSES}."
        )
    if str(existing["status"]) == "ended" and clean_status != "ended":
        raise ValueError("Đợt quảng bá chéo đã kết thúc, không thể mở lại.")

    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE cross_promotions SET status = ? WHERE id = ?",
            (clean_status, cp_id),
        )
        record_audit(
            conn,
            actor=actor,
            action="cross_promo.updated",
            object_type="cross_promotion",
            object_id=cp_id,
            detail=f"status={clean_status}",
        )

    updated = get_cross_promotion(db_file, cp_id)
    assert updated is not None
    return updated


def due_cross_promotions(
    db_file: Path,
    source_workspace_id: int,
    *,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Returns `active` cross-promotions of `source_workspace_id` not yet generated in the current ISO week (D8)."""
    tz = zone_or_default(app_timezone(db_file))
    local_d = utc_now(now_dt).astimezone(tz).date()
    monday_d = local_d - timedelta(days=local_d.weekday())
    next_monday_d = monday_d + timedelta(days=7)

    week_start_iso = (
        datetime.combine(monday_d, time(0, 0), tzinfo=tz)
        .astimezone(timezone.utc)
        .strftime(UTC_ISO_FORMAT)
    )
    next_week_start_iso = (
        datetime.combine(next_monday_d, time(0, 0), tzinfo=tz)
        .astimezone(timezone.utc)
        .strftime(UTC_ISO_FORMAT)
    )

    rows = query_all(
        db_file,
        """
        SELECT cp.*,
               sw.name AS source_workspace_name,
               tw.name AS target_workspace_name,
               tw.niche AS target_niche
        FROM cross_promotions cp
        JOIN workspaces tw ON tw.id = cp.target_workspace_id
        LEFT JOIN workspaces sw ON sw.id = cp.source_workspace_id
        WHERE cp.source_workspace_id = ?
          AND cp.status = 'active'
          AND COALESCE(tw.archived, 0) = 0
          AND NOT EXISTS (
              SELECT 1 FROM content_items ci
              WHERE ci.cross_promotion_id = cp.id
                AND ci.created_at >= ?
                AND ci.created_at < ?
          )
        ORDER BY cp.id ASC
        """,
        (int(source_workspace_id), week_start_iso, next_week_start_iso),
    )
    return [_serialize_cross_promo(r) for r in rows]
