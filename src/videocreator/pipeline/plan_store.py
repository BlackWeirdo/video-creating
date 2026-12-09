"""Database side of the planner: source shots, existing plans for deduplication, saving a plan."""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one
from videocreator.jsonutil import parse_int_list, parse_str_list
from videocreator.papercraft.planning import (
    channel_papercraft_worlds,
    filter_papercraft_shots,
)
from videocreator.paths import AppPaths


LIBRARY_SHOT_LIMIT = 40


def _shot_products(row: dict[str, Any]) -> list[int]:
    return parse_int_list(row.get("product_ids_json"))


def select_library_shots(
    rows: list[dict[str, Any]],
    preferred_ids: list[int] | None,
    limit: int = LIBRARY_SHOT_LIMIT,
    *,
    collection: bool = False,
) -> list[dict[str, Any]]:
    """Picks at most `limit` library shots for one script request; `rows` are ordered best first.

    With suggested shots, the script stays on their main product: those shots first, then other
    shots of that product and shots without a product. Without them, product groups take turns so
    every product is represented. A collection formula may mix products, so no product filter."""
    by_id = {int(r["id"]): r for r in rows}
    preferred = [by_id[i] for i in (preferred_ids or []) if i in by_id]
    if preferred and not collection:
        counts: dict[int, int] = {}
        for r in preferred:
            for pid in _shot_products(r):
                counts[pid] = counts.get(pid, 0) + 1
        focus = max(counts, key=lambda p: counts[p]) if counts else None
        chosen = [r for r in preferred if focus is None or not _shot_products(r) or focus in _shot_products(r)]
        chosen_ids = {int(r["id"]) for r in chosen}
        for r in rows:
            if len(chosen) >= limit:
                break
            pids = _shot_products(r)
            if int(r["id"]) not in chosen_ids and (not pids or focus is None or focus in pids):
                chosen.append(r)
        return chosen[:limit]

    groups: dict[int | None, list[dict[str, Any]]] = {}
    for r in preferred + rows:
        pids = _shot_products(r)
        groups.setdefault(pids[0] if pids else None, []).append(r)
    chosen, seen = [], set()
    while len(chosen) < limit and any(groups.values()):
        for key in list(groups):
            if not groups[key] or len(chosen) >= limit:
                continue
            r = groups[key].pop(0)
            if int(r["id"]) not in seen:
                seen.add(int(r["id"]))
                chosen.append(r)
    return chosen


def load_source_shots(
    paths: AppPaths,
    footage_id: int | None,
    *,
    preferred_shot_ids: list[int] | None = None,
    collection: bool = False,
    workspace_id: int | None = None,
    required_shot_ids: list[int] | set[int] | tuple[int, ...] | None = None,
    papercraft_worlds: list[str] | tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Shots of one footage, or a focused part of the shot library when `footage_id` is None.

    Library mode offers described shots (the writer can see what they show) and at most
    `LIBRARY_SHOT_LIMIT` of them, see `select_library_shots`. Shots a suggestion recommends are
    kept even if undescribed; a library with no description at all falls back to every shot."""
    if footage_id is None:
        req_list = list(dict.fromkeys(int(i) for i in (required_shot_ids or [])))
        req_set = set(req_list)
        wanted = set(preferred_shot_ids or []) | req_set
        has_ws = workspace_id is not None and int(workspace_id) > 0
        allowed_worlds: list[str] = (
            list(papercraft_worlds)
            if papercraft_worlds is not None
            else (
                channel_papercraft_worlds(paths.db_file, int(workspace_id))  # type: ignore[arg-type]
                if has_ws
                else []
            )
        )
        all_shots: list[dict[str, Any]] = []
        if has_ws:
            all_shots = query_all(
                paths.db_file,
                """
                SELECT s.*,
                       COALESCE(json_extract(a.meta_json, '$.text_card'), 0) AS is_text_card,
                       COALESCE(json_extract(a.meta_json, '$.studio_backdrop'), 0) AS is_backdrop,
                       json_extract(a.meta_json, '$.source') AS asset_source,
                       json_extract(a.meta_json, '$.world') AS papercraft_world
                FROM shots s
                LEFT JOIN footage f ON s.footage_id = f.id
                LEFT JOIN assets a ON s.asset_id = a.id
                WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
                  AND COALESCE(json_extract(a.meta_json, '$.fidelity_rejected'), 0) != 1
                ORDER BY s.quality DESC, s.id ASC
                """,
                (int(workspace_id),),  # type: ignore[arg-type]
            )
            all_shots = filter_papercraft_shots(all_shots, allowed_worlds, keep_ids=req_set)
            has_real_shot = any(
                int(r.get("is_text_card") or 0) != 1 and int(r.get("is_backdrop") or 0) != 1
                for r in all_shots
            )
            all_shots = [
                r
                for r in all_shots
                if (int(r.get("is_text_card") or 0) != 1 or int(r["id"]) in wanted)
                and (not has_real_shot or int(r.get("is_backdrop") or 0) != 1 or int(r["id"]) in wanted)
            ]
        if not all_shots and workspace_id is None:
            all_shots = query_all(
                paths.db_file,
                """
                SELECT s.*,
                       COALESCE(json_extract(a.meta_json, '$.text_card'), 0) AS is_text_card,
                       COALESCE(json_extract(a.meta_json, '$.studio_backdrop'), 0) AS is_backdrop,
                       json_extract(a.meta_json, '$.source') AS asset_source,
                       json_extract(a.meta_json, '$.world') AS papercraft_world
                FROM shots s
                LEFT JOIN assets a ON s.asset_id = a.id
                WHERE COALESCE(json_extract(a.meta_json, '$.fidelity_rejected'), 0) != 1
                ORDER BY s.quality DESC, s.id ASC
                """,
            )
            has_real_shot = any(
                int(r.get("is_text_card") or 0) != 1 and int(r.get("is_backdrop") or 0) != 1
                for r in all_shots
            )
            all_shots = [
                r
                for r in all_shots
                if (int(r.get("is_text_card") or 0) != 1 or int(r["id"]) in wanted)
                and (not has_real_shot or int(r.get("is_backdrop") or 0) != 1 or int(r["id"]) in wanted)
            ]
        if not all_shots and has_ws:
            ws_row = query_one(
                paths.db_file,
                "SELECT content_policy, default_aspect_ratio FROM workspaces WHERE id = ?",
                (int(workspace_id),),  # type: ignore[arg-type]
            )
            if ws_row and str(ws_row.get("content_policy") or "") in ("hybrid_remix", "full_ai"):
                from videocreator.pipeline.assembly import ensure_full_ai_canvas_shot

                ensure_full_ai_canvas_shot(
                    paths,
                    int(workspace_id),  # type: ignore[arg-type]
                    str(ws_row.get("default_aspect_ratio") or "9:16"),
                )
                all_shots = query_all(
                    paths.db_file,
                    """
                    SELECT s.*,
                           COALESCE(json_extract(a.meta_json, '$.text_card'), 0) AS is_text_card,
                           json_extract(a.meta_json, '$.source') AS asset_source,
                           json_extract(a.meta_json, '$.world') AS papercraft_world
                    FROM shots s
                    LEFT JOIN footage f ON s.footage_id = f.id
                    LEFT JOIN assets a ON s.asset_id = a.id
                    WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
                      AND COALESCE(json_extract(a.meta_json, '$.fidelity_rejected'), 0) != 1
                    ORDER BY s.quality DESC, s.id ASC
                    """,
                    (int(workspace_id),),  # type: ignore[arg-type]
                )
                all_shots = filter_papercraft_shots(all_shots, allowed_worlds, keep_ids=req_set)
                all_shots = [
                    r for r in all_shots if int(r.get("is_text_card") or 0) != 1 or int(r["id"]) in wanted
                ]
        if not all_shots:
            raise ValueError("Kho shot hiện đang trống; hãy nạp và phân tích footage trước")
        described = [
            r for r in all_shots if str(r.get("description") or "").strip() or int(r["id"]) in wanted
        ]
        pool = described or all_shots
        if not req_list:
            return select_library_shots(pool, preferred_shot_ids, collection=collection)

        eff_preferred = list(
            dict.fromkeys([*req_list, *(int(i) for i in (preferred_shot_ids or []))])
        )
        eff_limit = max(LIBRARY_SHOT_LIMIT, len(req_list))
        selected = select_library_shots(
            pool,
            eff_preferred,
            limit=eff_limit,
            collection=collection,
        )
        pool_by_id = {int(r["id"]): r for r in pool}
        selected_ids = {int(r["id"]) for r in selected}
        for rid in req_list:
            if rid in pool_by_id and rid not in selected_ids:
                if len(selected) >= eff_limit:
                    for idx in range(len(selected) - 1, -1, -1):
                        if int(selected[idx]["id"]) not in req_set:
                            selected_ids.discard(int(selected[idx]["id"]))
                            selected.pop(idx)
                            break
                selected.append(pool_by_id[rid])
                selected_ids.add(rid)
        return selected
    footage = query_one(paths.db_file, "SELECT * FROM footage WHERE id = ?", (footage_id,))
    if footage is None:
        raise LookupError(f"Footage #{footage_id} not found")
    raw_shots = query_all(
        paths.db_file,
        "SELECT * FROM shots WHERE footage_id = ? ORDER BY idx ASC",
        (footage_id,),
    )
    if not raw_shots:
        raise ValueError(f"Footage #{footage_id} has no shots; run analyse first")
    return raw_shots


def with_parsed_lists(shot_row: dict[str, Any]) -> dict[str, Any]:
    """Adds `product_ids` and `tags` parsed from the row's JSON columns."""
    product_ids = parse_int_list(shot_row.get("product_ids_json"))
    tags = parse_str_list(shot_row.get("tags_json"))
    return {**shot_row, "product_ids": product_ids, "tags": tags}


def existing_plan_index(
    db_file: Path,
    shot_ids: set[int],
    *,
    exclude_video_id: int | None = None,
) -> tuple[list[set[int]], set[str]]:
    """Shot sets and formulas of live videos sharing any of `shot_ids` (for Jaccard deduplication)."""
    existing_sets: list[set[int]] = []
    existing_formulas: set[str] = set()
    existing_videos = query_all(
        db_file,
        "SELECT id, plan_json FROM videos WHERE status != 'rejected' AND status != 'superseded' ORDER BY id ASC",
    )
    for video in existing_videos:
        if exclude_video_id is not None and int(video["id"]) == int(exclude_video_id):
            continue
        try:
            plan = json.loads(video.get("plan_json") or "{}")
            plan_shot_ids = {int(x["shot_id"]) for x in plan.get("shots", []) if "shot_id" in x}
            if not plan_shot_ids & shot_ids:
                continue
            existing_sets.append(plan_shot_ids)
            if plan.get("formula"):
                existing_formulas.add(str(plan["formula"]).lower())
        except Exception:
            continue
    return existing_sets, existing_formulas


def superseded_chain_index(db_file: Path, video_id: int) -> tuple[list[set[int]], set[str]]:
    """Shot sets and formulas of `supersedes_id` ancestors so a redo cannot repeat an earlier attempt."""
    sets: list[set[int]] = []
    formulas: set[str] = set()
    row = query_one(db_file, "SELECT supersedes_id FROM videos WHERE id = ?", (video_id,))
    cur_parent = int(row["supersedes_id"]) if row and row.get("supersedes_id") else None
    seen: set[int] = set()
    while cur_parent is not None and cur_parent not in seen:
        seen.add(cur_parent)
        prow = query_one(
            db_file,
            "SELECT plan_json, supersedes_id FROM videos WHERE id = ?",
            (cur_parent,),
        )
        if prow is None:
            break
        try:
            plan = json.loads(prow.get("plan_json") or "{}")
            plan_shot_ids = {int(x["shot_id"]) for x in plan.get("shots", []) if "shot_id" in x}
            if plan_shot_ids:
                sets.append(plan_shot_ids)
            if plan.get("formula"):
                formulas.add(str(plan["formula"]).lower())
        except Exception:
            pass
        cur_parent = int(prow["supersedes_id"]) if prow.get("supersedes_id") else None
    return sets, formulas


def save_plan(
    conn: sqlite3.Connection,
    plan: dict[str, Any],
    *,
    replace_video_id: int | None,
    suggestion_id: int | None,
    auto_render: bool,
    workspace_id: int = 1,
) -> int:
    """Writes a validated plan into the `planned` row being redone, or into a new `videos` row."""
    product_ids_json = json.dumps(plan["product_ids"])
    plan_json = json.dumps(plan, ensure_ascii=False)
    captions_json = json.dumps(plan["captions"], ensure_ascii=False)
    claims_json = json.dumps(plan["unverified_claims"], ensure_ascii=False)
    if replace_video_id is not None:
        conn.execute(
            """
            UPDATE videos
            SET product_ids_json = ?, plan_json = ?, captions_json = ?, unsupported_claims_json = ?
            WHERE id = ? AND status = 'planned'
            """,
            (product_ids_json, plan_json, captions_json, claims_json, replace_video_id),
        )
        return int(replace_video_id)
    eff_ws = max(1, int(workspace_id or 1))
    ws_meta = conn.execute(
        "SELECT style_preset, default_aspect_ratio FROM workspaces WHERE id = ?",
        (eff_ws,),
    ).fetchone()
    style_preset = str(ws_meta["style_preset"] or "tiktok_karaoke") if ws_meta else "tiktok_karaoke"
    aspect_ratio = str(ws_meta["default_aspect_ratio"] or "9:16") if ws_meta else "9:16"
    default_engine = "mpt" if plan["voice_lang"] in ("vi", "en") else "ffmpeg"
    cur = conn.execute(
        """
        INSERT INTO videos (
            workspace_id, footage_id, product_ids_json, engine, status, plan_json,
            voice_lang, caption_lang, captions_json, unsupported_claims_json,
            suggestion_id, auto_render, style_preset, aspect_ratio
        )
        VALUES (?, ?, ?, ?, 'planned', ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            eff_ws,
            plan["footage_id"],
            product_ids_json,
            default_engine,
            plan_json,
            plan["voice_lang"],
            plan["caption_lang"],
            captions_json,
            claims_json,
            suggestion_id,
            1 if auto_render else 0,
            style_preset,
            aspect_ratio,
        ),
    )
    return int(cur.lastrowid or 0)
