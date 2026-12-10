"""Pending plan options persistence and enqueueing `plan` jobs once suggestion assets terminate."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.config import load_settings
from videocreator.db import get_conn, get_write_conn, query_all, query_one
from videocreator.jobs import enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.assembly import ensure_full_ai_canvas_shot
from videocreator.pipeline.assets import ASSET_RESOLVER_PURPOSE
from videocreator.pipeline.assets.beats import existing_usable_shot_ids
from videocreator.pipeline.plan_request import save_plan_request_params
from videocreator.trends.suggestion_formula import load_suggestion_formula
from videocreator.workspaces import require_workspace


def _options_file(paths: AppPaths, suggestion_id: int) -> Path:
    return paths.work_dir / f"asset_resolver_opts_{int(suggestion_id)}.json"


def save_pending_plan_options(
    paths: AppPaths,
    suggestion_id: int,
    *,
    workspace_id: int,
    count: int,
    auto_render: bool,
    voice_lang: str,
    caption_lang: str,
    target_duration_s: float,
) -> None:
    paths.work_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "workspace_id": int(workspace_id),
        "count": max(1, int(count)),
        "auto_render": bool(auto_render),
        "voice_lang": str(voice_lang),
        "caption_lang": str(caption_lang),
        "target_duration_s": float(target_duration_s),
    }
    _options_file(paths, suggestion_id).write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


def load_pending_plan_options(paths: AppPaths, suggestion_id: int) -> dict[str, Any]:
    fp = _options_file(paths, suggestion_id)
    if not fp.is_file():
        return {}
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _merge_formula_shots_for_plan(
    paths: AppPaths,
    *,
    ws_id: int,
    ws_aspect: str,
    formula: dict[str, Any],
    ready_reqs: list[dict[str, Any]],
) -> dict[str, Any]:
    ready_shot_ids = [int(r["shot_id"]) for r in ready_reqs if r.get("shot_id") is not None]
    usable_ids = existing_usable_shot_ids(paths, ws_id)

    beat_map_by_idx: dict[int, dict[str, Any]] = {}
    for m in formula.get("beat_shot_map") or []:
        if isinstance(m, dict) and m.get("beat_index") is not None and m.get("shot_id") is not None:
            try:
                b_i = int(m["beat_index"])
                s_i = int(m["shot_id"])
            except (TypeError, ValueError):
                continue
            if s_i in usable_ids:
                beat_map_by_idx[b_i] = {
                    "beat_index": b_i,
                    "shot_id": s_i,
                    "role": str(m.get("role") or "closeup"),
                }
    for b_idx, b_item in enumerate(formula.get("beats") or []):
        if not isinstance(b_item, dict) or b_item.get("shot_id") is None:
            continue
        try:
            b_sid = int(b_item["shot_id"])
        except (TypeError, ValueError):
            continue
        if b_sid in usable_ids:
            beat_map_by_idx.setdefault(
                b_idx,
                {
                    "beat_index": b_idx,
                    "shot_id": b_sid,
                    "role": str(b_item.get("role") or "closeup"),
                },
            )
    for r in ready_reqs:
        if r.get("shot_id") is None:
            continue
        b_i = int(r["beat_idx"])
        beat_map_by_idx[b_i] = {
            "beat_index": b_i,
            "shot_id": int(r["shot_id"]),
            "role": str(r.get("role") or "closeup"),
        }

    merged_rec_ids: list[int] = []
    for k in sorted(beat_map_by_idx):
        sid = int(beat_map_by_idx[k]["shot_id"])
        if sid not in merged_rec_ids:
            merged_rec_ids.append(sid)
    for sid in ready_shot_ids:
        if sid not in merged_rec_ids:
            merged_rec_ids.append(sid)
    for raw_sid in formula.get("recommended_shot_ids") or []:
        try:
            sid = int(raw_sid)
        except (TypeError, ValueError):
            continue
        if sid in usable_ids and sid not in merged_rec_ids:
            merged_rec_ids.append(sid)

    if not merged_rec_ids and not usable_ids:
        fallback_shot = ensure_full_ai_canvas_shot(paths, ws_id, ws_aspect)
        merged_rec_ids.append(fallback_shot)

    sorted_ready = sorted(
        (r for r in ready_reqs if r.get("shot_id") is not None),
        key=lambda r: (int(r["beat_idx"]), int(r.get("id") or 0)),
    )
    required_shots: list[dict[str, Any]] = []
    seen_req_sids: set[int] = set()
    beats_list = formula.get("beats") if isinstance(formula.get("beats"), list) else []
    for r in sorted_ready:
        sid_val = int(r["shot_id"])
        if sid_val in seen_req_sids:
            continue
        seen_req_sids.add(sid_val)
        b_i = int(r["beat_idx"])
        beat_desc = ""
        if 0 <= b_i < len(beats_list) and isinstance(beats_list[b_i], dict):
            beat_desc = str(beats_list[b_i].get("description") or "").strip()
        req_prompt = str(r.get("prompt") or "").strip()
        note = (beat_desc or req_prompt)[:160]
        required_shots.append(
            {
                "shot_id": sid_val,
                "beat_index": b_i,
                "role": str(r.get("role") or "closeup"),
                "note": note,
            }
        )

    formula["recommended_shot_ids"] = merged_rec_ids
    formula["beat_shot_map"] = [beat_map_by_idx[k] for k in sorted(beat_map_by_idx)]
    formula["required_shots"] = required_shots
    return formula


def enqueue_plan_for_suggestion(
    paths: AppPaths,
    suggestion_id: int,
    ready_reqs: list[dict[str, Any]],
) -> int | None:
    """Builds updated suggestion formula, saves plan request params, and enqueues `plan` once unless the prior `plan` job failed."""
    ref_key = -int(suggestion_id)
    with get_write_conn(paths.db_file) as conn:
        already = conn.execute(
            "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = ? AND status != 'failed' ORDER BY id DESC LIMIT 1",
            (ref_key,),
        ).fetchone()
        if already is not None:
            return int(already["id"])

    sug = query_one(paths.db_file, "SELECT * FROM suggestions WHERE id = ?", (int(suggestion_id),))
    if sug is None:
        return None
    ws_id = int(sug.get("workspace_id") or 1)
    ws = require_workspace(paths.db_file, ws_id)
    ws_aspect = str(ws.get("default_aspect_ratio") or "9:16")

    raw_formula = load_suggestion_formula(paths.db_file, int(suggestion_id)) or {}
    formula = _merge_formula_shots_for_plan(
        paths,
        ws_id=ws_id,
        ws_aspect=ws_aspect,
        formula=raw_formula,
        ready_reqs=ready_reqs,
    )

    stored_formula = loads_or(sug.get("formula_json"), {})
    if not isinstance(stored_formula, dict):
        stored_formula = {}
    stored_formula["recommended_shot_ids"] = formula["recommended_shot_ids"]
    stored_formula["beat_shot_map"] = formula["beat_shot_map"]
    stored_formula["required_shots"] = formula["required_shots"]
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE suggestions SET formula_json = ? WHERE id = ?",
            (json.dumps(stored_formula, ensure_ascii=False), int(suggestion_id)),
        )

    opts = load_pending_plan_options(paths, int(suggestion_id))
    cfg = load_settings(paths.config_file)
    voice_lang = str(opts.get("voice_lang") or cfg.telegram.default_voice_lang or "none")
    if voice_lang not in ("none", "vi", "en"):
        voice_lang = "none"
    caption_lang = str(opts.get("caption_lang") or cfg.telegram.default_caption_lang or "vi")
    if caption_lang not in ("vi", "en"):
        caption_lang = "vi"
    target_dur = float(opts.get("target_duration_s") or 15.0)

    save_plan_request_params(
        paths,
        ref_key,
        count=max(1, int(opts.get("count") or 1)),
        voice_lang=voice_lang,  # type: ignore[arg-type]
        caption_lang=caption_lang,  # type: ignore[arg-type]
        target_duration_s=target_dur,
        formula=formula,
        suggestion_id=int(suggestion_id),
        auto_render=bool(opts.get("auto_render", False)),
        workspace_id=ws_id,
    )
    _options_file(paths, int(suggestion_id)).unlink(missing_ok=True)
    return enqueue_job(paths.db_file, "plan", ref_id=ref_key, workspace_id=ws_id, dedupe_active=True)


def finalize_suggestion_assets_into_plan(paths: AppPaths, suggestion_id: int) -> int | None:
    """Enqueues `plan` once every `asset_requests` row for `suggestion_id` is terminal."""
    all_reqs = query_all(
        paths.db_file,
        "SELECT * FROM asset_requests WHERE suggestion_id = ? ORDER BY beat_idx ASC, id ASC",
        (int(suggestion_id),),
    )
    if not all_reqs:
        return None
    if any(str(r["status"]) in ("pending", "generating") for r in all_reqs):
        return None
    active_muse = query_one(
        paths.db_file,
        """
        SELECT 1 AS c
        FROM muse_tasks
        WHERE purpose = ? AND ref_type = 'suggestion' AND ref_id = ?
          AND status IN ('pending', 'waiting_quota', 'submitted', 'importing')
        LIMIT 1
        """,
        (ASSET_RESOLVER_PURPOSE, int(suggestion_id)),
    )
    if active_muse is not None:
        return None

    ready_reqs = [
        r for r in all_reqs if str(r["status"]) == "ready" and r.get("shot_id") is not None
    ]
    return enqueue_plan_for_suggestion(paths, int(suggestion_id), ready_reqs)


__all__ = [
    "enqueue_plan_for_suggestion",
    "finalize_suggestion_assets_into_plan",
    "load_pending_plan_options",
    "save_pending_plan_options",
]
