"""Human-confirmed comment reply sending and dismissal."""
from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from videocreator.db import get_write_conn, query_one, record_audit
from videocreator.logging_setup import redact_text
from videocreator.network.comments import (
    COMMENT_SUPPORTED_PLATFORMS,
    MAX_REPLY_TEXT_LEN,
    YOUTUBE_COMMENTS_URL,
    CommentSendError,
)
from videocreator.network.comments.fetch import account_token
from videocreator.network.comments.parsing import (
    build_threads_reply_params,
    build_youtube_reply_payload,
    extract_http_error_detail,
)
from videocreator.network.comments.queries import get_comment
from videocreator.paths import AppPaths
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.posting.threads_metrics import THREADS_API_BASE
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now

_SEND_LOCK = threading.Lock()


def _default_send_comment_reply(
    paths: AppPaths,
    comment_row: dict[str, Any],
    account_row: dict[str, Any],
    clean_text: str,
    *,
    secrets: SecretsStore,
    client: httpx.Client,
) -> str:
    platform = str(account_row.get("platform") or "").strip().lower()
    ext_comment_id = str(comment_row.get("external_comment_id") or "").strip()
    token = account_token(paths, account_row, secrets=secrets, client=client)
    if not token:
        raise CommentSendError(
            "Thiếu token tài khoản. Vui lòng nối lại tài khoản để gửi bình luận."
        )

    if platform == "youtube":
        resp = client.post(
            YOUTUBE_COMMENTS_URL,
            params={"part": "snippet"},
            headers={"Authorization": f"Bearer {token}"},
            json=build_youtube_reply_payload(ext_comment_id, clean_text),
        )
        if resp.status_code >= 400:
            raise CommentSendError(
                f"YouTube từ chối gửi trả lời (HTTP {resp.status_code}): {extract_http_error_detail(resp)}"
            )
        return str((resp.json() or {}).get("id") or "").strip()

    if platform == "facebook":
        resp = client.post(
            f"{GRAPH_BASE_URL}/{ext_comment_id}/comments",
            headers={"Authorization": f"Bearer {token}"},
            data={"message": clean_text},
        )
        if resp.status_code >= 400:
            raise CommentSendError(
                f"Facebook từ chối gửi trả lời (HTTP {resp.status_code}): {extract_http_error_detail(resp)}"
            )
        return str((resp.json() or {}).get("id") or "").strip()

    if platform == "instagram":
        resp = client.post(
            f"{GRAPH_BASE_URL}/{ext_comment_id}/replies",
            headers={"Authorization": f"Bearer {token}"},
            data={"message": clean_text},
        )
        if resp.status_code >= 400:
            raise CommentSendError(
                f"Instagram từ chối gửi trả lời (HTTP {resp.status_code}): {extract_http_error_detail(resp)}"
            )
        return str((resp.json() or {}).get("id") or "").strip()

    ext_user_id = str(account_row.get("external_id") or "").strip()
    if not ext_user_id:
        raise CommentSendError("Thiếu Threads user ID trên tài khoản.")
    create_resp = client.post(
        f"{THREADS_API_BASE}/{ext_user_id}/threads",
        params=build_threads_reply_params(clean_text, ext_comment_id, token),
    )
    if create_resp.status_code >= 400:
        raise CommentSendError(
            f"Threads từ chối tạo container trả lời (HTTP {create_resp.status_code}): {extract_http_error_detail(create_resp)}"
        )
    container_id = str((create_resp.json() or {}).get("id") or "").strip()
    if not container_id:
        raise CommentSendError("Threads không trả về ID container khi tạo trả lời.")
    pub_resp = client.post(
        f"{THREADS_API_BASE}/{ext_user_id}/threads_publish",
        params={"creation_id": container_id, "access_token": token},
    )
    if pub_resp.status_code >= 400:
        raise CommentSendError(
            f"Threads từ chối đăng trả lời (HTTP {pub_resp.status_code}): {extract_http_error_detail(pub_resp)}"
        )
    return str((pub_resp.json() or {}).get("id") or container_id).strip()


def _load_validated_comment_for_reply(
    db_file: Path, comment_id: int, text: str
) -> tuple[dict[str, Any], dict[str, Any], str, str]:
    row = query_one(
        db_file,
        """
        SELECT
            cr.*,
            a.platform AS acc_platform, a.external_id AS acc_external_id,
            a.name AS acc_name, a.secret_key AS acc_secret_key,
            a.token_expires_at AS acc_token_expires_at
        FROM comment_replies cr
        JOIN accounts a ON a.id = cr.account_id
        WHERE cr.id = ?
        """,
        (int(comment_id),),
    )
    if row is None:
        raise LookupError(f"Không tìm thấy bình luận #{comment_id}.")

    if str(row["status"]) not in ("drafted", "failed"):
        raise ValueError(
            "Chỉ gửi được trả lời cho bình luận đang chờ duyệt ('drafted') hoặc gửi lỗi ('failed')."
        )

    clean_text = (text or "").strip()
    if not (1 <= len(clean_text) <= MAX_REPLY_TEXT_LEN):
        raise ValueError(
            f"Nội dung trả lời phải từ 1 đến {MAX_REPLY_TEXT_LEN} ký tự."
        )

    platform = str(row["platform"] or row["acc_platform"] or "").strip().lower()
    if platform not in COMMENT_SUPPORTED_PLATFORMS:
        raise ValueError(
            f"Nền tảng '{platform}' chưa hỗ trợ gửi trả lời bình luận qua API."
        )

    account_row = {
        "id": int(row["account_id"]),
        "platform": platform,
        "external_id": row["acc_external_id"],
        "name": row["acc_name"],
        "secret_key": row["acc_secret_key"],
        "token_expires_at": row["acc_token_expires_at"],
        "workspace_id": int(row["workspace_id"]),
    }
    comment_row = {
        "id": int(row["id"]),
        "workspace_id": int(row["workspace_id"]),
        "account_id": int(row["account_id"]),
        "post_id": int(row["post_id"]),
        "platform": platform,
        "external_comment_id": row["external_comment_id"],
        "author": row["author"],
        "comment_text": row["comment_text"],
    }
    return comment_row, account_row, clean_text, platform


def _record_reply_failure(
    db_file: Path,
    *,
    comment_id: int,
    clean_text: str,
    exc: BaseException,
    now_iso: str,
    actor: str,
) -> str:
    err_msg = redact_text(str(exc)).strip() or "Lỗi khi gửi trả lời bình luận."
    if not err_msg.startswith(("YouTube", "Facebook", "Instagram", "Threads", "Thiếu", "Không")):
        err_msg = f"Không gửi được trả lời: {err_msg}"
    with get_write_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE comment_replies
            SET status = 'failed', draft_text = ?, error = ?, updated_at = ?
            WHERE id = ?
            """,
            (clean_text, err_msg[:500], now_iso, int(comment_id)),
        )
        record_audit(
            conn,
            actor=actor,
            action="comment.reply_failed",
            object_type="comment_reply",
            object_id=int(comment_id),
            detail=err_msg[:200],
        )
    return err_msg


def send_comment_reply(
    paths: AppPaths,
    comment_id: int,
    *,
    text: str,
    sender: Callable[[dict[str, Any], dict[str, Any], str], str | None] | None = None,
    actor: str = "api",
    secrets: SecretsStore | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Sends a human-reviewed comment reply (only from `drafted` or `failed`). Never called in scheduler."""
    with _SEND_LOCK:
        comment_row, account_row, clean_text, platform = _load_validated_comment_for_reply(
            paths.db_file, comment_id, text
        )

        sec = secrets or SecretsStore(paths.secrets_file)
        own_client = http_client is None and sender is None
        client = http_client or (httpx.Client(timeout=20.0) if sender is None else None)
        now_iso = utc_now().strftime(UTC_ISO_FORMAT)

        try:
            if sender is not None:
                reply_ext_id = str(sender(comment_row, account_row, clean_text) or "").strip()
            else:
                assert client is not None
                reply_ext_id = _default_send_comment_reply(
                    paths, comment_row, account_row, clean_text, secrets=sec, client=client
                )
        except Exception as exc:
            err_msg = _record_reply_failure(
                paths.db_file,
                comment_id=int(comment_id),
                clean_text=clean_text,
                exc=exc,
                now_iso=now_iso,
                actor=actor,
            )
            raise CommentSendError(err_msg) from exc
        finally:
            if own_client and client is not None:
                client.close()

        with get_write_conn(paths.db_file) as conn:
            conn.execute(
                """
                UPDATE comment_replies
                SET status = 'sent', draft_text = ?, reply_external_id = ?, error = '', updated_at = ?
                WHERE id = ?
                """,
                (clean_text, reply_ext_id, now_iso, int(comment_id)),
            )
            record_audit(
                conn,
                actor=actor,
                action="comment.reply_sent",
                object_type="comment_reply",
                object_id=int(comment_id),
                detail=f"{platform} reply_id={reply_ext_id or 'ok'}",
            )

        updated = get_comment(paths.db_file, int(comment_id))
        assert updated is not None
        return updated


def dismiss_comment(
    db_file: Path,
    comment_id: int,
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Marks a comment reply as `dismissed` (`sent` comments cannot be dismissed)."""
    row = query_one(db_file, "SELECT id, status FROM comment_replies WHERE id = ?", (int(comment_id),))
    if row is None:
        raise LookupError(f"Không tìm thấy bình luận #{comment_id}.")
    if str(row["status"]) == "sent":
        raise ValueError("Bình luận đã gửi trả lời, không thể bỏ qua.")
    now_iso = utc_now().strftime(UTC_ISO_FORMAT)
    with get_write_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE comment_replies
            SET status = 'dismissed', updated_at = ?
            WHERE id = ?
            """,
            (now_iso, int(comment_id)),
        )
        record_audit(
            conn,
            actor=actor,
            action="comment.dismissed",
            object_type="comment_reply",
            object_id=int(comment_id),
        )
    updated = get_comment(db_file, int(comment_id))
    assert updated is not None
    return updated


__all__ = [
    "dismiss_comment",
    "send_comment_reply",
]
