"""Daily Telegram digest for active campaigns with 1-tap bulk approval for clean QA videos (WP-1.10)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, time, timedelta, timezone

from videocreator.ai.budget import app_timezone
from videocreator.approvals import count_campaign_autopilot_today
from videocreator.channels import get_channel_profile
from videocreator.db import query_all, query_one
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.tg.messages import KeyboardRows
from videocreator.tg.sender import send_text
from videocreator.timeutil import UTC_ISO_FORMAT, local_day_start_utc_iso, utc_now, zone_or_default
from videocreator.workspaces import channel_label

STAGE_LABELS_VI: dict[str, str] = {
    "idea": "Ý tưởng",
    "accepted": "Đã nhận",
    "assets": "Sinh cảnh",
    "scripting": "Kịch bản",
    "rendering": "Đang dựng",
    "qa": "Kiểm định",
    "ready": "Sẵn sàng",
    "approved": "Đã duyệt · chờ lịch",
    "scheduled": "Đã lên lịch",
    "posted": "Đã đăng",
    "failed": "Lỗi",
    "dropped": "Đã bỏ",
}


def build_workspace_campaign_digest(
    paths: AppPaths,
    workspace_id: int,
    *,
    now_dt: datetime | None = None,
) -> tuple[str, KeyboardRows] | None:
    """Builds the daily Telegram digest text + inline keyboard for one workspace's active campaigns."""
    ws_id = int(workspace_id)
    active_camps = query_all(
        paths.db_file,
        "SELECT id, name, daily_target, autonomy_level FROM campaigns WHERE workspace_id = ? AND status = 'active' ORDER BY id ASC",
        (ws_id,),
    )
    if not active_camps:
        return None

    camp_ids = [int(c["id"]) for c in active_camps]
    placeholders = ",".join("?" for _ in camp_ids)
    day_start = local_day_start_utc_iso(app_timezone(paths.db_file), now_dt=now_dt)

    stage_rows = query_all(
        paths.db_file,
        f"""
        SELECT stage, COUNT(*) AS cnt
        FROM content_items
        WHERE workspace_id = ?
          AND campaign_id IN ({placeholders})
          AND created_at >= ?
        GROUP BY stage
        """,
        [ws_id, *camp_ids, day_start],
    )
    stage_counts = {str(r["stage"]): int(r["cnt"] or 0) for r in stage_rows}
    total_today = sum(stage_counts.values())

    label = channel_label(paths.db_file, ws_id)
    camp_names = ", ".join(f"{c['name']} (#{c['id']})" for c in active_camps)
    lines = [
        f"📊 Tóm tắt Chiến dịch Hôm nay — {label}",
        f"• Chiến dịch đang chạy: {camp_names}",
    ]

    if stage_counts:
        stage_parts = [
            f"{STAGE_LABELS_VI.get(st, st)}: {cnt}"
            for st, cnt in stage_counts.items()
            if cnt > 0
        ]
        lines.append(f"• Sản lượng hôm nay ({total_today} mục): " + " | ".join(stage_parts))
    else:
        lines.append("• Sản lượng hôm nay: 0 mục mới")

    if any(int(c.get("autonomy_level") or 1) >= 2 for c in active_camps):
        daily_cap = int(get_channel_profile(paths.db_file, ws_id).get("daily_post_cap") or 3)
        auto_cnt = count_campaign_autopilot_today(paths.db_file, ws_id, now_dt=now_dt)
        lines.append(f"• Tự duyệt hôm nay: {auto_cnt}/{daily_cap}")

    level3_camp_ids = [
        int(c["id"]) for c in active_camps if int(c.get("autonomy_level") or 1) == 3
    ]
    if level3_camp_ids:
        tz = zone_or_default(app_timezone(paths.db_file))
        local_d = utc_now(now_dt).astimezone(tz).date()
        next_day_start = (
            datetime.combine(local_d + timedelta(days=1), time(0, 0), tzinfo=tz)
            .astimezone(timezone.utc)
            .strftime(UTC_ISO_FORMAT)
        )
        l3_placeholders = ",".join("?" for _ in level3_camp_ids)
        posted_row = query_one(
            paths.db_file,
            f"""
            SELECT COUNT(DISTINCT p.video_id) AS cnt
            FROM posts p
            JOIN videos v ON v.id = p.video_id
            JOIN content_items ci
              ON (ci.video_id = v.id OR ci.chosen_video_id = v.id OR (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id))
            WHERE ci.campaign_id IN ({l3_placeholders})
              AND p.status = 'posted'
              AND p.posted_at IS NOT NULL
              AND p.posted_at >= ?
              AND p.posted_at < ?
            """,
            [*level3_camp_ids, day_start, next_day_start],
        )
        posted_today_cnt = int((posted_row or {}).get("cnt") or 0)
        held_row = query_one(
            paths.db_file,
            f"""
            SELECT COUNT(DISTINCT v.id) AS cnt
            FROM videos v
            JOIN content_items ci
              ON (ci.video_id = v.id OR ci.chosen_video_id = v.id OR (v.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id))
            WHERE ci.campaign_id IN ({l3_placeholders})
              AND v.status = 'pending_approval'
            """,
            level3_camp_ids,
        )
        held_pending_cnt = int((held_row or {}).get("cnt") or 0)
        lines.append(f"• Đã đăng hôm nay: {posted_today_cnt}")
        lines.append(f"• Không đạt cổng, chờ bạn xem: {held_pending_cnt}")

    ready_videos = query_all(
        paths.db_file,
        f"""
        SELECT DISTINCT v.id, v.plan_json, v.quality_score, ci.campaign_id
        FROM videos v
        JOIN content_items ci
          ON (ci.video_id = v.id OR (ci.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id))
        WHERE ci.campaign_id IN ({placeholders})
          AND v.status = 'pending_approval'
        ORDER BY v.id ASC
        LIMIT 10
        """,
        camp_ids,
    )

    if ready_videos:
        lines.append(f"\n🎬 Video sẵn sàng chờ duyệt (hiển thị {len(ready_videos)} video):")
        for vr in ready_videos:
            vid = int(vr["id"])
            plan = loads_or(vr.get("plan_json"), {})
            title = (
                str(plan.get("title") or f"Video #{vid}").strip()[:60]
                if isinstance(plan, dict)
                else f"Video #{vid}"
            )
            gates = evaluate_hard_gates(paths, vid)
            score_txt = (
                f" | ⭐ {float(vr['quality_score']):.1f}"
                if vr.get("quality_score") is not None
                else ""
            )
            gate_txt = (
                "✅ Đạt luật cứng"
                if not gates
                else f"⚠️ Vi phạm: {', '.join(gates)}"
            )
            lines.append(f"  - #{vid} {title}{score_txt} — {gate_txt}")
    else:
        lines.append("\n🎬 Hiện không có video nào đang chờ duyệt.")

    keyboard: KeyboardRows = []
    if len(active_camps) == 1:
        cid = int(active_camps[0]["id"])
        keyboard.append(
            [
                ("✅ Duyệt tất cả đạt luật cứng", f"dg_ok:{cid}"),
                ("Xem từng video", "cmd:pending"),
            ]
        )
    else:
        for c in active_camps:
            cid = int(c["id"])
            cname = str(c["name"] or f"#{cid}")[:22]
            keyboard.append(
                [(f"✅ Duyệt tất cả đạt luật cứng ({cname})", f"dg_ok:{cid}")]
            )
        keyboard.append([("Xem từng video", "cmd:pending")])

    return "\n".join(lines), keyboard


def send_campaign_digest(
    paths: AppPaths,
    now_dt: datetime | None = None,
    *,
    sender_fn: Callable[[AppPaths, str, KeyboardRows], list[int]] | None = None,
) -> int:
    """Sends one campaign digest message per workspace that has at least one `active` campaign."""
    ws_rows = query_all(
        paths.db_file,
        "SELECT DISTINCT workspace_id FROM campaigns WHERE status = 'active' ORDER BY workspace_id ASC",
    )
    sent_workspaces = 0
    for r in ws_rows:
        ws_id = int(r["workspace_id"])
        built = build_workspace_campaign_digest(paths, ws_id, now_dt=now_dt)
        if built is None:
            continue
        text, keyboard = built
        if sender_fn is not None:
            msg_ids = sender_fn(paths, text, keyboard)
        else:
            msg_ids = send_text(
                paths,
                text,
                keyboard=keyboard,
                respect_quiet_hours=True,
                topic="approvals",
            )
        if msg_ids:
            sent_workspaces += 1
    return sent_workspaces


__all__ = [
    "STAGE_LABELS_VI",
    "build_workspace_campaign_digest",
    "send_campaign_digest",
]
