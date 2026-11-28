"""Read-only follower count fetchers for YouTube, Facebook Page, and Instagram (WP-3.1, D4)."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from videocreator.logging_setup import redact_text
from videocreator.paths import AppPaths
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.posting.oauth import YOUTUBE_CHANNELS_URL
from videocreator.posting.oauth_refresh import refresh_token_if_needed
from videocreator.secrets_store import SecretsStore

logger = logging.getLogger("videocreator.network.followers")

FOLLOWER_SUPPORTED_PLATFORMS: frozenset[str] = frozenset({"youtube", "facebook", "instagram"})


def fetch_follower_count(
    paths: AppPaths,
    account_row: dict[str, Any],
    *,
    secrets: SecretsStore | None = None,
    http_client: httpx.Client | None = None,
) -> int | None:
    """Fetches current follower/subscriber count for YouTube, Facebook Page, or Instagram (D4).

    Returns `None` for Threads, TikTok, missing tokens, or any HTTP/parsing error (never raises).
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
