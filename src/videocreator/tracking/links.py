"""Per-post tracked link builder (`utm_*` for own offers, `{sub_id}` / `sub_id_param` for affiliate offers — WP-2.1)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from videocreator.config import Settings, load_settings
from videocreator.db import get_conn, query_one
from videocreator.offers import (
    SUB_ID_PLACEHOLDER_RE,
    get_offer,
    has_sub_id_placeholder,
    resolve_network_sub_id_param,
)
from videocreator.paths import AppPaths
from videocreator.workspaces import slugify

logger = logging.getLogger("videocreator.tracking.links")

_UTM_KEYS: tuple[str, ...] = ("utm_source", "utm_medium", "utm_campaign", "utm_content")


def video_offer_id(db_file: Path, video_id: int) -> int | None:
    """Returns `suggestions.offer_id` when `video_id` comes from a promo suggestion with an offer (D3)."""
    row = query_one(
        db_file,
        """
        SELECT s.offer_id
        FROM videos v
        JOIN suggestions s ON s.id = v.suggestion_id
        WHERE v.id = ?
          AND s.offer_id IS NOT NULL
          AND COALESCE(s.content_kind, 'promo') != 'growth'
        """,
        (int(video_id),),
    )
    if row is None or row.get("offer_id") is None:
        return None
    return int(row["offer_id"])


def _append_or_replace_query_params(url: str, overrides: list[tuple[str, str]]) -> str:
    parts = urlsplit(url)
    override_keys_lower = {k.lower() for k, _ in overrides}
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in override_keys_lower
    ]
    merged = [*kept, *overrides]
    new_query = urlencode(merged, doseq=True)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def build_tracked_url(
    offer: dict[str, Any],
    *,
    sub_id: str,
    platform: str,
    campaign_slug: str,
    settings: Settings,
) -> tuple[str, str, bool]:
    """Pure URL builder returning `(kind, tracked_url, attributable)` per D4 & D5."""
    offer_kind = str(offer.get("kind") or "").strip()
    clean_plat = str(platform or "").strip().lower()
    clean_sub = str(sub_id or "").strip()
    clean_camp = str(campaign_slug or "").strip()

    if offer_kind == "own":
        source_url = str(offer.get("source_url") or "").strip()
        if not source_url:
            raise ValueError("Offer 'own' thiếu source_url để tạo link UTM.")
        utm_pairs = [
            ("utm_source", clean_plat),
            ("utm_medium", "social"),
            ("utm_campaign", clean_camp),
            ("utm_content", clean_sub),
        ]
        assert tuple(k for k, _ in utm_pairs) == _UTM_KEYS
        return ("utm", _append_or_replace_query_params(source_url, utm_pairs), True)

    if offer_kind == "affiliate":
        aff_url = str(offer.get("affiliate_url") or "").strip()
        if not aff_url:
            raise ValueError("Offer 'affiliate' thiếu affiliate_url.")
        if has_sub_id_placeholder(aff_url):
            replaced = SUB_ID_PLACEHOLDER_RE.sub(clean_sub, aff_url)
            return ("affiliate", replaced, True)
        param_name = resolve_network_sub_id_param(
            str(offer.get("network") or ""),
            settings,
        )
        if param_name:
            tracked = _append_or_replace_query_params(aff_url, [(param_name, clean_sub)])
            return ("affiliate", tracked, True)
        return ("affiliate", aff_url, False)

    raise ValueError(f"Loại offer không hợp lệ: '{offer_kind}'.")


def _serialize_tracked_link(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "workspace_id": int(row["workspace_id"]),
        "offer_id": int(row["offer_id"]),
        "post_id": int(row["post_id"]),
        "video_id": int(row["video_id"]),
        "platform": str(row["platform"]),
        "kind": str(row["kind"]),
        "target_url": str(row["target_url"]),
        "tracked_url": str(row["tracked_url"]),
        "sub_id": str(row["sub_id"]),
        "attributable": bool(row.get("attributable")),
        "created_at": str(row.get("created_at") or ""),
    }


def _resolve_campaign_slug_for_video(
    db_file: Path,
    video_id: int,
    suggestion_id: int | None,
    offer_id: int,
) -> str:
    camp_row = query_one(
        db_file,
        """
        SELECT c.id, c.name
        FROM content_items ci
        JOIN campaigns c ON c.id = ci.campaign_id
        WHERE ci.video_id = ?
           OR (? IS NOT NULL AND ci.suggestion_id = ?)
        ORDER BY ci.id DESC
        LIMIT 1
        """,
        (int(video_id), suggestion_id, suggestion_id),
    )
    if camp_row is not None:
        cid = int(camp_row["id"])
        cname_slug = slugify(str(camp_row.get("name") or ""))
        return f"c{cid}-{cname_slug}"
    return f"offer{int(offer_id)}"


def ensure_tracked_link(
    paths: AppPaths,
    post_row: dict[str, Any],
    video_row: dict[str, Any],
) -> dict[str, Any] | None:
    """Idempotently creates or returns the `tracked_links` row for `post_row` at publish time (D1–D5)."""
    post_id = int(post_row["id"])
    existing = query_one(
        paths.db_file,
        "SELECT * FROM tracked_links WHERE post_id = ?",
        (post_id,),
    )
    if existing is not None:
        return _serialize_tracked_link(existing)

    video_id = int(video_row["id"])
    offer_id = video_offer_id(paths.db_file, video_id)
    if offer_id is None:
        return None

    offer = get_offer(paths.db_file, offer_id)
    if offer is None:
        return None

    offer_kind = str(offer.get("kind") or "").strip()
    if offer_kind == "own" and not str(offer.get("source_url") or "").strip():
        logger.warning(
            "Offer #%s (own) has empty source_url; skipping tracked link for post #%s",
            offer_id,
            post_id,
        )
        return None
    if offer_kind == "affiliate" and not str(offer.get("affiliate_url") or "").strip():
        logger.warning(
            "Offer #%s (affiliate) has empty affiliate_url; skipping tracked link for post #%s",
            offer_id,
            post_id,
        )
        return None

    ws_id = int(video_row.get("workspace_id") or offer.get("workspace_id") or 1)
    platform = str(post_row.get("platform") or "").strip().lower()
    sub_id = f"vc{ws_id}p{post_id}"

    raw_sug_id = video_row.get("suggestion_id")
    sug_id = int(raw_sug_id) if raw_sug_id is not None else None
    campaign_slug = _resolve_campaign_slug_for_video(
        paths.db_file, video_id, sug_id, offer_id
    )

    settings = load_settings(paths.config_file)
    link_kind, tracked_url, attributable = build_tracked_url(
        offer,
        sub_id=sub_id,
        platform=platform,
        campaign_slug=campaign_slug,
        settings=settings,
    )
    target_url = (
        str(offer["source_url"]).strip()
        if link_kind == "utm"
        else str(offer["affiliate_url"]).strip()
    )

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO tracked_links (
                workspace_id, offer_id, post_id, video_id, platform,
                kind, target_url, tracked_url, sub_id, attributable
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(post_id) DO NOTHING
            """,
            (
                ws_id,
                offer_id,
                post_id,
                video_id,
                platform,
                link_kind,
                target_url,
                tracked_url,
                sub_id,
                1 if attributable else 0,
            ),
        )

    saved = query_one(
        paths.db_file,
        "SELECT * FROM tracked_links WHERE post_id = ?",
        (post_id,),
    )
    return _serialize_tracked_link(saved) if saved is not None else None
