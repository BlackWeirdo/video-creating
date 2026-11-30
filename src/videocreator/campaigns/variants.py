"""Hook variant group tracking and winner selection for promo items (WP-4.2, D5–D7)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from videocreator.approvals import (
    campaign_quiet_mode,
    try_autopilot_approve,
    validate_video_policy_for_approval,
)
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.state import transition
from videocreator.tg.approval_notify import notify_pending
from videocreator.timeutil import utc_now_iso

VARIANT_IN_FLIGHT_STATUSES: tuple[str, ...] = (
    "planned",
    "rendering",
    "rendered",
    "scoring",
)
_ALREADY_APPROVED_STATUSES: tuple[str, ...] = (
    "approved",
    "scheduled",
    "posted",
    "partially_posted",
)


def variant_group(db_file: Path, suggestion_id: int) -> list[dict[str, Any]]:
    """Returns all non-superseded videos belonging to `suggestion_id`, ordered by `id ASC` (D6)."""
    return query_all(
        db_file,
        """
        SELECT id, workspace_id, suggestion_id, status, quality_score, qc_json, error
        FROM videos
        WHERE suggestion_id = ? AND status != 'superseded'
        ORDER BY id ASC
        """,
        (int(suggestion_id),),
    )


def variant_group_pending(db_file: Path, video_id: int) -> bool:
    """Returns True when `video_id` belongs to an unresolved multi-variant campaign item (D6)."""
    row = query_one(
        db_file,
        """
        SELECT v.suggestion_id, ci.chosen_video_id
        FROM videos v
        JOIN content_items ci
          ON (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id)
          OR ci.video_id = v.id
          OR ci.chosen_video_id = v.id
        JOIN campaigns c ON c.id = ci.campaign_id
        WHERE v.id = ?
        ORDER BY ci.id DESC
        LIMIT 1
        """,
        (int(video_id),),
    )
    if row is None or row.get("suggestion_id") is None:
        return False
    if row.get("chosen_video_id") is not None:
        return False
    cnt_row = query_one(
        db_file,
        "SELECT COUNT(*) AS c FROM videos WHERE suggestion_id = ? AND status != 'superseded'",
        (int(row["suggestion_id"]),),
    )
    return int((cnt_row or {}).get("c") or 0) > 1


def follow_chosen_video(db_file: Path, chosen_video_id: int) -> dict[str, Any] | None:
    """Follows `supersedes_id` if `chosen_video_id` was redone (`superseded`), returning the active successor (A2).

    When walking forward hits a dead end with no non-superseded descendant, walks backward from
    `chosen_video_id` along `supersedes_id` (up to 10 steps) and returns the nearest non-superseded ancestor.
    """
    cur = query_one(
        db_file,
        "SELECT id, status, error FROM videos WHERE id = ?",
        (int(chosen_video_id),),
    )
    if cur is None:
        return None
    if str(cur.get("status") or "") != "superseded":
        return cur
    cur_id = int(cur["id"])
    for _ in range(10):
        nxt = query_one(
            db_file,
            "SELECT id, status, error FROM videos WHERE supersedes_id = ? ORDER BY id DESC LIMIT 1",
            (cur_id,),
        )
        if nxt is None:
            break
        if str(nxt.get("status") or "") != "superseded":
            return nxt
        cur_id = int(nxt["id"])

    back_id = int(cur["id"])
    for _ in range(10):
        parent = query_one(
            db_file,
            """
            SELECT p.id, p.status, p.error
            FROM videos c
            JOIN videos p ON p.id = c.supersedes_id
            WHERE c.id = ?
            """,
            (back_id,),
        )
        if parent is None:
            return None
        if str(parent.get("status") or "") != "superseded":
            return parent
        back_id = int(parent["id"])
    return None


def _supersede_siblings(
    db_file: Path,
    pending_videos: list[dict[str, Any]],
    *,
    chosen_id: int,
    content_item_id: int,
) -> None:
    for loser in pending_videos:
        loser_id = int(loser["id"])
        if loser_id == chosen_id:
            continue
        won = transition(
            db_file,
            loser_id,
            "superseded",
            expected_from="pending_approval",
            actor="conductor",
        )
        if won:
            with get_conn(db_file) as conn:
                record_audit(
                    conn,
                    actor="conductor",
                    action="video.variant_superseded",
                    object_type="video",
                    object_id=loser_id,
                    detail=f"content_item={content_item_id} chosen={chosen_id}",
                )


def resolve_variant_group(
    paths: AppPaths,
    content_item_id: int,
    *,
    now_dt: datetime | None = None,
) -> int | None:
    """Resolves a finished variant group for `content_item_id` per D6 and runs autopilot/notify on the winner."""
    cid_item = int(content_item_id)
    item = query_one(
        paths.db_file,
        "SELECT id, suggestion_id, chosen_video_id FROM content_items WHERE id = ?",
        (cid_item,),
    )
    if item is None or item.get("suggestion_id") is None:
        return None
    if item.get("chosen_video_id") is not None:
        return int(item["chosen_video_id"])

    group = variant_group(paths.db_file, int(item["suggestion_id"]))
    if any(str(v.get("status") or "") in VARIANT_IN_FLIGHT_STATUSES for v in group):
        return None

    pending_videos = [
        v for v in group if str(v.get("status") or "") == "pending_approval"
    ]
    already_decided = [
        v for v in group if str(v.get("status") or "") in _ALREADY_APPROVED_STATUSES
    ]
    if already_decided:
        chosen_id = int(already_decided[0]["id"])
        _supersede_siblings(
            paths.db_file,
            pending_videos,
            chosen_id=chosen_id,
            content_item_id=cid_item,
        )
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE content_items SET chosen_video_id = ?, video_id = ?, updated_at = ? WHERE id = ?",
                (chosen_id, chosen_id, utc_now_iso(now_dt), cid_item),
            )
        return chosen_id

    if not pending_videos:
        return None

    def _passes_gates(v_row: dict[str, Any]) -> bool:
        vid = int(v_row["id"])
        qc = loads_or(v_row.get("qc_json"), {})
        if not isinstance(qc, dict) or qc.get("passed") is not True:
            return False
        if evaluate_hard_gates(paths, vid):
            return False
        if validate_video_policy_for_approval(paths.db_file, vid):
            return False
        return True

    passing = [v for v in pending_videos if _passes_gates(v)]
    candidates = passing or pending_videos
    chosen_row = min(
        candidates,
        key=lambda v: (
            -(float(v["quality_score"]) if v.get("quality_score") is not None else -1.0),
            int(v["id"]),
        ),
    )
    chosen_id = int(chosen_row["id"])

    _supersede_siblings(
        paths.db_file,
        pending_videos,
        chosen_id=chosen_id,
        content_item_id=cid_item,
    )

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE content_items SET chosen_video_id = ?, video_id = ?, updated_at = ? WHERE id = ?",
            (chosen_id, chosen_id, utc_now_iso(now_dt), cid_item),
        )

    approved = try_autopilot_approve(paths, chosen_id, now_dt=now_dt)
    if not approved and not campaign_quiet_mode(paths.db_file, chosen_id):
        notify_pending(paths, chosen_id)
    return chosen_id
