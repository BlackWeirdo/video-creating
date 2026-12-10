"""The approval queue as shown to the reviewer: pending videos with parsed plan, captions and checks."""
from __future__ import annotations
from pathlib import Path
from typing import Any

from videocreator.db import query_all
from videocreator.jsonutil import loads_or, parse_int_list
from videocreator.catalog.products import product_name_map


def video_display_fields(row: dict[str, Any], product_map: dict[int, str]) -> dict[str, Any]:
    """A `videos` row with its JSON columns parsed and the names the pages and messages show."""
    plan = loads_or(row.get("plan_json"), {})
    product_ids = parse_int_list(row.get("product_ids_json"))
    return {
        **row,
        "plan": plan,
        "title": plan.get("title") or f"Video #{row['id']}",
        "formula": plan.get("formula") or "hook-first",
        "product_ids": product_ids,
        "product_names": [product_map.get(pid, f"#{pid}") for pid in product_ids],
        "preflight": loads_or(row.get("preflight_json"), {}),
    }


def _classify_broll_row(row: dict[str, Any]) -> tuple[bool, bool]:
    meta = loads_or(row.get("meta_json"), {})
    if isinstance(meta, dict):
        if str(meta.get("source") or "").strip().lower() == "papercraft":
            return False, False
        if bool(meta.get("text_card")) or bool(meta.get("studio_backdrop")):
            return False, False
    tags_str = str(row.get("tags_json") or "")
    meta_str = str(row.get("meta_json") or "")
    if "stock_broll" in tags_str or "stock_broll" in meta_str or "pexels" in meta_str or "pixabay" in meta_str:
        return False, True
    if row.get("asset_kind") == "broll" or "ai_broll" in tags_str or "broll" in tags_str:
        return True, False
    return False, False


def _batch_shot_broll_flags(
    db_file: Path, shot_ids: set[int]
) -> dict[int, tuple[bool, bool]]:
    """Loads B-roll classification for many `shot_id`s in a single query."""
    if not shot_ids:
        return {}
    id_list = sorted(shot_ids)
    placeholders = ",".join("?" for _ in id_list)
    rows = query_all(
        db_file,
        f"""
        SELECT s.id AS shot_id, s.tags_json, a.kind AS asset_kind, a.meta_json
        FROM shots s
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE s.id IN ({placeholders})
        """,
        id_list,
    )
    return {int(r["shot_id"]): _classify_broll_row(r) for r in rows}


def _broll_flags(
    db_file: Path,
    plan: dict[str, Any],
    shot_flags_cache: dict[int, tuple[bool, bool]] | None = None,
) -> tuple[bool, bool]:
    """`(has_ai_broll, has_stock_broll)`: whether any planned shot is backed by an AI or stock B-roll clip."""
    shot_ids = [int(s["shot_id"]) for s in (plan.get("shots") or []) if "shot_id" in s]
    if not shot_ids:
        return False, False
    if shot_flags_cache is None:
        shot_flags_cache = _batch_shot_broll_flags(db_file, set(shot_ids))
    has_ai_broll = False
    has_stock_broll = False
    for sid in shot_ids:
        is_ai, is_stock = shot_flags_cache.get(sid, (False, False))
        has_ai_broll = has_ai_broll or is_ai
        has_stock_broll = has_stock_broll or is_stock
    return has_ai_broll, has_stock_broll


def enrich_approval_video(
    db_file: Path,
    row: dict[str, Any],
    product_map: dict[int, str],
    *,
    shot_flags_cache: dict[int, tuple[bool, bool]] | None = None,
) -> dict[str, Any]:
    item = video_display_fields(row, product_map)
    plan = item["plan"]
    unsupported = loads_or(row.get("unsupported_claims_json"), [])
    plan_caps = plan.get("captions") if isinstance(plan.get("captions"), dict) else {}
    override_caps = loads_or(row.get("captions_json"), {})
    if not isinstance(override_caps, dict):
        override_caps = {}
    # Same order as the posting service: editable entries in `captions_json` win over `plan.captions`.
    captions = {**plan_caps, **override_caps}
    has_ai_broll, has_stock_broll = _broll_flags(db_file, plan, shot_flags_cache=shot_flags_cache)
    return {
        **item,
        "captions": captions,
        "unverified_claims": unsupported or plan.get("unverified_claims") or [],
        "has_ai_broll": has_ai_broll,
        "has_stock_broll": has_stock_broll,
        "has_studio_effects": str(row.get("engine") or "") == "studio",
    }


def list_pending_approval_videos(
    db_file: Path, *, workspace_id: int | None = None
) -> list[dict[str, Any]]:
    product_map = product_name_map(db_file)
    if workspace_id is not None:
        rows = query_all(
            db_file,
            "SELECT * FROM videos WHERE status = 'pending_approval' AND workspace_id = ? ORDER BY id DESC",
            (int(workspace_id),),
        )
    else:
        rows = query_all(
            db_file,
            "SELECT * FROM videos WHERE status = 'pending_approval' ORDER BY id DESC",
        )
    all_shot_ids: set[int] = set()
    for row in rows:
        plan = loads_or(row.get("plan_json"), {})
        for s in plan.get("shots") or []:
            if isinstance(s, dict) and "shot_id" in s:
                try:
                    all_shot_ids.add(int(s["shot_id"]))
                except (TypeError, ValueError):
                    pass
    shot_flags_cache = _batch_shot_broll_flags(db_file, all_shot_ids)
    return [
        enrich_approval_video(db_file, r, product_map, shot_flags_cache=shot_flags_cache)
        for r in rows
    ]
