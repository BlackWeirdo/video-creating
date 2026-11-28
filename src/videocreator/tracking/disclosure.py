"""Detects AI-generated visuals and promotional/affiliate status for public caption disclosures (WP-2.7, D24–D25)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from videocreator.config import load_settings
from videocreator.db import query_all, query_one
from videocreator.jsonutil import loads_or
from videocreator.offers import get_offer
from videocreator.paths import AppPaths
from videocreator.tracking.links import video_offer_id


def _resolve_db_file(db: Path | AppPaths) -> Path:
    return db.db_file if isinstance(db, AppPaths) else Path(db)


def video_uses_ai_visuals(db: Path | AppPaths, video_id: int) -> bool:
    """Returns True when `video_id` uses AI-generated visuals per D24 (excluding `studio_backdrop` & `text_card`)."""
    db_file = _resolve_db_file(db)
    row = query_one(db_file, "SELECT plan_json FROM videos WHERE id = ?", (int(video_id),))
    if row is None:
        return False

    plan = loads_or(row.get("plan_json"), {})
    if not isinstance(plan, dict):
        return False

    if plan.get("ai_generated_product") is True:
        return True

    raw_shots = plan.get("shots")
    if not isinstance(raw_shots, list):
        return False

    shot_ids = sorted(
        {
            int(s.get("shot_id") or 0)
            for s in raw_shots
            if isinstance(s, dict) and int(s.get("shot_id") or 0) > 0
        }
    )
    if not shot_ids:
        return False

    placeholders = ",".join("?" for _ in shot_ids)
    shot_rows = query_all(
        db_file,
        f"""
        SELECT s.id, s.tags_json, a.meta_json
        FROM shots s
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE s.id IN ({placeholders})
        """,
        shot_ids,
    )
    for sr in shot_rows:
        meta = loads_or(sr.get("meta_json"), {})
        if not isinstance(meta, dict):
            meta = {}
        # D24: locally rendered backdrops and text cards are NOT AI-generated visuals
        if bool(meta.get("studio_backdrop")) or bool(meta.get("text_card")):
            continue
        if str(meta.get("source") or "").strip().lower() == "muse":
            return True

        tags = loads_or(sr.get("tags_json"), [])
        if isinstance(tags, list) and any(
            str(t).strip().lower() == "ai_broll" for t in tags
        ):
            return True

    return False


def disclosure_for_video(
    paths: AppPaths,
    video_row: dict[str, Any],
) -> dict[str, bool]:
    """Resolves `{"is_ad": bool, "is_affiliate": bool, "uses_ai": bool}` for `video_row` (D3, D24, D25)."""
    vid = int(video_row.get("id") or 0)
    if vid <= 0:
        return {"is_ad": False, "is_affiliate": False, "uses_ai": False}

    is_ad = False
    is_affiliate = False
    offer_id = video_offer_id(paths.db_file, vid)
    if offer_id is not None:
        offer = get_offer(paths.db_file, offer_id)
        if offer is not None:
            is_ad = True
            is_affiliate = str(offer.get("kind") or "").strip().lower() == "affiliate"

    uses_ai = video_uses_ai_visuals(paths.db_file, vid)
    return {
        "is_ad": is_ad,
        "is_affiliate": is_affiliate,
        "uses_ai": uses_ai,
    }


def should_send_api_ai_flag(
    paths: AppPaths,
    video_id: int | None,
    *,
    video_row: dict[str, Any] | None = None,
) -> bool:
    """Returns True only when `disclosure.api_ai_flags` is enabled and the video uses AI visuals (WP-3.8, D22)."""
    if not load_settings(paths.config_file).disclosure.api_ai_flags:
        return False
    if video_row is not None:
        return bool(disclosure_for_video(paths, video_row)["uses_ai"])
    vid = int(video_id or 0)
    if vid <= 0:
        return False
    return bool(disclosure_for_video(paths, {"id": vid})["uses_ai"])


def should_send_api_ad_flag(
    paths: AppPaths,
    video_id: int | None,
    *,
    video_row: dict[str, Any] | None = None,
) -> dict[str, bool] | None:
    """Returns `{'is_affiliate': bool}` when `disclosure.api_ad_flags` is enabled and video is promotional; else `None` (P4-D15)."""
    if not load_settings(paths.config_file).disclosure.api_ad_flags:
        return None
    if video_row is not None:
        disc = disclosure_for_video(paths, video_row)
    else:
        vid = int(video_id or 0)
        if vid <= 0:
            return None
        disc = disclosure_for_video(paths, {"id": vid})
    if not disc["is_ad"]:
        return None
    return {"is_affiliate": bool(disc["is_affiliate"])}
