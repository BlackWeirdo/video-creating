"""Read-only follower count fetchers for YouTube, Facebook Page, Instagram, TikTok, and Threads (WP-3.1, WP-4.4, D14)."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from videocreator.logging_setup import redact_text
from videocreator.paths import AppPaths
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.posting.oauth import TIKTOK_USER_INFO_URL, YOUTUBE_CHANNELS_URL
from videocreator.posting.oauth_refresh import refresh_token_if_needed
from videocreator.posting.threads_metrics import THREADS_API_BASE
from videocreator.secrets_store import SecretsStore

logger = logging.getLogger("videocreator.network.followers")

FOLLOWER_SUPPORTED_PLATFORMS: frozenset[str] = frozenset(
    {"youtube", "facebook", "instagram", "tiktok", "threads"}
)


def parse_tiktok_follower_count(payload: Any) -> int | None:
    """Extracts `data.user.follower_count` from a TikTok `/v2/user/info/` JSON response (D14)."""
    if not isinstance(payload, dict):
        return None
    err = payload.get("error")
    if isinstance(err, dict):
        code = str(err.get("code") or "").strip().lower()
        if code and code != "ok":
            return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    user = data.get("user")
    if not isinstance(user, dict):
        return None
    raw = user.get("follower_count")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = int(raw)
        return val if val >= 0 else None
    except (TypeError, ValueError):
        return None


def parse_threads_follower_count(payload: Any) -> int | None:
    """Extracts `total_value.value` for `followers_count` from a Threads insights JSON response (D14)."""
    if not isinstance(payload, dict) or "error" in payload:
        return None
    rows = payload.get("data")
    if not isinstance(rows, list):
        return None
    for item in rows:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip().lower()
        if name and name != "followers_count":
            continue
        total_val = item.get("total_value")
        if isinstance(total_val, dict):
            raw = total_val.get("value")
            if raw is not None and not isinstance(raw, bool):
                try:
                    val = int(raw)
                    return val if val >= 0 else None
                except (TypeError, ValueError):
                    return None
    return None


def fetch_follower_count(
    paths: AppPaths,
    account_row: dict[str, Any],
    *,
    secrets: SecretsStore | None = None,
    http_client: httpx.Client | None = None,
) -> int | None:
    """Fetches current follower/subscriber count for YouTube, Facebook Page, Instagram, TikTok, or Threads.

    Returns `None` on missing tokens or any HTTP/parsing error (never raises).
    """
    platform = str(account_row.get("platform") or "").strip().lower()
    if platform not in FOLLOWER_SUPPORTED_PLATFORMS:
        return None

    secret_key = str(account_row.get("secret_key") or "").strip()
    if not secret_key:
        return None

    sec = secrets or SecretsStore(paths.secrets_file)
    own_client = http_client is None
    client = http_client or httpx.Client(timeout=20.0)
    try:
        if platform == "youtube":
            try:
                refresh_token_if_needed(
                    paths, account_row, secrets_store=sec, http_client=client
                )
            except Exception as exc:
                logger.warning(
                    "YouTube token refresh failed while reading followers for account #%s: %s",
                    account_row.get("id"),
                    redact_text(str(exc)),
                )

            token = (sec.get(secret_key) or "").strip()
            if not token:
                return None

            resp = client.get(
                YOUTUBE_CHANNELS_URL,
                params={"part": "statistics", "mine": "true"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                logger.warning(
                    "YouTube followers fetch HTTP %s for account #%s",
                    resp.status_code,
                    account_row.get("id"),
                )
                return None
            items = (resp.json() or {}).get("items") or []
            if not items:
                return None
            stats = items[0].get("statistics") or {}
            if stats.get("hiddenSubscriberCount"):
                return None
            raw_sub = stats.get("subscriberCount")
            return int(raw_sub) if raw_sub is not None else None

        if platform == "tiktok":
            try:
                refresh_token_if_needed(
                    paths, account_row, secrets_store=sec, http_client=client
                )
            except Exception as exc:
                logger.warning(
                    "TikTok token refresh failed while reading followers for account #%s: %s",
                    account_row.get("id"),
                    redact_text(str(exc)),
                )

            token = (sec.get(secret_key) or "").strip()
            if not token:
                return None

            resp = client.get(
                TIKTOK_USER_INFO_URL,
                params={"fields": "follower_count"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                logger.warning(
                    "TikTok followers fetch HTTP %s for account #%s",
                    resp.status_code,
                    account_row.get("id"),
                )
                return None
            return parse_tiktok_follower_count(resp.json())

        if platform == "threads":
            try:
                refresh_token_if_needed(
                    paths, account_row, secrets_store=sec, http_client=client
                )
            except Exception as exc:
                logger.warning(
                    "Threads token refresh failed while reading followers for account #%s: %s",
                    account_row.get("id"),
                    redact_text(str(exc)),
                )

            token = (sec.get(secret_key) or "").strip()
            ext_id = str(account_row.get("external_id") or "").strip()
            if not token or not ext_id:
                return None

            resp = client.get(
                f"{THREADS_API_BASE}/{ext_id}/threads_insights",
                params={"metric": "followers_count", "access_token": token},
                timeout=20.0,
            )
            if resp.status_code != 200:
                logger.warning(
                    "Threads followers fetch HTTP %s for account #%s",
                    resp.status_code,
                    account_row.get("id"),
                )
                return None
            return parse_threads_follower_count(resp.json())

        # Facebook Page or Instagram Business/Creator via Graph API
        token = (sec.get(secret_key) or "").strip()
        ext_id = str(account_row.get("external_id") or "").strip()
        if not token or not ext_id:
            return None

        resp = client.get(
            f"{GRAPH_BASE_URL}/{ext_id}",
            params={"fields": "followers_count"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=20.0,
        )
        if resp.status_code != 200:
            logger.warning(
                "%s followers fetch HTTP %s for account #%s",
                platform.capitalize(),
                resp.status_code,
                account_row.get("id"),
            )
            return None
        data = resp.json() or {}
        raw_cnt = data.get("followers_count")
        return int(raw_cnt) if raw_cnt is not None else None
    except Exception as exc:
        logger.warning(
            "Failed fetching follower count for account #%s (%s): %s",
            account_row.get("id"),
            platform,
            redact_text(str(exc)),
        )
        return None
    finally:
        if own_client:
            client.close()
