"""What happens to a post after a publish attempt: missed, retried with backoff, failed, or announced."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from videocreator.approvals import campaign_quiet_mode
from videocreator.config import load_settings
from videocreator.db import get_conn, query_one
from videocreator.paths import AppPaths
from videocreator.posting.base import PendingPostError, PostResult
from videocreator.posting.captions import format_platform_caption
from videocreator.state_posts import recompute_video_status_from_posts, transition_post
from videocreator.tg.messages import KeyboardRows
from videocreator.tg.sender import send_text
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.tracking.disclosure import should_send_api_ai_flag

logger = logging.getLogger("videocreator.posting.outcomes")

BACKOFF_MINUTES: tuple[int, ...] = (1, 5, 30)
MAX_POST_ATTEMPTS = 3
# A platform that accepted the post but is still processing it is checked every 5 minutes for an hour.
PENDING_RETRY_MINUTES = 5
MAX_PENDING_ATTEMPTS = 12


def _append_error_hint(err_msg: str) -> str:
    lower = err_msg.lower()
    if "hướng dẫn:" in lower:
        return err_msg
    if "190" in lower or "token" in lower or "auth" in lower or "oauth" in lower:
        return f"{err_msg} (Hướng dẫn: Token hết hạn hoặc thiếu quyền — vào trang Tài khoản kết nối lại)"
    if "352" in lower or "preflight" in lower or "format" in lower or "codec" in lower:
        return f"{err_msg} (Hướng dẫn: Định dạng video không đạt chuẩn nền tảng — bấm Dựng lại bản master)"
    return err_msg


def compute_next_attempt_iso(attempts: int, now_dt: datetime | None = None) -> str:
    """Computes `next_attempt_at` ISO-8601 UTC timestamp for 1-based attempt number (`1 -> +1m`, `2 -> +5m`, `3 -> +30m`)."""
    base = utc_now(now_dt)
    idx = max(0, min(len(BACKOFF_MINUTES) - 1, int(attempts) - 1))
    delay_min = BACKOFF_MINUTES[idx]
    return (base + timedelta(minutes=delay_min)).strftime(UTC_ISO_FORMAT)


def _send_alert(paths: AppPaths, text: str, *, topic: str, keyboard: KeyboardRows | None = None) -> None:
    """Telegram notice about a post; a failed send never changes the outcome of publishing."""
    try:
        send_text(paths, text, keyboard=keyboard, topic=topic)
    except Exception as exc:
        logger.debug("Telegram post alert skipped: %s", exc)


def _retry_keyboard(post_id: int) -> KeyboardRows:
    return [[("🔄 Thử lại", f"retry:{post_id}")]]


def mark_missed(paths: AppPaths, post_row: dict[str, Any]) -> bool:
    """`FR-PST-09`: a post overdue by more than 6 hours is not auto-published; it is marked missed."""
    post_id = int(post_row["id"])
    if not transition_post(
        paths.db_file,
        post_id,
        "missed",
        expected_from="scheduled",
        error="missed: quá hạn hơn 6 giờ (máy chủ tắt hoặc tạm dừng)",
    ):
        return False
    _send_alert(
        paths,
        f"⚠️ Lỡ lịch đăng Video #{post_row['video_id']} trên {post_row['platform']} ({post_row['account_name']}), trễ hơn 6 giờ. Không tự đăng bù — bấm Thử lại nếu muốn đăng.",
        keyboard=_retry_keyboard(post_id),
        topic="alerts",
    )
    return True


def fail_post(db_file: Path, post_id: int, error: str) -> None:
    transition_post(db_file, post_id, "failed", expected_from="publishing", error=error)


def tiktok_inbox_needs_ai_reminder(
    paths: AppPaths,
    video_id: int,
    *,
    video_row: dict[str, Any] | None = None,
) -> bool:
    """Returns True when TikTok runs in `inbox` mode and the video should prompt the user to toggle the AI label."""
    return (
        load_settings(paths.config_file).tiktok.mode == "inbox"
        and should_send_api_ai_flag(paths, video_id, video_row=video_row)
    )


def inbox_message_text(
    video_row: dict[str, Any] | None,
    post_row: dict[str, Any],
    *,
    remind_ai_label: bool = False,
) -> str:
    """Telegram text for a draft waiting in the app's inbox (`FR-PST-10`). The inbox API takes no
    caption, so the platform caption is included for the user to paste."""
    platform = str(post_row["platform"])
    text = (
        f"📥 Video #{post_row['video_id']} đã đẩy vào hộp nháp {platform} ({post_row['account_name']}). "
        f"Mở ứng dụng {platform}, vào hộp thư, dán caption bên dưới rồi bấm đăng, sau đó bấm 'Đã đăng'."
    )
    caption = format_platform_caption(video_row, platform) if video_row else ""
    if caption:
        text += f"\n\nCaption để dán:\n{caption}"
    if remind_ai_label:
        text += (
            "\n\n⚠️ Video có nội dung AI — nhớ bật nhãn nội dung AI "
            "(AI-generated content) trong ứng dụng TikTok trước khi đăng."
        )
    return text


def unconfirmed_text(video_id: int, platform: str, account_name: str) -> str:
    return (
        f"❓ Video #{video_id} có thể đã đăng lên {platform} ({account_name}) nhưng app chưa xác nhận được. "
        "Mở trang để kiểm tra; nếu đã có bài thì bấm 'Đã đăng', "
        "nếu chưa có thì đăng tay rồi bấm 'Đã đăng'."
    )


def should_send_posted_alert(
    db_file: Path, video_id: int, result_status: str
) -> bool:
    """Returns False when a successful post belongs to a level-3 quiet-mode campaign (P4-D1)."""
    if str(result_status or "") == "needs_user_action":
        return True
    return not campaign_quiet_mode(db_file, video_id)


def notify_published(paths: AppPaths, post_row: dict[str, Any], result: PostResult) -> None:
    post_id = int(post_row["id"])
    video_id = int(post_row["video_id"])
    platform = str(post_row["platform"])
    if result.status == "needs_user_action":
        if platform == "tiktok":
            video_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
            remind_ai = tiktok_inbox_needs_ai_reminder(paths, video_id, video_row=video_row)
            text = inbox_message_text(video_row, post_row, remind_ai_label=remind_ai)
        else:
            text = unconfirmed_text(video_id, platform, str(post_row["account_name"]))
        _send_alert(paths, text, keyboard=[[("✅ Đã đăng", f"posted:{post_id}")]], topic="posted")
        return
    if not should_send_posted_alert(paths.db_file, video_id, result.status):
        logger.info(
            "Skipped Telegram posted alert for video #%d (level-3 quiet mode)",
            video_id,
        )
        return
    _send_alert(
        paths,
        f"✅ Đã đăng Video #{video_id} lên {platform} ({post_row['account_name']}): {result.permalink or result.external_post_id}",
        topic="posted",
    )


def _set_attempts(db_file: Path, post_id: int, attempts: int) -> None:
    with get_conn(db_file) as conn:
        conn.execute("UPDATE posts SET attempts = ? WHERE id = ?", (attempts, post_id))


def handle_transient_failure(
    paths: AppPaths, post_row: dict[str, Any], exc: Exception, now_utc: datetime
) -> None:
    """Retries with backoff (`1m`, `5m`, `30m`); after the last attempt the post fails and the owner is told."""
    post_id = int(post_row["id"])
    video_id = int(post_row["video_id"])
    attempts = int(post_row.get("attempts") or 0) + 1
    err_msg = str(exc)[:500]
    pending = isinstance(exc, PendingPostError)
    if attempts < (MAX_PENDING_ATTEMPTS if pending else MAX_POST_ATTEMPTS):
        if pending:
            next_iso = (utc_now(now_utc) + timedelta(minutes=PENDING_RETRY_MINUTES)).strftime(UTC_ISO_FORMAT)
        else:
            next_iso = compute_next_attempt_iso(attempts, now_dt=now_utc)
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                UPDATE posts
                SET status = 'scheduled',
                    attempts = ?,
                    next_attempt_at = ?,
                    error = ?
                WHERE id = ?
                """,
                (attempts, next_iso, err_msg, post_id),
            )
            recompute_video_status_from_posts(conn, video_id)
        return
    _set_attempts(paths.db_file, post_id, attempts)
    if pending:
        # The platform accepted it and never confirmed: it may be live, so a person checks (not "failed")
        transition_post(
            paths.db_file, post_id, "needs_user_action", expected_from="publishing", error=f"Chưa xác nhận: {err_msg}"
        )
        _send_alert(
            paths,
            unconfirmed_text(video_id, str(post_row["platform"]), str(post_row["account_name"])),
            keyboard=[[("✅ Đã đăng", f"posted:{post_id}")]],
            topic="posted",
        )
        return
    fail_post(paths.db_file, post_id, f"Exhausted {attempts} attempts: {err_msg}")
    _send_alert(
        paths,
        f"❌ Đăng Video #{video_id} lên {post_row['platform']} thất bại sau {attempts} lần thử: {err_msg}",
        keyboard=_retry_keyboard(post_id),
        topic="alerts",
    )


def handle_permanent_failure(paths: AppPaths, post_row: dict[str, Any], exc: Exception) -> None:
    post_id = int(post_row["id"])
    attempts = int(post_row.get("attempts") or 0) + 1
    err_msg = _append_error_hint(str(exc)[:500])
    _set_attempts(paths.db_file, post_id, attempts)
    fail_post(paths.db_file, post_id, err_msg)
    _send_alert(
        paths,
        f"❌ Lỗi đăng Video #{post_row['video_id']} lên {post_row['platform']} ({post_row['account_name']}): {err_msg}",
        keyboard=_retry_keyboard(post_id),
        topic="alerts",
    )
