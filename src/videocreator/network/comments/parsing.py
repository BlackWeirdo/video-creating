"""Pure platform request builders, HTTP error extraction, and comment response parsers."""
from __future__ import annotations

from typing import Any

import httpx

from videocreator.network.comments import (
    MAX_COMMENTS_PER_POST,
    YOUTUBE_COMMENT_THREADS_URL,
)
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.posting.threads_metrics import THREADS_API_BASE


def extract_http_error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except Exception:
        body = None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or "").strip()
            if msg:
                return msg
        msg = str(body.get("message") or "").strip()
        if msg:
            return msg
    return (resp.text or "").strip()[:200]


def build_youtube_comments_request(
    video_id: str, *, max_results: int = MAX_COMMENTS_PER_POST
) -> tuple[str, dict[str, Any]]:
    return (
        YOUTUBE_COMMENT_THREADS_URL,
        {
            "part": "snippet",
            "videoId": video_id.strip(),
            "order": "time",
            "maxResults": max(1, min(int(max_results), 50)),
        },
    )


def build_facebook_comments_request(
    post_id: str, *, limit: int = MAX_COMMENTS_PER_POST
) -> tuple[str, dict[str, Any]]:
    return (
        f"{GRAPH_BASE_URL}/{post_id.strip()}/comments",
        {
            "fields": "id,from,message,created_time",
            "order": "reverse_chronological",
            "limit": max(1, min(int(limit), 50)),
        },
    )


def build_instagram_comments_request(
    media_id: str, *, limit: int = MAX_COMMENTS_PER_POST
) -> tuple[str, dict[str, Any]]:
    return (
        f"{GRAPH_BASE_URL}/{media_id.strip()}/comments",
        {
            "fields": "id,text,timestamp,username,from",
            "limit": max(1, min(int(limit), 50)),
        },
    )


def build_threads_comments_request(
    media_id: str, token: str, *, limit: int = MAX_COMMENTS_PER_POST
) -> tuple[str, dict[str, Any]]:
    return (
        f"{THREADS_API_BASE}/{media_id.strip()}/replies",
        {
            "fields": "id,text,timestamp,username,from,is_reply_owned_by_me",
            "limit": max(1, min(int(limit), 50)),
            "access_token": token,
        },
    )


def build_youtube_reply_payload(parent_comment_id: str, text: str) -> dict[str, Any]:
    return {
        "snippet": {
            "parentId": parent_comment_id.strip(),
            "textOriginal": text.strip(),
        }
    }


def build_threads_reply_params(text: str, reply_to_id: str, token: str) -> dict[str, str]:
    return {
        "media_type": "TEXT",
        "text": text.strip(),
        "reply_to_id": reply_to_id.strip(),
        "access_token": token,
    }


def parse_youtube_comments(payload: Any, *, own_channel_id: str = "") -> list[dict[str, str]]:
    """Extracts top-level YouTube comments from `commentThreads.list`, skipping own-channel comments."""
    if not isinstance(payload, dict) or "error" in payload:
        return []
    items = payload.get("items")
    if not isinstance(items, list):
        return []
    own_id = own_channel_id.strip()
    out: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        top_thread = (item.get("snippet") or {}).get("topLevelComment") or {}
        if not isinstance(top_thread, dict):
            continue
        cid = str(top_thread.get("id") or "").strip()
        snip = top_thread.get("snippet") or {}
        if not isinstance(snip, dict):
            continue
        author_ch = str((snip.get("authorChannelId") or {}).get("value") or "").strip()
        if own_id and author_ch == own_id:
            continue
        text = str(snip.get("textOriginal") or snip.get("textDisplay") or "").strip()
        if not cid or not text:
            continue
        out.append(
            {
                "external_comment_id": cid,
                "author": str(snip.get("authorDisplayName") or "").strip(),
                "comment_text": text,
                "commented_at": str(snip.get("publishedAt") or "").strip(),
            }
        )
    return out


def parse_facebook_comments(payload: Any, *, own_account_id: str = "") -> list[dict[str, str]]:
    """Extracts Facebook Page comments from Graph `/{post-id}/comments`, skipping own-page comments."""
    if not isinstance(payload, dict) or "error" in payload:
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []
    own_id = own_account_id.strip()
    out: list[dict[str, str]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        from_obj = item.get("from") or {}
        if not isinstance(from_obj, dict):
            from_obj = {}
        from_id = str(from_obj.get("id") or "").strip()
        if own_id and from_id == own_id:
            continue
        text = str(item.get("message") or "").strip()
        if not cid or not text:
            continue
        out.append(
            {
                "external_comment_id": cid,
                "author": str(from_obj.get("name") or "").strip(),
                "comment_text": text,
                "commented_at": str(item.get("created_time") or "").strip(),
            }
        )
    return out


def parse_instagram_comments(
    payload: Any, *, own_account_id: str = "", own_username: str = ""
) -> list[dict[str, str]]:
    """Extracts Instagram media comments from Graph `/{media-id}/comments`, skipping own-account comments."""
    if not isinstance(payload, dict) or "error" in payload:
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []
    own_id = own_account_id.strip()
    own_user = own_username.strip().lstrip("@").lower()
    out: list[dict[str, str]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        from_obj = item.get("from") or {}
        if not isinstance(from_obj, dict):
            from_obj = {}
        from_id = str(from_obj.get("id") or "").strip()
        username = str(item.get("username") or from_obj.get("username") or "").strip()
        if own_id and from_id == own_id:
            continue
        if own_user and username.lstrip("@").lower() == own_user:
            continue
        text = str(item.get("text") or "").strip()
        if not cid or not text:
            continue
        out.append(
            {
                "external_comment_id": cid,
                "author": username,
                "comment_text": text,
                "commented_at": str(item.get("timestamp") or "").strip(),
            }
        )
    return out


def parse_threads_comments(
    payload: Any, *, own_account_id: str = "", own_username: str = ""
) -> list[dict[str, str]]:
    """Extracts Threads replies from `/{media-id}/replies`, skipping own-account replies."""
    if not isinstance(payload, dict) or "error" in payload:
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []
    own_id = own_account_id.strip()
    own_user = own_username.strip().lstrip("@").lower()
    out: list[dict[str, str]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        if item.get("is_reply_owned_by_me"):
            continue
        from_obj = item.get("from") or {}
        if not isinstance(from_obj, dict):
            from_obj = {}
        from_id = str(from_obj.get("id") or "").strip()
        username = str(item.get("username") or from_obj.get("username") or "").strip()
        if own_id and from_id == own_id:
            continue
        if own_user and username.lstrip("@").lower() == own_user:
            continue
        cid = str(item.get("id") or "").strip()
        text = str(item.get("text") or "").strip()
        if not cid or not text:
            continue
        out.append(
            {
                "external_comment_id": cid,
                "author": username,
                "comment_text": text,
                "commented_at": str(item.get("timestamp") or "").strip(),
            }
        )
    return out


__all__ = [
    "build_facebook_comments_request",
    "build_instagram_comments_request",
    "build_threads_comments_request",
    "build_threads_reply_params",
    "build_youtube_comments_request",
    "build_youtube_reply_payload",
    "extract_http_error_detail",
    "parse_facebook_comments",
    "parse_instagram_comments",
    "parse_threads_comments",
    "parse_youtube_comments",
]
