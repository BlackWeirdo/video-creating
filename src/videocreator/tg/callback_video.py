"""Button actions on a video waiting for approval: approve, reject, redo, post now, accounts, captions."""
from __future__ import annotations


from videocreator.approvals import REJECT_REASON_LABELS, approve, bulk_approve, post_now, reject
from videocreator.db import get_conn, query_all, query_one
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.redo import redo_video
from videocreator.tg.access import CallbackResult, TelegramAction
from videocreator.tg.messages import KeyboardRows, build_approval_keyboard, build_post_now_confirm_keyboard
from videocreator.tg.pending_input import save_pending_input

ALREADY_HANDLED = "Video này đã được xử lý rồi."

TG_REJECT_REASON_ROWS: tuple[tuple[tuple[str, str], ...], ...] = (
    (("😴 Mở đầu nhạt", "boring_hook"), ("📦 Sai SP", "wrong_product")),
    (("🎨 Hình xấu", "ugly_visual"), ("🎙 Giọng tệ", "bad_voice")),
    (("🔤 Sai chữ", "wrong_text"), ("📉 Lệch trend", "off_trend")),
    (("🏷 Lệch kênh", "off_brand"), ("📝 Khác", "other")),
)


def build_reject_reason_keyboard(video_id: int) -> KeyboardRows:
    rows: KeyboardRows = [
        [(label, f"no:{video_id}:{code}") for label, code in pair]
        for pair in TG_REJECT_REASON_ROWS
    ]
    rows.append([("Không cần lý do", f"no_skip:{video_id}"), ("↩ Quay lại", f"back:{video_id}")])
    return rows


def approve_video(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`ok:<vid>`"""
    db_file = action.paths.db_file
    won = approve(
        db_file,
        video_id,
        by=action.actor,
        config_file=action.paths.config_file,
        now_dt=action.now_dt,
    )
    if not won:
        return True, ALREADY_HANDLED, False, None
    n_posts = query_one(db_file, "SELECT COUNT(*) AS c FROM posts WHERE video_id = ?", (video_id,))
    if action.settings.schedule.auto and not int((n_posts or {}).get("c") or 0):
        return (
            True,
            f"✅ Đã duyệt bởi {action.display_user} (chưa xếp lịch: không có tài khoản đích phù hợp đang bật)",
            True,
            None,
        )
    return True, f"✅ Đã duyệt bởi {action.display_user}", True, None


def reject_video(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`no:<vid>[:<code>]` or `no_skip:<vid>`: reject with structured code or without a reason."""
    reason_code = parts[2].strip().lower() if len(parts) >= 3 and parts[2].strip() else None
    if reason_code is not None and reason_code not in REJECT_REASON_LABELS:
        return False, "Mã lý do loại không hợp lệ.", False, None

    if action.chat_id is not None and action.user_id is not None:
        with get_conn(action.paths.db_file) as conn:
            conn.execute(
                "DELETE FROM tg_pending_input WHERE chat_id = ? AND user_id = ?",
                (int(action.chat_id), int(action.user_id)),
            )

    if reason_code is not None:
        won = reject(
            action.paths.db_file,
            video_id,
            by=action.actor,
            reason_code=reason_code,
        )
        if won:
            label = REJECT_REASON_LABELS[reason_code]
            return True, f"❌ Đã loại bởi {action.display_user} ({label})", True, None
        return True, ALREADY_HANDLED, False, None

    if reject(action.paths.db_file, video_id, by=action.actor, reason=None):
        return True, f"❌ Đã loại bởi {action.display_user}", True, None
    return True, ALREADY_HANDLED, False, None


def ask_reject_reason(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`no_ask:<vid>`: shows structured reason buttons (`no:<vid>:<code>`) and listens for optional text reply."""
    save_pending_input(
        action.paths.db_file,
        chat_id=int(action.chat_id or 0),
        user_id=int(action.user_id or 0),
        kind="reject_reason",
        ref_id=video_id,
        now_dt=action.now_dt,
    )
    keyboard = build_reject_reason_keyboard(video_id)
    return (
        True,
        f"Chọn nhanh lý do loại Video #{video_id} bên dưới, hoặc trả lời (reply) tin nhắn này để ghi chú chi tiết:",
        False,
        keyboard,
    )


def request_redo(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`redo:<vid>` (max 2 human redos)."""
    new_video_id = redo_video(
        action.paths.db_file, video_id, by=action.actor, is_auto_retry=False, max_retries=2
    )
    if new_video_id is None:
        return (
            True,
            "Không thể làm lại (đã đạt tối đa 2 lần Làm lại, video đã xử lý, hoặc là video Studio: sửa bằng prompt ở trang Studio).",
            False,
            None,
        )
    return (
        True,
        f"🔄 Đã yêu cầu làm lại bởi {action.display_user} -> đang lập kịch bản mới cho Video #{new_video_id}",
        True,
        None,
    )


def ask_post_now(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`now_ask:<vid>`: one confirmation step before publishing immediately."""
    return True, f"Xác nhận đăng ngay Video #{video_id}?", False, build_post_now_confirm_keyboard(video_id)


def confirm_post_now(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`now_yes:<vid>`"""
    post_ids = post_now(action.paths.db_file, video_id, by=action.actor, now_dt=action.now_dt)
    return True, f"🚀 Đã xếp đăng ngay bởi {action.display_user} ({len(post_ids)} tài khoản)", True, None


def cancel_post_now(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`now_cancel:<vid>`"""
    return True, "Đã huỷ thao tác đăng ngay.", False, build_approval_keyboard(video_id)


def back_to_main(action: TelegramAction, video_id: int, parts: list[str]) -> CallbackResult:
    """`back:<vid>`: from any sub-menu to the 6 main buttons."""
    return True, "Đã quay lại.", False, build_approval_keyboard(video_id)


def approve_campaign_digest(
    action: TelegramAction, campaign_id: int, parts: list[str]
) -> CallbackResult:
    """`dg_ok:<campaign_id>`: bulk-approves `pending_approval` campaign videos whose fresh `hard_gates` is empty."""
    db_file = action.paths.db_file
    camp = query_one(
        db_file,
        "SELECT id, name FROM campaigns WHERE id = ?",
        (int(campaign_id),),
    )
    if camp is None:
        return True, f"Không tìm thấy chiến dịch #{campaign_id}.", False, None

    cand_rows = query_all(
        db_file,
        """
        SELECT DISTINCT v.id
        FROM videos v
        JOIN content_items ci
          ON (ci.video_id = v.id OR (ci.suggestion_id IS NOT NULL AND ci.suggestion_id = v.suggestion_id))
        WHERE ci.campaign_id = ?
          AND v.status = 'pending_approval'
        ORDER BY v.id ASC
        """,
        (int(campaign_id),),
    )
    if not cand_rows:
        return (
            True,
            f"Đã duyệt 0 video đạt luật cứng, bỏ qua 0 video (không còn video chờ duyệt cho chiến dịch #{campaign_id}).",
            False,
            None,
        )

    eligible_ids: list[int] = []
    gate_skipped_ids: list[int] = []
    for r in cand_rows:
        vid = int(r["id"])
        gates = evaluate_hard_gates(action.paths, vid)
        if gates:
            gate_skipped_ids.append(vid)
        else:
            eligible_ids.append(vid)

    approved_count = 0
    extra_skipped = 0
    if eligible_ids:
        res = bulk_approve(
            db_file,
            eligible_ids,
            by=action.actor,
            config_file=action.paths.config_file,
            now_dt=action.now_dt,
            enforce_policy=True,
        )
        approved_count = len(res["approved_ids"])
        extra_skipped = len(res["skipped_ids"]) + len(res["errors"])

    skipped_count = len(gate_skipped_ids) + extra_skipped
    return (
        True,
        f"✅ Đã duyệt {approved_count} video đạt luật cứng, bỏ qua {skipped_count} video (bởi {action.display_user}).",
        approved_count > 0,
        None,
    )


VIDEO_CALLBACKS = {
    "ok": approve_video,
    "no": reject_video,
    "no_skip": reject_video,
    "no_ask": ask_reject_reason,
    "redo": request_redo,
    "now_ask": ask_post_now,
    "now_yes": confirm_post_now,
    "now_cancel": cancel_post_now,
    "back": back_to_main,
    "dg_ok": approve_campaign_digest,
}
