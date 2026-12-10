"""Fetching new top-level comments on recent posted videos across supported platforms."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from videocreator.db import get_conn, get_write_conn, query_all, set_setting
from videocreator.logging_setup import redact_text
from videocreator.network.comments import (
    COMMENT_FETCH_ERROR_PREFIX,
    COMMENT_SUPPORTED_PLATFORMS,
    COMMENT_WINDOW_DAYS,
    MAX_COMMENTS_PER_POST,
    CommentPermissionError,
)
from videocreator.network.comments.parsing import (
    build_facebook_comments_request,
    build_instagram_comments_request,
    build_threads_comments_request,
    build_youtube_comments_request,
    extract_http_error_detail,
    parse_facebook_comments,
    parse_instagram_comments,
    parse_threads_comments,
    parse_youtube_comments,
)
from videocreator.paths import AppPaths
from videocreator.posting.oauth_refresh import refresh_token_if_needed
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, parse_iso_utc, utc_now

logger = logging.getLogger("videocreator.network.comments")


def _delete_setting(db_file: Path, key: str) -> None:
    with get_conn(db_file) as conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))


def _permission_error_message(platform: str, status_code: int, detail: str = "") -> str:
    base = (
        f"Thiếu quyền đọc bình luận {platform} (HTTP {status_code}). "
        "Vui lòng nối lại tài khoản để cấp quyền bình luận."
    )
    return f"{base} ({detail})" if detail else base


def account_token(
    paths: AppPaths,
    account_row: dict[str, Any],
    *,
    secrets: SecretsStore,
    client: httpx.Client,
    refresh_youtube_threads: bool = True,
) -> str:
    secret_key = str(account_row.get("secret_key") or "").strip()
    if not secret_key:
        return ""
    platform = str(account_row.get("platform") or "").strip().lower()
    if refresh_youtube_threads and platform in ("youtube", "threads"):
        try:
            refresh_token_if_needed(
                paths, account_row, secrets_store=secrets, http_client=client
            )
        except Exception as exc:
            logger.warning(
                "Token refresh failed for %s account #%s: %s",
                platform,
                account_row.get("id"),
                redact_text(str(exc)),
            )
    return (secrets.get(secret_key) or "").strip()


def _get_json_or_raise_permission(
    client: httpx.Client,
    url: str,
    *,
    platform: str,
    params: dict[str, Any],
    bearer_token: str | None = None,
) -> Any:
    headers = {"Authorization": f"Bearer {bearer_token}"} if bearer_token else None
    resp = client.get(url, params=params, headers=headers)
    if resp.status_code in (401, 403):
        raise CommentPermissionError(
            _permission_error_message(platform, resp.status_code, extract_http_error_detail(resp))
        )
    resp.raise_for_status()
    return resp.json()


def _fetch_youtube_post_comments(
    client: httpx.Client, ext_post_id: str, token: str, own_id: str
) -> list[dict[str, str]]:
    url, params = build_youtube_comments_request(ext_post_id)
    payload = _get_json_or_raise_permission(
        client, url, platform="youtube", params=params, bearer_token=token
    )
    return parse_youtube_comments(payload, own_channel_id=own_id)


def _fetch_facebook_post_comments(
    client: httpx.Client, ext_post_id: str, token: str, own_id: str
) -> list[dict[str, str]]:
    url, params = build_facebook_comments_request(ext_post_id)
    payload = _get_json_or_raise_permission(
        client, url, platform="facebook", params=params, bearer_token=token
    )
    return parse_facebook_comments(payload, own_account_id=own_id)


def _fetch_instagram_post_comments(
    client: httpx.Client, ext_post_id: str, token: str, own_id: str, own_name: str
) -> list[dict[str, str]]:
    url, params = build_instagram_comments_request(ext_post_id)
    payload = _get_json_or_raise_permission(
        client, url, platform="instagram", params=params, bearer_token=token
    )
    return parse_instagram_comments(payload, own_account_id=own_id, own_username=own_name)


def _fetch_threads_post_comments(
    client: httpx.Client, ext_post_id: str, token: str, own_id: str, own_name: str
) -> list[dict[str, str]]:
    url, params = build_threads_comments_request(ext_post_id, token)
    payload = _get_json_or_raise_permission(
        client, url, platform="threads", params=params
    )
    return parse_threads_comments(payload, own_account_id=own_id, own_username=own_name)


def _default_fetch_post_comments(
    paths: AppPaths,
    account_row: dict[str, Any],
    post_row: dict[str, Any],
    *,
    secrets: SecretsStore,
    client: httpx.Client,
) -> list[dict[str, str]]:
    platform = str(account_row.get("platform") or "").strip().lower()
    if platform not in COMMENT_SUPPORTED_PLATFORMS:
        return []
    ext_post_id = str(post_row.get("external_post_id") or "").strip()
    if not ext_post_id:
        return []

    token = account_token(paths, account_row, secrets=secrets, client=client)
    if not token:
        return []

    own_id = str(account_row.get("external_id") or "").strip()
    own_name = str(account_row.get("name") or "").strip()

    if platform == "youtube":
        return _fetch_youtube_post_comments(client, ext_post_id, token, own_id)
    if platform == "facebook":
        return _fetch_facebook_post_comments(client, ext_post_id, token, own_id)
    if platform == "instagram":
        return _fetch_instagram_post_comments(client, ext_post_id, token, own_id, own_name)
    return _fetch_threads_post_comments(client, ext_post_id, token, own_id, own_name)


def _query_recent_posted_rows(
    db_file: Path, workspace_id: int | None
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            p.id AS post_id, p.video_id, p.account_id, p.external_post_id,
            p.permalink, p.posted_at,
            v.workspace_id,
            a.id AS acc_id, a.platform, a.external_id, a.name AS account_name,
            a.secret_key, a.token_expires_at, a.enabled
        FROM posts p
        JOIN videos v ON v.id = p.video_id
        JOIN accounts a ON a.id = p.account_id
        WHERE p.status = 'posted'
          AND COALESCE(p.external_post_id, '') != ''
          AND a.enabled = 1
          AND a.platform IN ('youtube', 'facebook', 'instagram', 'threads')
    """
    params: list[Any] = []
    if workspace_id is not None:
        sql += " AND v.workspace_id = ?"
        params.append(int(workspace_id))
    sql += " ORDER BY p.posted_at DESC, p.id DESC"
    return query_all(db_file, sql, tuple(params))


def _fetch_raw_comments_for_row(
    paths: AppPaths,
    row: dict[str, Any],
    *,
    fetcher: Callable[[dict[str, Any], dict[str, Any]], list[dict[str, Any]]] | None,
    sec: SecretsStore,
    client: httpx.Client | None,
    perm_errored_accounts: set[int],
    succeeded_accounts: set[int],
) -> tuple[dict[str, Any], list[dict[str, Any]] | None]:
    acc_id = int(row["account_id"])
    account_row = {
        "id": acc_id,
        "platform": row["platform"],
        "external_id": row["external_id"],
        "name": row["account_name"],
        "secret_key": row["secret_key"],
        "token_expires_at": row["token_expires_at"],
        "workspace_id": row["workspace_id"],
    }
    post_row = {
        "id": int(row["post_id"]),
        "video_id": int(row["video_id"]),
        "account_id": acc_id,
        "external_post_id": row["external_post_id"],
        "permalink": row["permalink"],
        "posted_at": row["posted_at"],
        "workspace_id": int(row["workspace_id"]),
    }

    try:
        if fetcher is not None:
            raw_items = fetcher(account_row, post_row) or []
        else:
            assert client is not None
            raw_items = _default_fetch_post_comments(
                paths, account_row, post_row, secrets=sec, client=client
            )
        succeeded_accounts.add(acc_id)
        return account_row, raw_items
    except CommentPermissionError as exc:
        perm_errored_accounts.add(acc_id)
        set_setting(
            paths.db_file,
            f"{COMMENT_FETCH_ERROR_PREFIX}{acc_id}",
            redact_text(str(exc)),
        )
        logger.warning(
            "Comment permission error on account #%s (%s): %s",
            acc_id,
            row["platform"],
            redact_text(str(exc)),
        )
        return account_row, None
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        if code in (401, 403):
            perm_errored_accounts.add(acc_id)
            msg = _permission_error_message(
                str(row["platform"]),
                code,
                extract_http_error_detail(exc.response) if exc.response is not None else "",
            )
            set_setting(
                paths.db_file,
                f"{COMMENT_FETCH_ERROR_PREFIX}{acc_id}",
                redact_text(msg),
            )
            logger.warning(
                "Comment HTTP %s on account #%s (%s)",
                code,
                acc_id,
                row["platform"],
            )
            return account_row, None
        logger.warning(
            "Comment fetch HTTP error on post #%s (%s): %s",
            row["post_id"],
            row["platform"],
            redact_text(str(exc)),
        )
        return account_row, None
    except Exception as exc:
        logger.warning(
            "Comment fetch error on post #%s (%s): %s",
            row["post_id"],
            row["platform"],
            redact_text(str(exc)),
        )
        return account_row, None


def _collect_insert_tuples_for_post(
    row: dict[str, Any],
    account_row: dict[str, Any],
    raw_items: list[dict[str, Any]],
    now_iso: str,
) -> list[tuple[Any, ...]]:
    acc_id = int(row["account_id"])
    own_ext_id = str(account_row.get("external_id") or "").strip()
    count_for_post = 0
    collected: list[tuple[Any, ...]] = []
    for item in raw_items:
        if count_for_post >= MAX_COMMENTS_PER_POST:
            break
        if not isinstance(item, dict):
            continue
        if item.get("is_own") or item.get("is_reply_owned_by_me"):
            continue
        item_author_id = str(item.get("author_id") or "").strip()
        if own_ext_id and item_author_id == own_ext_id:
            continue
        ext_cid = str(item.get("external_comment_id") or "").strip()
        comment_text = str(item.get("comment_text") or item.get("text") or "").strip()
        if not ext_cid or not comment_text:
            continue
        count_for_post += 1
        collected.append(
            (
                int(row["workspace_id"]),
                acc_id,
                int(row["post_id"]),
                str(row["platform"]),
                ext_cid,
                str(item.get("author") or "").strip(),
                comment_text,
                str(item.get("commented_at") or "").strip() or None,
                now_iso,
                now_iso,
            )
        )
    return collected


def _insert_new_comment_rows(db_file: Path, to_insert: list[tuple[Any, ...]]) -> int:
    if not to_insert:
        return 0
    inserted = 0
    with get_write_conn(db_file) as conn:
        for vals in to_insert:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO comment_replies (
                    workspace_id, account_id, post_id, platform, external_comment_id,
                    author, comment_text, commented_at, draft_text, status,
                    fetched_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'new', ?, ?)
                """,
                vals,
            )
            if cur.rowcount == 1:
                inserted += 1
    return inserted


def fetch_new_comments(
    paths: AppPaths,
    *,
    now_dt: datetime | None = None,
    fetcher: Callable[[dict[str, Any], dict[str, Any]], list[dict[str, Any]]] | None = None,
    workspace_id: int | None = None,
    secrets: SecretsStore | None = None,
    http_client: httpx.Client | None = None,
) -> int:
    """Fetches new top-level comments on recent (<= 7d) posted videos for supported platforms.

    TikTok posts are skipped. HTTP 401/403 permission failures are recorded in
    `settings['comment_fetch_error:<account_id>']` without raising.
    """
    base_utc = utc_now(now_dt)
    cutoff_utc = base_utc - timedelta(days=COMMENT_WINDOW_DAYS)
    now_iso = base_utc.strftime(UTC_ISO_FORMAT)

    rows = _query_recent_posted_rows(paths.db_file, workspace_id)
    if not rows:
        return 0

    sec = secrets or SecretsStore(paths.secrets_file)
    own_client = http_client is None and fetcher is None
    client = http_client or (httpx.Client(timeout=20.0) if fetcher is None else None)

    perm_errored_accounts: set[int] = set()
    succeeded_accounts: set[int] = set()
    to_insert: list[tuple[Any, ...]] = []

    try:
        for row in rows:
            posted_dt = parse_iso_utc(row.get("posted_at"))
            if posted_dt is None or posted_dt < cutoff_utc or posted_dt > base_utc:
                continue
            if int(row["account_id"]) in perm_errored_accounts:
                continue

            account_row, raw_items = _fetch_raw_comments_for_row(
                paths,
                row,
                fetcher=fetcher,
                sec=sec,
                client=client,
                perm_errored_accounts=perm_errored_accounts,
                succeeded_accounts=succeeded_accounts,
            )
            if raw_items is None:
                continue
            to_insert.extend(
                _collect_insert_tuples_for_post(row, account_row, raw_items, now_iso)
            )
    finally:
        if own_client and client is not None:
            client.close()

    for acc_id in succeeded_accounts - perm_errored_accounts:
        _delete_setting(paths.db_file, f"{COMMENT_FETCH_ERROR_PREFIX}{acc_id}")

    return _insert_new_comment_rows(paths.db_file, to_insert)


__all__ = [
    "account_token",
    "fetch_new_comments",
]
