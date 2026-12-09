"""Papercraft beat planning rules, channel world lookup, prompt block, and beat normalizer (Papercraft P3)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.db import query_one
from videocreator.jsonutil import loads_or
from videocreator.papercraft.engine import (
    DEFAULT_DURATION_S,
    PRESETS,
    WORLDS,
    world_moods,
    world_presets,
)

PAPERCRAFT_CLIP_S = DEFAULT_DURATION_S
MAX_PAPERCRAFT_BEATS = 2

_PAPERCRAFT_BEAT_KEYS: tuple[str, ...] = (
    "papercraft_world",
    "papercraft_preset",
    "papercraft_mood",
)


def channel_papercraft_worlds(db_file: Path, workspace_id: int | None) -> list[str]:
    """Returns the ordered, deduplicated valid papercraft world IDs enabled for a `full_ai` channel."""
    if workspace_id is None or int(workspace_id) <= 0:
        return []
    ws_id = int(workspace_id)
    ws_row = query_one(
        db_file,
        "SELECT content_policy FROM workspaces WHERE id = ?",
        (ws_id,),
    )
    if ws_row is None or str(ws_row.get("content_policy") or "") != "full_ai":
        return []

    prof_row = query_one(
        db_file,
        "SELECT papercraft_worlds_json FROM channel_profiles WHERE workspace_id = ?",
        (ws_id,),
    )
    if prof_row is None:
        return []
    parsed = loads_or(prof_row.get("papercraft_worlds_json"), [])
    if not isinstance(parsed, list):
        return []

    out: list[str] = []
    seen: set[str] = set()
    for item in parsed:
        if not isinstance(item, str):
            continue
        wid = item.strip()
        if wid in WORLDS and wid not in seen:
            seen.add(wid)
            out.append(wid)
    return out


def papercraft_prompt_block(db_file: Path, workspace_id: int | None) -> str:
    """Builds the Vietnamese suggestion-planning prompt section for `workspace_id`, or `''` when disabled."""
    worlds = channel_papercraft_worlds(db_file, workspace_id)
    if not worlds:
        return ""

    world_entries: list[dict[str, Any]] = []
    for wid in worlds:
        meta = WORLDS[wid]
        presets_map = {pid: PRESETS[pid] for pid in world_presets(wid)}
        moods_map = world_moods(wid)
        world_entries.append(
            {
                "id": wid,
                "label": meta["label"],
                "description": meta["description"],
                "presets": presets_map,
                "moods": moods_map,
            }
        )

    return (
        "\n\nCẢNH GIẤY TỰ DỰNG CỦA KÊNH (`visual_source='papercraft'`):\n"
        f"{json.dumps(world_entries, ensure_ascii=False)}\n"
        "- Luật dùng cảnh giấy:\n"
        "  + Dùng `visual_source='papercraft'` cho nhịp không khí, chuyển đoạn hay nhấn cảm xúc KHÔNG cần sản phẩm.\n"
        "  + Chọn thế giới, kiểu quay và bầu không khí hợp nội dung nhịp, điền vào `papercraft_world`, `papercraft_preset`, `papercraft_mood` bằng đúng id đã liệt kê ở trên.\n"
        "  + Với nhịp `papercraft`, đặt `shot_id=null` và `product_visible=false`.\n"
        "  + KHÔNG dùng ở nhịp đầu tiên (index 0); tối đa "
        f"{MAX_PAPERCRAFT_BEATS} nhịp mỗi video; không dùng thay nhịp cần thấy sản phẩm."
    )


def normalize_papercraft_beats(
    beats: list[dict[str, Any]],
    allowed_worlds: list[str] | tuple[str, ...] | set[str],
) -> list[dict[str, Any]]:
    """Pure beat normalizer enforcing Papercraft P3 constraints (D5)."""
    allowed_set = {
        str(w).strip()
        for w in allowed_worlds
        if isinstance(w, str) and str(w).strip() in WORLDS
    }
    out: list[dict[str, Any]] = []
    paper_count = 0

    for idx, raw in enumerate(beats):
        b = dict(raw)
        vsrc = str(b.get("visual_source") or "footage").strip()
        if vsrc != "papercraft":
            for key in _PAPERCRAFT_BEAT_KEYS:
                b.pop(key, None)
            out.append(b)
            continue

        world = str(b.get("papercraft_world") or "").strip()
        if (
            idx == 0
            or not allowed_set
            or world not in allowed_set
            or paper_count >= MAX_PAPERCRAFT_BEATS
        ):
            b["visual_source"] = "ai_broll"
            b["shot_id"] = None
            for key in _PAPERCRAFT_BEAT_KEYS:
                b.pop(key, None)
            out.append(b)
            continue

        presets = world_presets(world)
        raw_preset = str(b.get("papercraft_preset") or "").strip()
        if raw_preset in presets:
            preset = raw_preset
        elif "glide" in presets:
            preset = "glide"
        else:
            preset = presets[0]

        moods = world_moods(world)
        raw_mood = str(b.get("papercraft_mood") or "").strip()
        if raw_mood in moods:
            mood = raw_mood
        elif "day" in moods:
            mood = "day"
        else:
            mood = next(iter(moods))

        b["visual_source"] = "papercraft"
        b["papercraft_world"] = world
        b["papercraft_preset"] = preset
        b["papercraft_mood"] = mood
        b["product_visible"] = False
        b["shot_id"] = None
        paper_count += 1
        out.append(b)

    return out
