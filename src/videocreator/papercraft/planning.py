"""Papercraft beat planning rules, channel world lookup, prompt block, and beat normalizer (Papercraft P3)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one
from videocreator.jobs import enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.papercraft.engine import (
    DEFAULT_DURATION_S,
    PRESETS,
    WORLDS,
    probe_papercraft_gpu,
    world_moods,
    world_presets,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND
from videocreator.papercraft.store import create_papercraft_render
from videocreator.paths import AppPaths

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


def filter_papercraft_shots(
    rows: list[dict[str, Any]],
    allowed_worlds: list[str] | tuple[str, ...] | set[str],
    *,
    keep_ids: list[int] | tuple[int, ...] | set[int] = (),
) -> list[dict[str, Any]]:
    """Drops `asset_source == 'papercraft'` rows whose `papercraft_world` is outside `allowed_worlds` (unless `allowed_worlds` is empty or `id` is in `keep_ids`)."""
    allowed_set = {
        str(w).strip()
        for w in allowed_worlds
        if isinstance(w, str) and str(w).strip()
    }
    if not allowed_set:
        return list(rows)
    keep_set = {int(i) for i in keep_ids}
    out: list[dict[str, Any]] = []
    for row in rows:
        src = str(row.get("asset_source") or "").strip().lower()
        if src == "papercraft":
            world = str(row.get("papercraft_world") or "").strip()
            row_id = int(row["id"]) if row.get("id") is not None else -1
            if world not in allowed_set and row_id not in keep_set:
                continue
        out.append(row)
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


def resolve_papercraft_preset_and_mood(
    world: str,
    raw_preset: Any,
    raw_mood: Any,
) -> tuple[str, str]:
    """Resolves valid `(preset, mood)` for `world`, falling back per D5 (`glide` -> first preset; `day` -> first mood)."""
    presets = world_presets(world)
    cand_preset = str(raw_preset or "").strip()
    if cand_preset in presets:
        preset = cand_preset
    elif "glide" in presets:
        preset = "glide"
    else:
        preset = presets[0]

    moods = world_moods(world)
    cand_mood = str(raw_mood or "").strip()
    if cand_mood in moods:
        mood = cand_mood
    elif "day" in moods:
        mood = "day"
    else:
        mood = next(iter(moods))
    return preset, mood


def papercraft_beat_label(world: str, preset: str, mood: str) -> str:
    """Formats the Vietnamese `asset_requests.prompt` label for a papercraft beat (D8)."""
    preset_id, mood_id = resolve_papercraft_preset_and_mood(world, preset, mood)
    world_label = WORLDS[world]["label"]
    preset_label = PRESETS[preset_id]
    mood_label = world_moods(world)[mood_id].lower()
    return f"Cảnh giấy: {world_label} — {preset_label}, {mood_label}"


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

        preset, mood = resolve_papercraft_preset_and_mood(
            world,
            b.get("papercraft_preset"),
            b.get("papercraft_mood"),
        )

        b["visual_source"] = "papercraft"
        b["papercraft_world"] = world
        b["papercraft_preset"] = preset
        b["papercraft_mood"] = mood
        b["product_visible"] = False
        b["shot_id"] = None
        paper_count += 1
        out.append(b)

    return out


def find_or_queue_papercraft_clip(
    paths: AppPaths,
    workspace_id: int,
    *,
    world: str,
    preset: str,
    mood: str,
) -> tuple[int | None, int | None]:
    """Reuses an existing 8s paper clip, attaches to an active render, or queues a new render if GPU is available (D6)."""
    ws_id = int(workspace_id)
    world_id = str(world or "").strip()
    if ws_id <= 0 or world_id not in WORLDS:
        return None, None
    preset_id, mood_id = resolve_papercraft_preset_and_mood(world_id, preset, mood)
    clip_dur = float(PAPERCRAFT_CLIP_S)

    # (a) Reuse an existing succeeded 8s clip in the same workspace whose shot & media file still exist
    succeeded_rows = query_all(
        paths.db_file,
        """
        SELECT r.id AS render_id, r.shot_id, COALESCE(f.path, a.path) AS rel_path
        FROM papercraft_renders r
        JOIN shots s ON s.id = r.shot_id
        LEFT JOIN footage f ON s.footage_id = f.id
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE r.workspace_id = ?
          AND r.world = ?
          AND r.preset = ?
          AND r.mood = ?
          AND ABS(r.duration_s - ?) < 1e-6
          AND r.status = 'succeeded'
          AND r.shot_id IS NOT NULL
        ORDER BY r.id DESC
        """,
        (ws_id, world_id, preset_id, mood_id, clip_dur),
    )
    for row in succeeded_rows:
        rel_path = row.get("rel_path")
        if rel_path and (paths.media_dir / str(rel_path)).is_file():
            return int(row["shot_id"]), int(row["render_id"])

    # (b) Attach to an already queued/running render that still has an active papercraft_render job
    active_row = query_one(
        paths.db_file,
        """
        SELECT r.id AS render_id
        FROM papercraft_renders r
        WHERE r.workspace_id = ?
          AND r.world = ?
          AND r.preset = ?
          AND r.mood = ?
          AND ABS(r.duration_s - ?) < 1e-6
          AND r.status IN ('queued', 'running')
          AND EXISTS (
              SELECT 1
              FROM jobs j
              WHERE j.kind = ?
                AND j.ref_id = r.id
                AND j.status IN ('queued', 'running', 'waiting_quota')
          )
        ORDER BY r.id DESC
        LIMIT 1
        """,
        (ws_id, world_id, preset_id, mood_id, clip_dur, PAPERCRAFT_JOB_KIND),
    )
    if active_row is not None:
        return None, int(active_row["render_id"])

    # (c) Queue a fresh 8s render when Chrome GPU is available
    gpu = probe_papercraft_gpu()
    if not bool(gpu.get("available")):
        return None, None

    new_render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world=world_id,
        preset=preset_id,
        mood=mood_id,
        duration_s=clip_dur,
    )
    new_render_id = int(new_render["id"])
    enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=new_render_id,
        workspace_id=ws_id,
        dedupe_active=True,
    )
    return None, new_render_id
