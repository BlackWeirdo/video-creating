"""CRUD and validation for `campaigns` and `content_items` (WP-1.9, D3, D7)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.catalog.offers import get_offer
from videocreator.pipeline.shot_library import count_workspace_shots
from videocreator.pipeline.assets import MAX_GENERATED_SCENES_PER_SUGGESTION
from videocreator.pipeline.assets.summary import summarize_asset_requests_by_suggestion
from videocreator.timeutil import parse_iso_utc, utc_now, utc_now_iso
from videocreator.workspaces import require_workspace

VALID_CAMPAIGN_STATUSES: tuple[str, ...] = ("active", "paused", "ended")
VALID_CONTENT_STAGES: tuple[str, ...] = (
    "idea",
    "accepted",
    "assets",
    "scripting",
    "rendering",
    "qa",
    "ready",
    "approved",
    "scheduled",
    "posted",
    "failed",
    "dropped",
)
TERMINAL_CONTENT_STAGES: tuple[str, ...] = ("posted", "failed", "dropped")
VALID_BUDGET_KEYS: tuple[str, ...] = ("muse_tasks_per_day", "renders_per_day")
AUTONOMY_NEEDED_CLEAN = 10
BACKLOG_HOLD_FACTOR = 2
AUTONOMY_L3_NEEDED_DAYS = 14
AUTONOMY_L3_NEEDED_APPROVED = 10

_MSG_NO_FOOTAGE = (
    "Kênh chỉ dùng cảnh quay thật nhưng Kho Footage & Shot đang trống. "
    "Nạp và phân tích footage để chiến dịch tạo nội dung tiếp."
)
_MSG_BACKLOG_NO_ACCOUNT = (
    "Đang có {n} video chờ duyệt hoặc chờ lịch đăng (tối đa {cap}) và kênh chưa nối tài khoản đăng bài nào. "
    "Nối tài khoản ở trang Duyệt & Lịch đăng để video được xếp lịch; chiến dịch sẽ tạo tiếp khi bớt tồn đọng."
)
_MSG_BACKLOG = (
    "Đang có {n} video chờ duyệt hoặc chờ lịch đăng (tối đa {cap}). "
    "Duyệt hoặc từ chối bớt ở trang Duyệt & Lịch đăng để chiến dịch tạo tiếp."
)
DECIDED_VIDEO_STATUSES: tuple[str, ...] = (
    "approved",
    "scheduled",
    "posted",
    "partially_posted",
    "rejected",
)
EDITED_VIDEO_AUDIT_ACTIONS: tuple[str, ...] = (
    "video.plan_updated",
    "video.caption_updated",
    "video.updated",
    "video.restyled",
)


def _validate_daily_target(val: Any) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 1 or val > 20:
        raise ValueError("daily_target phải là số nguyên từ 1 đến 20.")
    return int(val)


def _validate_autonomy_level(val: Any) -> int:
    if not isinstance(val, bool) and isinstance(val, int) and int(val) in (1, 2, 3):
        return int(val)
    raise ValueError(
        "Mức tự động (autonomy_level) chỉ nhận 1 (luôn chờ duyệt), 2 (tự duyệt khi đạt chuẩn) hoặc 3 (tự động hoàn toàn, chỉ nhận digest)."
    )


def _validate_hook_variants(val: Any) -> int:
    if not isinstance(val, bool) and isinstance(val, int) and 1 <= int(val) <= 3:
        return int(val)
    raise ValueError("Số biến thể hook (hook_variants) phải là số nguyên từ 1 đến 3.")


def autonomy_level3_eligibility(
    db_file: Path,
    campaign_id: int,
    *,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Checks whether `campaign_id` qualifies for level 3 autonomy (P4-D3)."""
    cid = int(campaign_id)
    camp = query_one(
        db_file,
        "SELECT id, autonomy_level, autonomy_changed_at FROM campaigns WHERE id = ?",
        (cid,),
    )
    if camp is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{cid}")

    cur_level = int(camp.get("autonomy_level") or 1)
    if cur_level == 1:
        return {
            "eligible": False,
            "days_at_level2": 0,
            "auto_approved": 0,
            "needed_days": AUTONOMY_L3_NEEDED_DAYS,
            "needed_approved": AUTONOMY_L3_NEEDED_APPROVED,
            "reason": "Chỉ nâng lên mức 3 từ mức 2.",
        }
    if cur_level == 3:
        return {
            "eligible": False,
            "days_at_level2": 0,
            "auto_approved": 0,
            "needed_days": AUTONOMY_L3_NEEDED_DAYS,
            "needed_approved": AUTONOMY_L3_NEEDED_APPROVED,
            "reason": "Chiến dịch đã ở mức tự động 3.",
        }

    changed_dt = parse_iso_utc(camp.get("autonomy_changed_at"))
    if changed_dt is None:
        return {
            "eligible": False,
            "days_at_level2": 0,
            "auto_approved": 0,
            "needed_days": AUTONOMY_L3_NEEDED_DAYS,
            "needed_approved": AUTONOMY_L3_NEEDED_APPROVED,
            "reason": "Chưa có mốc thời gian bắt đầu mức 2; cần chạy mức 2 liên tục ít nhất 14 ngày.",
        }

    days_at_level2 = max(0, (utc_now(now_dt) - changed_dt).days)
    changed_utc_iso = utc_now_iso(changed_dt)

    auto_rows = query_all(
        db_file,
        """
        SELECT DISTINCT v.id
        FROM videos v
        WHERE v.approved_by = 'campaign_autopilot'
          AND v.approved_at IS NOT NULL
          AND v.approved_at >= ?
          AND EXISTS (
              SELECT 1 FROM content_items ci
              WHERE ci.campaign_id = ?
                AND (
                    ci.video_id = v.id
                    OR ci.chosen_video_id = v.id
                    OR (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id)
                )
          )
        """,
        (changed_utc_iso, cid),
    )
    auto_vids = [int(r["id"]) for r in auto_rows]
    auto_approved = len(auto_vids)

    failed_count = 0
    if auto_vids:
        vid_placeholders = ",".join("?" for _ in auto_vids)
        fail_row = query_one(
            db_file,
            f"SELECT COUNT(DISTINCT video_id) AS failed_vids FROM posts WHERE status = 'failed' AND video_id IN ({vid_placeholders})",
            auto_vids,
        )
        failed_count = int((fail_row or {}).get("failed_vids") or 0)

    eligible = (
        days_at_level2 >= AUTONOMY_L3_NEEDED_DAYS
        and auto_approved >= AUTONOMY_L3_NEEDED_APPROVED
        and failed_count == 0
    )

    if eligible:
        reason = (
            f"Đủ điều kiện nâng mức 3 ({days_at_level2}/{AUTONOMY_L3_NEEDED_DAYS} ngày ở mức 2, "
            f"{auto_approved}/{AUTONOMY_L3_NEEDED_APPROVED} video tự duyệt không lỗi đăng)."
        )
    else:
        parts: list[str] = []
        if days_at_level2 < AUTONOMY_L3_NEEDED_DAYS:
            parts.append(f"mới chạy mức 2 được {days_at_level2}/{AUTONOMY_L3_NEEDED_DAYS} ngày")
        if auto_approved < AUTONOMY_L3_NEEDED_APPROVED:
            parts.append(f"mới có {auto_approved}/{AUTONOMY_L3_NEEDED_APPROVED} video tự duyệt")
        if failed_count > 0:
            parts.append(f"có {failed_count} video tự duyệt bị lỗi đăng bài")
        reason = "Chưa đủ điều kiện nâng mức 3: " + ", ".join(parts) + "."

    return {
        "eligible": eligible,
        "days_at_level2": days_at_level2,
        "auto_approved": auto_approved,
        "needed_days": AUTONOMY_L3_NEEDED_DAYS,
        "needed_approved": AUTONOMY_L3_NEEDED_APPROVED,
        "reason": reason,
    }


def autonomy_eligibility(db_file: Path, campaign_id: int) -> dict[str, Any]:
    """Checks whether the 10 most recent decided videos of `campaign_id` were approved cleanly without edits (D23)."""
    cid = int(campaign_id)
    camp = query_one(db_file, "SELECT id FROM campaigns WHERE id = ?", (cid,))
    if camp is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{cid}")

    decided_placeholders = ",".join("?" for _ in DECIDED_VIDEO_STATUSES)
    rows = query_all(
        db_file,
        f"""
        SELECT v.id, v.status
        FROM videos v
        WHERE v.status IN ({decided_placeholders})
          AND EXISTS (
              SELECT 1 FROM content_items ci
              WHERE ci.campaign_id = ?
                AND (
                    ci.video_id = v.id
                    OR (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id)
                )
          )
        ORDER BY v.id DESC
        LIMIT ?
        """,
        [*DECIDED_VIDEO_STATUSES, cid, AUTONOMY_NEEDED_CLEAN],
    )

    edited_ids: set[int] = set()
    if rows:
        vids = [int(r["id"]) for r in rows]
        vid_placeholders = ",".join("?" for _ in vids)
        act_placeholders = ",".join("?" for _ in EDITED_VIDEO_AUDIT_ACTIONS)
        edit_rows = query_all(
            db_file,
            f"""
            SELECT DISTINCT object_id
            FROM audit_log
            WHERE object_type = 'video'
              AND object_id IN ({vid_placeholders})
              AND action IN ({act_placeholders})
            """,
            [*vids, *EDITED_VIDEO_AUDIT_ACTIONS],
        )
        edited_ids = {int(er["object_id"]) for er in edit_rows if er.get("object_id") is not None}

    clean = sum(
        1
        for r in rows
        if str(r["status"]) != "rejected" and int(r["id"]) not in edited_ids
    )
    rejected_cnt = sum(1 for r in rows if str(r["status"]) == "rejected")
    edited_cnt = sum(1 for r in rows if int(r["id"]) in edited_ids)
    eligible = len(rows) == AUTONOMY_NEEDED_CLEAN and clean == AUTONOMY_NEEDED_CLEAN

    if eligible:
        reason = "Đủ 10/10 video gần nhất được duyệt không sửa."
    elif rejected_cnt > 0 and edited_cnt > 0:
        reason = (
            f"Trong {len(rows)} video gần nhất có {rejected_cnt} video bị từ chối và "
            f"{edited_cnt} video đã chỉnh sửa ({clean}/{AUTONOMY_NEEDED_CLEAN} duyệt không sửa)."
        )
    elif rejected_cnt > 0:
        reason = (
            f"Trong {len(rows)} video gần nhất có {rejected_cnt} video bị từ chối "
            f"({clean}/{AUTONOMY_NEEDED_CLEAN} duyệt không sửa)."
        )
    elif edited_cnt > 0:
        reason = (
            f"Trong {len(rows)} video gần nhất có {edited_cnt} video đã chỉnh sửa "
            f"({clean}/{AUTONOMY_NEEDED_CLEAN} duyệt không sửa)."
        )
    else:
        reason = (
            f"Cần đủ {AUTONOMY_NEEDED_CLEAN} video gần nhất được duyệt không sửa "
            f"(hiện có {clean}/{AUTONOMY_NEEDED_CLEAN} video)."
        )

    return {
        "eligible": eligible,
        "clean": clean,
        "needed": AUTONOMY_NEEDED_CLEAN,
        "reason": reason,
    }


def _validate_budgets(raw: Any) -> dict[str, int]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("budgets phải là đối tượng JSON.")
    unknown = set(raw.keys()) - set(VALID_BUDGET_KEYS)
    if unknown:
        raise ValueError(
            f"Khóa ngân sách không hợp lệ: {sorted(unknown)}. Chỉ hỗ trợ {list(VALID_BUDGET_KEYS)}."
        )
    out: dict[str, int] = {}
    for k, v in raw.items():
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError(f"Ngân sách '{k}' phải là số nguyên.")
        if k == "muse_tasks_per_day" and v < MAX_GENERATED_SCENES_PER_SUGGESTION:
            raise ValueError(
                "Giới hạn cảnh Muse/ngày phải từ 4 trở lên (mỗi ý tưởng giữ chỗ tối đa 4 cảnh); để trống nếu không giới hạn."
            )
        if k == "renders_per_day" and v < 1:
            raise ValueError(
                "Giới hạn lượt dựng/ngày phải từ 1 trở lên; để trống nếu không giới hạn."
            )
        if v > 500:
            raise ValueError(f"Ngân sách '{k}' không được vượt quá 500.")
        out[str(k)] = int(v)
    return out


def _validate_campaign_offer(db_file: Path, workspace_id: int, offer_id: int | None) -> int | None:
    if offer_id is None:
        return None
    if isinstance(offer_id, bool) or not isinstance(offer_id, int) or offer_id <= 0:
        raise ValueError("offer_id không hợp lệ.")
    offer = get_offer(db_file, int(offer_id))
    if offer is None:
        raise ValueError(f"Không tìm thấy Offer #{offer_id}.")
    if int(offer["workspace_id"]) != int(workspace_id):
        raise ValueError("Offer phải thuộc cùng Workspace với chiến dịch.")
    if str(offer.get("status") or "") != "active":
        raise ValueError("Chỉ có thể gắn Offer đang ở trạng thái 'active' vào chiến dịch.")
    return int(offer_id)


def has_active_campaign(db_file: Path, workspace_id: int | None) -> bool:
    """Returns True if `workspace_id` currently has at least one `active` campaign (D10)."""
    if workspace_id is None or int(workspace_id) <= 0:
        return False
    try:
        hit = query_one(
            db_file,
            "SELECT 1 AS c FROM campaigns WHERE workspace_id = ? AND status = 'active' LIMIT 1",
            (int(workspace_id),),
        )
        return hit is not None
    except sqlite3.OperationalError:
        return False


def campaign_hold_reason(
    db_file: Path, campaign: dict[str, Any]
) -> tuple[str, str] | None:
    """Returns `(code, message_vi)` when new item generation for `campaign` should be held (D6–D8)."""
    ws_id = int(campaign["workspace_id"])
    ws_row = query_one(
        db_file, "SELECT content_policy FROM workspaces WHERE id = ?", (ws_id,)
    )
    policy = str((ws_row or {}).get("content_policy") or "strict_footage").strip().lower()
    if policy == "strict_footage" and count_workspace_shots(db_file, ws_id) == 0:
        return ("no_footage", _MSG_NO_FOOTAGE)

    cid = int(campaign["id"])
    daily_target = max(1, int(campaign.get("daily_target") or 2))
    cap = BACKLOG_HOLD_FACTOR * daily_target
    cnt_row = query_one(
        db_file,
        "SELECT COUNT(*) AS n FROM content_items WHERE campaign_id = ? AND stage IN ('ready', 'approved')",
        (cid,),
    )
    n = int((cnt_row or {}).get("n") or 0)
    if n >= cap:
        acc_row = query_one(
            db_file,
            "SELECT COUNT(*) AS c FROM accounts WHERE workspace_id = ? AND enabled = 1",
            (ws_id,),
        )
        enabled_accounts = int((acc_row or {}).get("c") or 0)
        tpl = _MSG_BACKLOG_NO_ACCOUNT if enabled_accounts == 0 else _MSG_BACKLOG
        return ("backlog", tpl.format(n=n, cap=cap))

    return None


def _serialize_campaign(
    db_file: Path,
    row: dict[str, Any],
    *,
    stage_counts_by_cid: dict[int, dict[str, int]] | None = None,
) -> dict[str, Any]:
    cid = int(row["id"])
    budgets = loads_or(row.get("budgets_json"), {})
    if not isinstance(budgets, dict):
        budgets = {}
    offer_summary: dict[str, Any] | None = None
    if row.get("offer_id") is not None:
        offer = get_offer(db_file, int(row["offer_id"]))
        if offer is not None:
            offer_summary = {
                "id": int(offer["id"]),
                "name": str(offer["name"]),
                "kind": str(offer["kind"]),
                "status": str(offer["status"]),
                "product_id": int(offer["product_id"]),
            }
    counts = (stage_counts_by_cid or {}).get(cid)
    if counts is None:
        agg_rows = query_all(
            db_file,
            "SELECT stage, COUNT(*) AS cnt FROM content_items WHERE campaign_id = ? GROUP BY stage",
            (cid,),
        )
        counts = {str(r["stage"]): int(r["cnt"] or 0) for r in agg_rows}
    status_str = str(row.get("status") or "active")
    hold = campaign_hold_reason(db_file, row) if status_str == "active" else None
    return {
        "id": cid,
        "workspace_id": int(row["workspace_id"]),
        "offer_id": int(row["offer_id"]) if row.get("offer_id") is not None else None,
        "offer": offer_summary,
        "name": str(row.get("name") or ""),
        "status": status_str,
        "daily_target": int(row.get("daily_target") or 2),
        "autonomy_level": int(row.get("autonomy_level") or 1),
        "autonomy_changed_at": row.get("autonomy_changed_at"),
        "autonomy_eligibility": autonomy_eligibility(db_file, cid),
        "autonomy_level3_eligibility": autonomy_level3_eligibility(db_file, cid),
        "hook_variants": int(row.get("hook_variants") or 1),
        "accept_promotions": bool(row.get("accept_promotions")),
        "budgets": budgets,
        "stage_counts": counts,
        "hold_reason": hold[1] if hold is not None else None,
        "created_at": str(row.get("created_at") or ""),
    }


def get_campaign(db_file: Path, campaign_id: int) -> dict[str, Any] | None:
    row = query_one(db_file, "SELECT * FROM campaigns WHERE id = ?", (int(campaign_id),))
    return _serialize_campaign(db_file, row) if row is not None else None


def list_campaigns(
    db_file: Path,
    workspace_id: int,
    *,
    include_ended: bool = True,
) -> list[dict[str, Any]]:
    ws_id = int(workspace_id)
    if include_ended:
        rows = query_all(
            db_file,
            """
            SELECT * FROM campaigns
            WHERE workspace_id = ?
            ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END ASC, id DESC
            """,
            (ws_id,),
        )
    else:
        rows = query_all(
            db_file,
            """
            SELECT * FROM campaigns
            WHERE workspace_id = ? AND status != 'ended'
            ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END ASC, id DESC
            """,
            (ws_id,),
        )
    if not rows:
        return []
    cids = [int(r["id"]) for r in rows]
    placeholders = ",".join("?" for _ in cids)
    agg_rows = query_all(
        db_file,
        f"SELECT campaign_id, stage, COUNT(*) AS cnt FROM content_items WHERE campaign_id IN ({placeholders}) GROUP BY campaign_id, stage",
        cids,
    )
    stage_map: dict[int, dict[str, int]] = {cid: {} for cid in cids}
    for ar in agg_rows:
        stage_map.setdefault(int(ar["campaign_id"]), {})[str(ar["stage"])] = int(ar["cnt"] or 0)
    return [_serialize_campaign(db_file, r, stage_counts_by_cid=stage_map) for r in rows]


def create_campaign(
    db_file: Path,
    workspace_id: int,
    *,
    name: str,
    offer_id: int | None = None,
    daily_target: int = 2,
    autonomy_level: int = 1,
    budgets: dict[str, Any] | None = None,
    status: str = "active",
    actor: str = "api",
) -> dict[str, Any]:
    ws_id = int(workspace_id)
    require_workspace(db_file, ws_id)

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Tên chiến dịch không được để trống.")
    clean_name = name.strip()[:120]

    clean_status = str(status or "active").strip().lower()
    if clean_status not in VALID_CAMPAIGN_STATUSES:
        raise ValueError(f"Trạng thái chiến dịch phải thuộc {VALID_CAMPAIGN_STATUSES}.")

    clean_target = _validate_daily_target(daily_target)
    clean_autonomy = _validate_autonomy_level(autonomy_level)
    if clean_autonomy != 1:
        raise ValueError(
            "Chiến dịch mới chỉ có thể tạo ở mức tự động 1 (chưa có lịch sử 10 video duyệt không sửa)."
        )
    clean_budgets = _validate_budgets(budgets)
    clean_offer_id = _validate_campaign_offer(db_file, ws_id, offer_id)

    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO campaigns (
                workspace_id, offer_id, name, status, daily_target, autonomy_level, budgets_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ws_id,
                clean_offer_id,
                clean_name,
                clean_status,
                clean_target,
                clean_autonomy,
                json.dumps(clean_budgets, ensure_ascii=False),
            ),
        )
        cid = int(cur.lastrowid or 0)
        record_audit(
            conn,
            actor=actor,
            action="campaign.created",
            object_type="campaign",
            object_id=cid,
            detail=f"ws={ws_id} offer={clean_offer_id} target={clean_target}",
        )

    created = get_campaign(db_file, cid)
    assert created is not None
    return created


def update_campaign(
    db_file: Path,
    campaign_id: int,
    patch: dict[str, Any],
    *,
    actor: str = "api",
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    cid = int(campaign_id)
    existing = query_one(db_file, "SELECT * FROM campaigns WHERE id = ?", (cid,))
    if existing is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{cid}")

    ws_id = int(existing["workspace_id"])
    next_name = str(existing["name"])
    if "name" in patch and patch["name"] is not None:
        if not isinstance(patch["name"], str) or not patch["name"].strip():
            raise ValueError("Tên chiến dịch không được để trống.")
        next_name = patch["name"].strip()[:120]

    next_status = str(existing["status"])
    if "status" in patch and patch["status"] is not None:
        cand_status = str(patch["status"]).strip().lower()
        if cand_status not in VALID_CAMPAIGN_STATUSES:
            raise ValueError(f"Trạng thái chiến dịch phải thuộc {VALID_CAMPAIGN_STATUSES}.")
        if str(existing["status"]) == "ended" and cand_status != "ended":
            raise ValueError("Chiến dịch đã kết thúc, không thể mở lại; hãy tạo chiến dịch mới.")
        next_status = cand_status

    next_target = int(existing["daily_target"])
    if "daily_target" in patch and patch["daily_target"] is not None:
        next_target = _validate_daily_target(patch["daily_target"])

    prev_autonomy = int(existing["autonomy_level"] or 1)
    next_autonomy = prev_autonomy
    next_autonomy_changed_at = existing.get("autonomy_changed_at")
    if "autonomy_level" in patch and patch["autonomy_level"] is not None:
        next_autonomy = _validate_autonomy_level(patch["autonomy_level"])
        if next_autonomy == 2 and prev_autonomy < 2:
            elig = autonomy_eligibility(db_file, cid)
            if not elig["eligible"]:
                raise ValueError(f"Chưa đủ điều kiện nâng mức tự động: {elig['reason']}")
        elif next_autonomy == 3 and prev_autonomy != 3:
            if prev_autonomy != 2:
                raise ValueError("Chỉ nâng lên mức 3 từ mức 2.")
            elig3 = autonomy_level3_eligibility(db_file, cid, now_dt=now_dt)
            if not elig3["eligible"]:
                raise ValueError(elig3["reason"])
        if next_autonomy != prev_autonomy:
            next_autonomy_changed_at = utc_now_iso(now_dt)

    cur_budgets = loads_or(existing.get("budgets_json"), {})
    next_budgets = cur_budgets if isinstance(cur_budgets, dict) else {}
    if "budgets" in patch and patch["budgets"] is not None:
        next_budgets = _validate_budgets(patch["budgets"])

    next_offer_id = int(existing["offer_id"]) if existing.get("offer_id") is not None else None
    if "offer_id" in patch:
        next_offer_id = _validate_campaign_offer(db_file, ws_id, patch["offer_id"])

    next_accept_promotions = int(existing.get("accept_promotions") or 0)
    if "accept_promotions" in patch:
        if not isinstance(patch["accept_promotions"], bool):
            raise ValueError("accept_promotions phải là true hoặc false.")
        next_accept_promotions = 1 if patch["accept_promotions"] else 0

    next_hook_variants = int(existing.get("hook_variants") or 1)
    if "hook_variants" in patch:
        next_hook_variants = _validate_hook_variants(patch["hook_variants"])

    with get_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE campaigns
            SET offer_id = ?, name = ?, status = ?, daily_target = ?,
                autonomy_level = ?, autonomy_changed_at = ?, hook_variants = ?,
                accept_promotions = ?, budgets_json = ?
            WHERE id = ?
            """,
            (
                next_offer_id,
                next_name,
                next_status,
                next_target,
                next_autonomy,
                next_autonomy_changed_at,
                next_hook_variants,
                next_accept_promotions,
                json.dumps(next_budgets, ensure_ascii=False),
                cid,
            ),
        )
        record_audit(
            conn,
            actor=actor,
            action="campaign.updated",
            object_type="campaign",
            object_id=cid,
            detail=(
                f"status={next_status} target={next_target} offer={next_offer_id} "
                f"autonomy={next_autonomy} hook_variants={next_hook_variants} "
                f"accept_promotions={next_accept_promotions}"
            ),
        )

    out = get_campaign(db_file, cid)
    assert out is not None
    return out


def pause_campaign(db_file: Path, campaign_id: int, *, actor: str = "api") -> dict[str, Any]:
    existing = query_one(db_file, "SELECT status FROM campaigns WHERE id = ?", (int(campaign_id),))
    if existing is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{campaign_id}")
    if str(existing["status"]) == "ended":
        raise ValueError("Chiến dịch đã kết thúc, không thể tạm dừng.")
    return update_campaign(db_file, int(campaign_id), {"status": "paused"}, actor=actor)


def end_campaign(db_file: Path, campaign_id: int, *, actor: str = "api") -> dict[str, Any]:
    return update_campaign(db_file, int(campaign_id), {"status": "ended"}, actor=actor)


def list_campaign_items(db_file: Path, campaign_id: int) -> list[dict[str, Any]]:
    cid = int(campaign_id)
    existing = query_one(db_file, "SELECT id FROM campaigns WHERE id = ?", (cid,))
    if existing is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{cid}")

    rows = query_all(
        db_file,
        """
        SELECT ci.*,
               s.text AS suggestion_text,
               v.status AS video_status,
               v.quality_score AS quality_score,
               json_extract(v.plan_json, '$.title') AS video_title
        FROM content_items ci
        LEFT JOIN suggestions s ON s.id = ci.suggestion_id
        LEFT JOIN videos v ON v.id = COALESCE(ci.chosen_video_id, ci.video_id)
        WHERE ci.campaign_id = ?
        ORDER BY ci.id DESC
        """,
        (cid,),
    )
    sug_ids = [int(r["suggestion_id"]) for r in rows if r.get("suggestion_id") is not None]
    asset_summaries = summarize_asset_requests_by_suggestion(db_file, sug_ids)

    out: list[dict[str, Any]] = []
    for r in rows:
        sid = int(r["suggestion_id"]) if r.get("suggestion_id") is not None else None
        out.append(
            {
                "id": int(r["id"]),
                "campaign_id": int(r["campaign_id"]),
                "workspace_id": int(r["workspace_id"]),
                "kind": str(r.get("kind") or "growth"),
                "stage": str(r.get("stage") or "idea"),
                "suggestion_id": sid,
                "suggestion_text": str(r.get("suggestion_text") or ""),
                "video_id": int(r["video_id"]) if r.get("video_id") is not None else None,
                "chosen_video_id": int(r["chosen_video_id"]) if r.get("chosen_video_id") is not None else None,
                "video_title": str(r.get("video_title") or ""),
                "video_status": r.get("video_status"),
                "quality_score": (
                    round(float(r["quality_score"]), 2)
                    if r.get("quality_score") is not None
                    else None
                ),
                "format_id": int(r["format_id"]) if r.get("format_id") is not None else None,
                "angle": str(r.get("angle") or ""),
                "attempts": int(r.get("attempts") or 0),
                "next_action_at": r.get("next_action_at"),
                "error": r.get("error"),
                "asset_summary": asset_summaries.get(sid) if sid is not None else None,
                "created_at": str(r.get("created_at") or ""),
                "updated_at": str(r.get("updated_at") or ""),
            }
        )
    return out
