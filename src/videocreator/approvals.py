"""Atomic video approval and rejection service shared by Web UI and Telegram Bot (Phase 06)."""
from __future__ import annotations

from collections import Counter
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from videocreator.config import ScheduleConfig, load_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.posting.slots import assign_auto_slots_for_video, default_target_account_ids
from videocreator.state import InvalidTransitionError, transition

_CAMPAIGN_AUTOPILOT_LOCK = threading.Lock()

REJECT_REASON_LABELS: dict[str, str] = {
    "boring_hook": "Mở đầu nhạt / không giữ chân",
    "wrong_product": "Sai hoặc thiếu sản phẩm",
    "ugly_visual": "Hình xấu / nền tạm / mờ",
    "bad_voice": "Giọng đọc chưa tự nhiên",
    "wrong_text": "Lời thoại / phụ đề sai hoặc rối",
    "off_trend": "Chưa bám nhịp xu hướng",
    "off_brand": "Lệch phong cách kênh",
    "other": "Lý do khác",
}
REJECT_REASON_CODES: tuple[str, ...] = tuple(REJECT_REASON_LABELS.keys())
LEGACY_TG_NO_REASON = "Loại qua Telegram"


def format_reject_reason(
    reason: str | None = None,
    *,
    reason_code: str | None = None,
    note: str | None = None,
) -> str | None:
    """Formats structured rejection into `code:ghi chú` (or `code` when note is empty),
    while preserving legacy free-text reasons when `reason_code` is omitted."""
    if reason_code is not None and str(reason_code).strip():
        code = str(reason_code).strip().lower()
        if code not in REJECT_REASON_LABELS:
            raise ValueError(f"Mã lý do từ chối không hợp lệ: '{reason_code}'")
        raw_note = note if note is not None else (reason or "")
        clean_note = str(raw_note).strip()[:300]
        return f"{code}:{clean_note}" if clean_note else code

    clean_reason = str(reason or "").strip()
    if note is not None and str(note).strip():
        clean_note = str(note).strip()[:300]
        if clean_reason.lower() in REJECT_REASON_LABELS:
            return f"{clean_reason.lower()}:{clean_note}"
        clean_reason = f"{clean_reason}: {clean_note}" if clean_reason else clean_note

    if not clean_reason:
        return None

    head, sep, tail = clean_reason.partition(":")
    if sep and head.strip().lower() in REJECT_REASON_LABELS:
        return f"{head.strip().lower()}:{tail.strip()[:300]}" if tail.strip() else head.strip().lower()
    if clean_reason.lower() in REJECT_REASON_LABELS:
        return clean_reason.lower()
    return clean_reason[:300]


def parse_reject_reason(raw: str | None) -> tuple[str, str]:
    """Splits a stored `videos.reject_reason` into `(code, note)`."""
    clean = str(raw or "").strip()
    if not clean:
        return ("other", "")
    head, sep, tail = clean.partition(":")
    cand = head.strip().lower()
    if sep and cand in REJECT_REASON_LABELS:
        return (cand, tail.strip())
    if clean.lower() in REJECT_REASON_LABELS:
        return (clean.lower(), "")
    return ("other", clean)


def recent_feedback_hint(db_file: Path, workspace_id: int, limit: int = 10) -> str:
    """Summarizes the latest `limit` rejection reasons in `workspace_id` for planner and scorer prompts."""
    cap = max(1, int(limit))
    rows = query_all(
        db_file,
        """
        SELECT reject_reason
        FROM videos
        WHERE workspace_id = ?
          AND status = 'rejected'
          AND reject_reason IS NOT NULL
          AND TRIM(reject_reason) != ''
          AND TRIM(reject_reason) != ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (int(workspace_id), LEGACY_TG_NO_REASON, cap),
    )
    if not rows:
        return ""

    counts: Counter[str] = Counter()
    notes_by_code: dict[str, list[str]] = {}
    ordered_codes: list[str] = []
    for r in rows:
        raw_reason = str(r.get("reject_reason") or "").strip()
        if not raw_reason or raw_reason == LEGACY_TG_NO_REASON:
            continue
        code, note = parse_reject_reason(raw_reason)
        if code not in counts:
            ordered_codes.append(code)
        counts[code] += 1
        clean_note = note.replace("<<<", "").replace(">>>", "").strip()
        if clean_note:
            bucket = notes_by_code.setdefault(code, [])
            if clean_note not in bucket and len(bucket) < 2:
                bucket.append(clean_note[:80])

    parts: list[str] = []
    for code in ordered_codes:
        label = REJECT_REASON_LABELS.get(code, code)
        cnt = counts[code]
        notes = notes_by_code.get(code) or []
        note_str = f" ({'; '.join(notes)})" if notes else ""
        parts.append(f"{code} [{cnt}x - {label}]{note_str}")
    return ", ".join(parts)


def validate_video_policy_for_approval(db_file: Path, video_id: int) -> list[str]:
    """Checks workspace `content_policy` (`strict_footage` blocks unverified claims & non-footage product shots)."""
    row = query_one(
        db_file,
        """
        SELECT v.workspace_id, v.unsupported_claims_json, v.plan_json,
               COALESCE(w.content_policy, 'strict_footage') AS content_policy
        FROM videos v
        LEFT JOIN workspaces w ON v.workspace_id = w.id
        WHERE v.id = ?
        """,
        (video_id,),
    )
    if row is None:
        return [f"Video #{video_id} not found"]

    policy = str(row.get("content_policy") or "strict_footage")
    if policy != "strict_footage":
        return []

    violations: list[str] = []
    claims = loads_or(row.get("unsupported_claims_json"), [])
    if isinstance(claims, list) and any(str(c).strip() for c in claims):
        violations.append(
            f"Workspace strict_footage từ chối duyệt: video #{video_id} còn {len(claims)} tuyên bố chưa kiểm chứng"
        )

    plan = loads_or(row.get("plan_json"), {})
    if isinstance(plan, dict):
        if plan.get("ai_generated_product") is True:
            violations.append(
                f"Workspace strict_footage từ chối duyệt: video #{video_id} dùng hình AI cho sản phẩm"
            )
        shot_ids = sorted(
            {
                int(s.get("shot_id") or 0)
                for s in (plan.get("shots") or [])
                if isinstance(s, dict) and int(s.get("shot_id") or 0) > 0
            }
        )
        if shot_ids:
            shots = query_all(
                db_file,
                f"SELECT id, footage_id, has_product FROM shots WHERE id IN ({','.join('?' * len(shot_ids))})",
                shot_ids,
            )
            bad_shots = [
                int(s["id"])
                for s in shots
                if int(s.get("has_product") or 0) == 1 and s.get("footage_id") is None
            ]
            if bad_shots:
                violations.append(
                    f"Workspace strict_footage từ chối duyệt: shot {bad_shots} có sản phẩm nhưng không gắn footage thật"
                )
    return violations


def approve(
    db_file: Path,
    video_id: int,
    *,
    by: str = "ui",
    target_account_ids: list[int] | None = None,
    config_file: Path | None = None,
    now_dt: datetime | None = None,
    auto_schedule: bool | None = None,
    enforce_policy: bool = False,
) -> bool:
    """Atomically transitions `video_id` from `pending_approval` to `approved` (and `scheduled` if auto-slot is enabled).

    `enforce_policy=True` rejects videos violating `strict_footage` (used by `bulk_approve` & `autopilot`).
    """
    row = query_one(db_file, "SELECT status FROM videos WHERE id = ?", (video_id,))
    if row is None:
        raise LookupError(f"Video #{video_id} not found")
    cur_status = str(row["status"])
    if cur_status in ("approved", "rejected", "scheduled", "posted", "partially_posted"):
        return False
    if cur_status != "pending_approval":
        raise InvalidTransitionError(
            f"Cannot approve video #{video_id} from status '{cur_status}' (must be 'pending_approval')"
        )

    if enforce_policy:
        violations = validate_video_policy_for_approval(db_file, video_id)
        if violations:
            raise ValueError("; ".join(violations))

    won = transition(
        db_file,
        video_id,
        "approved",
        expected_from="pending_approval",
        actor=by,
        approved_by=by,
    )
    if won and now_dt is not None:
        from videocreator.timeutil import utc_now_iso

        with get_conn(db_file) as conn:
            conn.execute(
                "UPDATE videos SET approved_at = ? WHERE id = ?",
                (utc_now_iso(now_dt), video_id),
            )
    if won and target_account_ids is not None:
        clean_acc = sorted({int(a) for a in target_account_ids if int(a) > 0})
        with get_conn(db_file) as conn:
            conn.execute(
                "UPDATE videos SET target_accounts_json = ? WHERE id = ?",
                (json.dumps(clean_acc), video_id),
            )

    if won:
        sched_cfg = (
            load_settings(config_file).schedule
            if (config_file is not None and config_file.exists())
            else ScheduleConfig()
        )
        should_auto = sched_cfg.auto if auto_schedule is None else auto_schedule
        if should_auto:
            assign_auto_slots_for_video(
                db_file,
                video_id,
                config_file=config_file,
                account_ids=target_account_ids,
                now_dt=now_dt,
                actor=by,
            )
    return won


def reject(
    db_file: Path,
    video_id: int,
    *,
    by: str = "ui",
    reason: str | None = None,
    reason_code: str | None = None,
    note: str | None = None,
) -> bool:
    """Atomically transitions `video_id` from `pending_approval` to `rejected`."""
    formatted_reason = format_reject_reason(reason, reason_code=reason_code, note=note)
    row = query_one(db_file, "SELECT status FROM videos WHERE id = ?", (video_id,))
    if row is None:
        raise LookupError(f"Video #{video_id} not found")
    cur_status = str(row["status"])
    if cur_status in ("approved", "rejected", "scheduled", "posted", "partially_posted"):
        return False
    if cur_status != "pending_approval":
        raise InvalidTransitionError(
            f"Cannot reject video #{video_id} from status '{cur_status}' (must be 'pending_approval')"
        )

    return transition(
        db_file,
        video_id,
        "rejected",
        expected_from="pending_approval",
        actor=by,
        approved_by=by,
        reject_reason=formatted_reason,
    )


def post_now(
    db_file: Path,
    video_id: int,
    *,
    by: str = "ui",
    now_dt: datetime | None = None,
) -> list[int]:
    """Approves `video_id` (if `pending_approval`) and schedules all target accounts for immediate publishing (`scheduled_at = now`)."""
    from videocreator.posting.service import schedule_approved_video
    from videocreator.timeutil import utc_now_iso

    row = query_one(db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if row is None:
        raise LookupError(f"Video #{video_id} not found")

    if str(row["status"]) == "pending_approval":
        approve(db_file, video_id, by=by, auto_schedule=False)

    target_ids = default_target_account_ids(db_file, video_id)
    if not target_ids:
        return []

    now_iso = utc_now_iso(now_dt)
    post_ids = schedule_approved_video(
        db_file,
        video_id,
        account_ids=target_ids,
        scheduled_at_iso=now_iso,
        actor=by,
    )
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE posts SET scheduled_at = ? WHERE video_id = ? AND status = 'scheduled'",
            (now_iso, video_id),
        )
    return post_ids


def bulk_approve(
    db_file: Path,
    video_ids: list[int],
    *,
    by: str = "ui",
    target_account_ids: list[int] | None = None,
    config_file: Path | None = None,
    now_dt: datetime | None = None,
    auto_schedule: bool | None = None,
    enforce_policy: bool = True,
) -> dict[str, Any]:
    """Approves multiple `pending_approval` videos sequentially so auto-slots never collide."""
    approved_ids: list[int] = []
    skipped_ids: list[int] = []
    errors: dict[str, str] = {}

    seen: set[int] = set()
    for raw_id in video_ids:
        vid = int(raw_id)
        if vid <= 0 or vid in seen:
            continue
        seen.add(vid)
        try:
            won = approve(
                db_file,
                vid,
                by=by,
                target_account_ids=target_account_ids,
                config_file=config_file,
                now_dt=now_dt,
                auto_schedule=auto_schedule,
                enforce_policy=enforce_policy,
            )
            if won:
                approved_ids.append(vid)
            else:
                skipped_ids.append(vid)
        except Exception as exc:
            errors[str(vid)] = str(exc)

    return {
        "approved_ids": approved_ids,
        "skipped_ids": skipped_ids,
        "errors": errors,
    }


def resolve_effective_approval_mode(
    db_file: Path, video_id: int
) -> tuple[str, float]:
    """Resolves effective approval mode (`single`|`bulk`|`autopilot`) & min autopilot QC score."""
    row = query_one(
        db_file,
        """
        SELECT v.workspace_id, COALESCE(w.approval_mode, 'single') AS ws_approval_mode
        FROM videos v
        LEFT JOIN workspaces w ON v.workspace_id = w.id
        WHERE v.id = ?
        """,
        (video_id,),
    )
    if row is None:
        return "single", 8.0
    ws_mode = str(row.get("ws_approval_mode") or "single")
    target_ids = default_target_account_ids(db_file, video_id)
    if not target_ids:
        return ws_mode, 8.0

    acc_rows = query_all(
        db_file,
        f"SELECT approval_mode, autopilot_min_score FROM accounts WHERE id IN ({','.join('?' * len(target_ids))})",
        target_ids,
    )
    if not acc_rows:
        return ws_mode, 8.0

    resolved_modes: set[str] = set()
    min_score = 8.0
    for acc in acc_rows:
        raw_mode = str(acc.get("approval_mode") or "inherit")
        eff = ws_mode if raw_mode == "inherit" else raw_mode
        resolved_modes.add(eff)
        if acc.get("autopilot_min_score") is not None:
            min_score = max(min_score, float(acc["autopilot_min_score"]))

    if "single" in resolved_modes:
        return "single", min_score
    if "bulk" in resolved_modes:
        return "bulk", min_score
    if resolved_modes == {"autopilot"}:
        return "autopilot", min_score
    return ws_mode, min_score


def _campaign_row_for_video(db_file: Path, video_id: int) -> dict[str, Any] | None:
    """Returns `{autonomy_level, status}` of the campaign owning `video_id` (`videos.suggestion_id -> content_items -> campaigns`), else `None`."""
    return query_one(
        db_file,
        """
        SELECT c.autonomy_level, c.status
        FROM videos v
        JOIN content_items ci
          ON (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id)
          OR ci.video_id = v.id
        JOIN campaigns c ON c.id = ci.campaign_id
        WHERE v.id = ?
        ORDER BY ci.id DESC
        LIMIT 1
        """,
        (int(video_id),),
    )


def campaign_autonomy_for_video(db_file: Path, video_id: int) -> int | None:
    """Returns `campaigns.autonomy_level` when `video_id` belongs to a campaign, else `None` (D21)."""
    row = _campaign_row_for_video(db_file, video_id)
    if row is None or row.get("autonomy_level") is None:
        return None
    return int(row["autonomy_level"])


def campaign_quiet_mode(db_file: Path, video_id: int) -> bool:
    """Returns True when `video_id` belongs to a level-3 autonomy campaign (digest-only quiet mode, P4-D1)."""
    return campaign_autonomy_for_video(db_file, video_id) == 3


def approval_notify_hold_reason(db_file: Path, video_id: int) -> str | None:
    """Returns a short reason string when per-video Telegram approval notification should be held."""
    from videocreator.campaigns.variants import variant_group_pending

    if variant_group_pending(db_file, video_id):
        return "variant_pending"
    if campaign_quiet_mode(db_file, video_id):
        return "level3_quiet"
    return None


def split_held_videos(
    db_file: Path, video_ids: list[int]
) -> tuple[list[int], list[int]]:
    """Splits `video_ids` into `(sendable, held)` via `approval_notify_hold_reason`, preserving order."""
    sendable: list[int] = []
    held: list[int] = []
    for raw_id in video_ids:
        vid = int(raw_id)
        if approval_notify_hold_reason(db_file, vid) is not None:
            held.append(vid)
        else:
            sendable.append(vid)
    return sendable, held


def count_campaign_autopilot_today(
    db_file: Path,
    workspace_id: int,
    *,
    now_dt: datetime | None = None,
) -> int:
    """Counts workspace videos approved with `approved_by = 'campaign_autopilot'` during the current local day (`app_timezone`, D22)."""
    from datetime import time, timedelta, timezone

    from videocreator.ai.budget import app_timezone
    from videocreator.timeutil import UTC_ISO_FORMAT, utc_now, zone_or_default

    tz = zone_or_default(app_timezone(db_file))
    local_d = utc_now(now_dt).astimezone(tz).date()
    day_start = (
        datetime.combine(local_d, time(0, 0), tzinfo=tz)
        .astimezone(timezone.utc)
        .strftime(UTC_ISO_FORMAT)
    )
    next_day_start = (
        datetime.combine(local_d + timedelta(days=1), time(0, 0), tzinfo=tz)
        .astimezone(timezone.utc)
        .strftime(UTC_ISO_FORMAT)
    )
    row = query_one(
        db_file,
        """
        SELECT COUNT(*) AS c
        FROM videos
        WHERE workspace_id = ?
          AND approved_by = 'campaign_autopilot'
          AND approved_at IS NOT NULL
          AND approved_at >= ?
          AND approved_at < ?
        """,
        (int(workspace_id), day_start, next_day_start),
    )
    return int((row or {}).get("c") or 0)


def try_autopilot_approve(
    paths: AppPaths,
    video_id: int,
    *,
    now_dt: datetime | None = None,
) -> bool:
    """Auto-approves & schedules `video_id` ONLY when campaign autonomy (D21–D22) or workspace `autopilot` allows and all gates pass. Never for videos of a paused or ended campaign."""
    v_row = query_one(
        paths.db_file,
        "SELECT workspace_id, status, qc_json, preflight_json, quality_score FROM videos WHERE id = ?",
        (video_id,),
    )
    if v_row is None or str(v_row.get("status") or "") != "pending_approval":
        return False

    from videocreator.campaigns.variants import variant_group_pending

    if variant_group_pending(paths.db_file, video_id):
        return False

    camp_row = _campaign_row_for_video(paths.db_file, video_id)
    camp_level = int(camp_row["autonomy_level"]) if camp_row is not None else None
    if camp_level is not None and camp_level not in (2, 3):
        return False
    if camp_row is not None and str(camp_row.get("status") or "") != "active":
        return False

    hard_gates = evaluate_hard_gates(paths, video_id)

    eff_mode, min_score = resolve_effective_approval_mode(paths.db_file, video_id)
    if camp_level is None and eff_mode != "autopilot":
        return False

    if hard_gates:
        return False

    if validate_video_policy_for_approval(paths.db_file, video_id):
        return False

    qc = loads_or(v_row.get("qc_json"), {})
    if not isinstance(qc, dict) or qc.get("passed") is not True:
        return False

    q_score = v_row.get("quality_score")
    if q_score is None or float(q_score) < min_score:
        return False

    target_ids = default_target_account_ids(paths.db_file, video_id)
    if not target_ids:
        return False

    preflight = loads_or(v_row.get("preflight_json"), {})
    acc_rows = query_all(
        paths.db_file,
        f"SELECT platform FROM accounts WHERE id IN ({','.join('?' * len(target_ids))})",
        target_ids,
    )
    for acc in acc_rows:
        plat = str(acc.get("platform") or "")
        if isinstance(preflight, dict) and preflight.get(plat):
            return False

    if camp_level in (2, 3):
        from videocreator.channels import get_channel_profile

        ws_id = int(v_row.get("workspace_id") or 1)
        with _CAMPAIGN_AUTOPILOT_LOCK:
            daily_cap = int(
                get_channel_profile(paths.db_file, ws_id).get("daily_post_cap") or 3
            )
            if count_campaign_autopilot_today(paths.db_file, ws_id, now_dt=now_dt) >= daily_cap:
                return False
            return approve(
                paths.db_file,
                video_id,
                by="campaign_autopilot",
                target_account_ids=target_ids,
                config_file=paths.config_file,
                now_dt=now_dt,
                auto_schedule=True,
            )

    return approve(
        paths.db_file,
        video_id,
        by="autopilot",
        target_account_ids=target_ids,
        config_file=paths.config_file,
        now_dt=now_dt,
        auto_schedule=True,
    )
