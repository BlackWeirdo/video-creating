"""Remix script planner, product fact-checking, and Jaccard deduplication (Phase 04)."""
from __future__ import annotations

import logging
import math
import re
from typing import Any, Literal

from videocreator.ai import AIProvider, get_provider
from videocreator.approvals import recent_feedback_hint
from videocreator.channels.profiles import channel_brief
from videocreator.db import get_conn, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.catalog.offers import get_offer
from videocreator.papercraft.planning import channel_papercraft_worlds
from videocreator.paths import AppPaths
from videocreator.pipeline.plan_prompts import (
    build_script_prompt,
    build_shot_mapping_prompt,
    check_plan_facts,
    max_words_per_line,
    script_word_target,
)
from videocreator.pipeline.plan_schema import (
    WORDS_PER_SECOND,
    PlannedShot,
    ScriptBatch,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.pipeline.plan_store import (
    existing_plan_index,
    load_source_shots,
    save_plan,
    superseded_chain_index,
    with_parsed_lists,
)
from videocreator.pipeline.plan_validate import (
    is_collection_formula,
    jaccard_similarity,
    plan_shot_rule_problems,
    validate_and_normalize_plan,
)
from videocreator.catalog.products import list_products
from videocreator.workspaces import channel_label

logger = logging.getLogger("videocreator.pipeline.planner")

_PROMPT_PRIOR_SETS_LIMIT = 5
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")


def suggested_line_count(
    *,
    target_duration_s: float,
    cut_pace_s: float | None,
    word_budget: int,
    voice_lang: str,
    required_count: int = 0,
) -> int:
    """Suggested Step-1 line count bounded to `[3, 12]`, sized for both cut pace and word budget."""
    pace = float(cut_pace_s) if (cut_pace_s is not None and float(cut_pace_s) > 0) else 2.5
    by_pace = round(target_duration_s / pace)
    by_words = math.ceil(script_word_target(word_budget) / max_words_per_line(voice_lang))
    return min(12, max(3, by_pace, by_words, int(required_count)))


def split_long_lines(lines: list[str], max_words: int) -> list[str]:
    """Splits non-hook lines exceeding `max_words` at sentence boundaries and greedily merges short adjacent sentences."""
    out: list[str] = []
    for idx, line in enumerate(lines):
        if idx == 0 or not line.strip() or len(line.split()) <= max_words:
            out.append(line)
            continue
        parts = [p for p in _SENTENCE_SPLIT_RE.split(line.strip()) if p]
        if len(parts) <= 1:
            out.append(line)
            continue
        cur = parts[0]
        cur_words = len(cur.split())
        for part in parts[1:]:
            part_words = len(part.split())
            if cur_words + part_words <= max_words:
                cur = f"{cur} {part}"
                cur_words += part_words
            else:
                out.append(cur)
                cur = part
                cur_words = part_words
        out.append(cur)
    return out


def _unique_shot_descriptions(shots: list[dict[str, Any]], limit: int = 40) -> list[str]:
    """Deduplicated non-empty shot descriptions (no IDs, capped at `limit`) for step-1 scripting."""
    seen: set[str] = set()
    descriptions: list[str] = []
    for shot in shots:
        desc = str(shot.get("description") or "").strip()
        if not desc:
            continue
        key = desc.lower()
        if key in seen:
            continue
        seen.add(key)
        descriptions.append(desc)
        if len(descriptions) >= limit:
            break
    return descriptions


def create_remix_plans(
    paths: AppPaths,
    footage_id: int | None = None,
    *,
    count: int = 3,
    voice_lang: Literal["none", "vi", "en"] = "vi",
    caption_lang: Literal["vi", "en"] = "vi",
    target_duration_s: float = 15.0,
    formula: dict[str, Any] | str | None = None,
    suggestion_id: int | None = None,
    auto_render: bool = False,
    preset_body: str | None = None,
    writer_provider: AIProvider | None = None,
    checker_provider: AIProvider | None = None,
    replace_video_id: int | None = None,
    fix_hint: str | None = None,
    workspace_id: int | None = None,
) -> list[int]:
    """Generates `count` remix plans for `footage_id` (or the whole shot library when `footage_id` is None/0),
    validates, deduplicates via Jaccard, runs fact-checking (`BR-PRD-06`), and inserts rows into `videos`.

    With `replace_video_id` the single new plan is written into that existing `planned` row instead
    (used by "redo"); rendering is then queued by the caller."""
    if replace_video_id is not None:
        count = 1
        auto_render = False
    from videocreator.jobs import enqueue_job

    use_library = footage_id is None or int(footage_id) <= 0
    source_footage_id: int | None = None if use_library else int(footage_id)  # type: ignore[arg-type]

    eff_ws_id = int(workspace_id) if workspace_id is not None and int(workspace_id) > 0 else 0
    if eff_ws_id <= 0 and source_footage_id is not None:
        ftg_ws = query_one(
            paths.db_file, "SELECT workspace_id FROM footage WHERE id = ?", (source_footage_id,)
        )
        eff_ws_id = int((ftg_ws or {}).get("workspace_id") or 0)
    sug_row: dict[str, Any] | None = None
    if suggestion_id is not None:
        sug_row = query_one(
            paths.db_file,
            "SELECT workspace_id, content_kind, offer_id, formula_json FROM suggestions WHERE id = ?",
            (int(suggestion_id),),
        )
    if eff_ws_id <= 0 and sug_row is not None:
        eff_ws_id = int(sug_row.get("workspace_id") or 0)
    if eff_ws_id <= 0:
        eff_ws_id = 1

    formula_dict = dict(formula) if isinstance(formula, dict) else {}
    if sug_row is not None:
        stored_f = loads_or(sug_row.get("formula_json"), {})
        if isinstance(stored_f, dict):
            for k, v in stored_f.items():
                formula_dict.setdefault(k, v)
        if sug_row.get("content_kind"):
            formula_dict.setdefault("content_kind", str(sug_row["content_kind"]))
        if sug_row.get("offer_id") is not None:
            formula_dict.setdefault("offer_id", int(sug_row["offer_id"]))

    eff_content_kind = str(formula_dict.get("content_kind") or "promo").strip().lower()
    if eff_content_kind not in ("growth", "promo"):
        eff_content_kind = "promo"

    formula_name = str(formula_dict.get("formula") or (formula if isinstance(formula, str) else ""))
    channel_worlds = (
        channel_papercraft_worlds(paths.db_file, eff_ws_id)
        if use_library
        else []
    )
    papercraft_limits = bool(channel_worlds)

    parsed_req_entries: list[dict[str, Any]] = []
    if use_library and isinstance(formula_dict.get("required_shots"), list):
        seen_req_ids: set[int] = set()
        for entry in formula_dict["required_shots"]:
            if not isinstance(entry, dict):
                continue
            raw_sid = entry.get("shot_id")
            if isinstance(raw_sid, bool) or raw_sid is None:
                continue
            try:
                sid_int = int(raw_sid)
            except (TypeError, ValueError):
                continue
            if sid_int <= 0 or sid_int in seen_req_ids:
                continue
            seen_req_ids.add(sid_int)
            try:
                b_idx_int = int(entry.get("beat_index", 0))
            except (TypeError, ValueError):
                b_idx_int = 0
            parsed_req_entries.append(
                {
                    "shot_id": sid_int,
                    "beat_index": b_idx_int,
                    "role": str(entry.get("role") or "closeup"),
                    "note": str(entry.get("note") or "")[:160],
                }
            )

    shots = [
        with_parsed_lists(row)
        for row in load_source_shots(
            paths,
            source_footage_id,
            preferred_shot_ids=[int(i) for i in formula_dict.get("recommended_shot_ids") or [] if str(i).isdigit()],
            collection=is_collection_formula(formula_name),
            workspace_id=eff_ws_id if workspace_id is not None or suggestion_id is not None else None,
            required_shot_ids=[int(e["shot_id"]) for e in parsed_req_entries],
            papercraft_worlds=channel_worlds,
        )
    ]
    shot_map: dict[int, dict[str, Any]] = {int(shot["id"]): shot for shot in shots}
    active_required_shots: list[dict[str, Any]] = []
    for entry in parsed_req_entries:
        rsid = int(entry["shot_id"])
        if rsid not in shot_map:
            logger.warning(
                "Required shot #%d for suggestion #%s is no longer in shot_map; dropping requirement",
                rsid,
                suggestion_id,
            )
            continue
        active_required_shots.append(entry)
    required_ids: list[int] = [int(e["shot_id"]) for e in active_required_shots]
    required_id_set: set[int] = set(required_ids)
    only_asset_shots = bool(shots) and all(
        shot.get("asset_id") and not shot.get("footage_id") for shot in shots
    )
    ws_meta_row = query_one(
        paths.db_file,
        "SELECT content_policy FROM workspaces WHERE id = ?",
        (eff_ws_id,),
    )
    ws_policy = str((ws_meta_row or {}).get("content_policy") or "strict_footage")
    raw_formula_beats = formula_dict.get("beats")
    needs_generated_beats = isinstance(raw_formula_beats, list) and any(
        isinstance(b, dict)
        and (str(b.get("visual_source") or "footage") != "footage" or b.get("shot_id") is None)
        for b in raw_formula_beats
    )
    has_structured_beats = needs_generated_beats and ws_policy in ("hybrid_remix", "full_ai")

    product_map = {p["id"]: p for p in list_products(paths.db_file, include_hidden=True)}
    formula_product_id: int | None = None
    if eff_content_kind == "promo":
        raw_fpid = formula_dict.get("product_id")
        if raw_fpid is not None and str(raw_fpid).isdigit() and int(raw_fpid) > 0:
            formula_product_id = int(raw_fpid)
        elif formula_dict.get("offer_id") is not None and str(formula_dict["offer_id"]).isdigit():
            linked_offer = get_offer(paths.db_file, int(formula_dict["offer_id"]))
            if linked_offer is not None:
                formula_product_id = int(linked_offer["product_id"])

    if eff_content_kind == "growth":
        linked_products = []
    else:
        referenced_product_ids = {pid for shot in shots for pid in shot["product_ids"]}
        if formula_product_id is not None and formula_product_id in product_map:
            referenced_product_ids.add(formula_product_id)
        linked_products = [product_map[pid] for pid in sorted(referenced_product_ids) if pid in product_map]

    # Existing shot sets enforce Jaccard <= 0.70 deduplication
    existing_sets, existing_formulas = existing_plan_index(
        paths.db_file, set(shot_map), exclude_video_id=replace_video_id
    )
    if replace_video_id is not None:
        anc_sets, anc_formulas = superseded_chain_index(paths.db_file, replace_video_id)
        existing_sets.extend(anc_sets)
        existing_formulas.update(anc_formulas)
    prior_shot_sets = [sorted(s) for s in existing_sets[-_PROMPT_PRIOR_SETS_LIMIT:]]

    channel = channel_label(paths.db_file, eff_ws_id)
    planner_channel = channel_brief(paths.db_file, eff_ws_id)
    feedback_hint = recent_feedback_hint(paths.db_file, eff_ws_id)
    clean_fix_hint = fix_hint.strip() if fix_hint and fix_hint.strip() else None

    trend_analysis = (
        formula_dict.get("trend_analysis")
        if isinstance(formula_dict.get("trend_analysis"), dict) and formula_dict.get("trend_analysis")
        else None
    )
    ref_cut_pace: float | None = None
    if trend_analysis and trend_analysis.get("cut_pace_s") is not None:
        try:
            ref_cut_pace = float(trend_analysis["cut_pace_s"])
        except (TypeError, ValueError):
            ref_cut_pace = None

    wps = WORDS_PER_SECOND.get(voice_lang, WORDS_PER_SECOND["vi"])
    word_budget = max(1, round(target_duration_s * wps))
    suggested_lines = suggested_line_count(
        target_duration_s=target_duration_s,
        cut_pace_s=ref_cut_pace,
        word_budget=word_budget,
        voice_lang=voice_lang,
        required_count=len(required_ids),
    )
    logger.info(
        "Planning scripts for %s (target=%.1fs, cut_pace=%s, word_budget=%d, suggested_lines=%d, voice_lang=%s)",
        source_footage_id or f"ws#{eff_ws_id}",
        target_duration_s,
        ref_cut_pace,
        word_budget,
        suggested_lines,
        voice_lang,
    )

    writer = writer_provider or get_provider(paths, "writer")
    script_prompt = build_script_prompt(
        shot_descriptions=_unique_shot_descriptions(shots),
        products=linked_products,
        count=max(1, count),
        voice_lang=voice_lang,
        caption_lang=caption_lang,
        target_duration_s=target_duration_s,
        word_budget=word_budget,
        suggested_lines=suggested_lines,
        formula=formula_dict or formula,
        preset_body=preset_body,
        fix_hint=clean_fix_hint,
        feedback_hint=feedback_hint,
        channel=planner_channel,
        content_kind=eff_content_kind,
    )
    script_batch = writer.generate_json(script_prompt, ScriptBatch)

    created_video_ids: list[int] = []
    batch_shot_sets: list[list[int]] = []
    jaccard_rejected = 0
    rule_rejected = 0
    last_rule_error = ""
    max_words = round(word_budget * 1.15, 6)
    max_line_words = max_words_per_line(voice_lang)
    for draft in script_batch.scripts:
        if len(created_video_ids) >= count:
            break
        hook_options = [h.strip() for h in draft.hook_options]
        chosen_hook = int(draft.chosen_hook)
        lines = [ln.strip() for ln in draft.lines]
        lines[0] = hook_options[chosen_hook]
        if not lines[0]:
            logger.warning("Skipping script '%s': empty hook line", draft.title)
            continue
        total_words = sum(len(ln.split()) for ln in lines)
        if total_words > max_words:
            logger.warning(
                "Skipping script '%s': %d words exceeds budget %d (max %.1f)",
                draft.title,
                total_words,
                word_budget,
                word_budget * 1.15,
            )
            continue

        before_split = len(lines)
        lines = split_long_lines(lines, max_line_words)
        if len(lines) != before_split:
            logger.info(
                "Split long script lines for '%s': %d -> %d lines (max_words=%d)",
                draft.title,
                before_split,
                len(lines),
                max_line_words,
            )

        normalized_draft = draft.model_copy(
            update={"hook_options": hook_options, "chosen_hook": chosen_hook, "lines": lines}
        )
        mapping_prompt = build_shot_mapping_prompt(
            script=normalized_draft,
            shots=shots,
            products=linked_products,
            caption_lang=caption_lang,
            target_duration_s=target_duration_s,
            channel=planner_channel,
            content_kind=eff_content_kind,
            voice_lang=voice_lang,
            used_shot_sets=[*prior_shot_sets, *batch_shot_sets],
            required_shots=active_required_shots or None,
            papercraft_limits=papercraft_limits,
        )
        mapping = writer.generate_json(mapping_prompt, ShotMapping)
        if len(mapping.shots) != len(lines):
            logger.warning(
                "Skipping script '%s': shot count %d != line count %d",
                draft.title,
                len(mapping.shots),
                len(lines),
            )
            continue

        problems = plan_shot_rule_problems(
            [int(m.shot_id) for m in mapping.shots],
            shot_map,
            required_shot_ids=required_ids,
            papercraft_limits=papercraft_limits,
        )
        if problems:
            logger.info(
                "Retrying step-2 shot mapping for '%s' after rule problems: %s",
                draft.title,
                "; ".join(problems),
            )
            retry_prompt = (
                mapping_prompt
                + f"\n\nLẦN TRƯỚC SAI: {'; '.join(problems)}. "
                "Hãy trả lại đầy đủ `shots` và `captions`, sửa đúng các lỗi trên."
            )
            mapping = writer.generate_json(retry_prompt, ShotMapping)
            if len(mapping.shots) != len(lines):
                logger.warning(
                    "Skipping script '%s': retry shot count %d != line count %d",
                    draft.title,
                    len(mapping.shots),
                    len(lines),
                )
                continue

        raw_plan = VideoPlanItem(
            formula=draft.formula,
            title=draft.title,
            shots=[
                PlannedShot(
                    shot_id=mapped.shot_id,
                    start_s=mapped.start_s,
                    duration_s=mapped.duration_s,
                    text=lines[idx],
                )
                for idx, mapped in enumerate(mapping.shots)
            ],
            captions=mapping.captions,
        )
        try:
            normalized = validate_and_normalize_plan(
                raw_plan,
                shot_map=shot_map,
                product_map=product_map,
                voice_lang=voice_lang,
                caption_lang=caption_lang,
                target_duration_s=target_duration_s,
                allow_broll_hook=only_asset_shots or has_structured_beats,
                allow_unlimited_broll=only_asset_shots or has_structured_beats,
                reference_cut_pace_s=ref_cut_pace,
                required_shot_ids=required_id_set or None,
                papercraft_limits=papercraft_limits,
            )
        except ValueError as val_err:
            final_d4_problems = plan_shot_rule_problems(
                [int(m.shot_id) for m in mapping.shots],
                shot_map,
                required_shot_ids=required_ids,
                papercraft_limits=papercraft_limits,
            )
            if final_d4_problems:
                rule_rejected += 1
                last_rule_error = "; ".join(final_d4_problems)
            logger.warning("Skipping invalid plan candidate: %s", val_err)
            continue

        candidate_set = {int(s["shot_id"]) for s in normalized["shots"]}
        skip_jaccard_for_tiny_ai_lib = only_asset_shots and len(shots) < 3 and suggestion_id is not None
        if not skip_jaccard_for_tiny_ai_lib and any(
            jaccard_similarity(candidate_set, prev) > 0.70 for prev in existing_sets
        ):
            logger.info(
                "Skipping duplicate plan candidate (Jaccard > 0.70) for source=%s",
                source_footage_id or "library",
            )
            jaccard_rejected += 1
            continue

        if normalized["formula"].lower() in existing_formulas:
            normalized["formula"] = f"{normalized['formula']}-{len(existing_formulas) + 1}"

        if eff_content_kind == "promo" and formula_product_id is not None and formula_product_id in product_map:
            normalized["product_ids"] = sorted({*normalized["product_ids"], formula_product_id})
        elif eff_content_kind == "growth":
            normalized["product_ids"] = []

        unverified = check_plan_facts(
            paths,
            normalized,
            linked_products,
            checker_provider=checker_provider,
            channel=channel,
            content_kind=eff_content_kind,
        )
        normalized["unverified_claims"] = unverified
        normalized["footage_id"] = source_footage_id
        normalized["source"] = "library" if use_library else "footage"
        if trend_analysis:
            normalized["trend_analysis"] = trend_analysis
        normalized["hook_options"] = hook_options
        normalized["chosen_hook"] = chosen_hook

        with get_conn(paths.db_file) as conn:
            video_id = save_plan(
                conn,
                normalized,
                replace_video_id=replace_video_id,
                suggestion_id=suggestion_id,
                auto_render=auto_render,
                workspace_id=eff_ws_id,
            )
            created_video_ids.append(video_id)
            batch_shot_sets.append(sorted(candidate_set))
            existing_sets.append(candidate_set)
            existing_formulas.add(normalized["formula"].lower())
            record_audit(
                conn,
                actor="worker",
                action="video.planned",
                object_type="video",
                object_id=video_id,
                detail=f"footage_id={source_footage_id}, formula={normalized['formula']}, unverified={len(unverified)}",
            )

        if auto_render:
            enqueue_job(paths.db_file, "render", ref_id=video_id, workspace_id=eff_ws_id, lane="compute")

    if not created_video_ids:
        if len(shots) < 6 and existing_sets:
            raise ValueError(
                f"Kho shot có ít hơn 6 shot ({len(shots)} shots) nên không thể tạo thêm kịch bản mới không trùng lặp (BR-DIV-03)."
            )
        if jaccard_rejected > 0:
            raise ValueError(
                "Các kịch bản hợp lệ đều trùng hơn 70% shot với video đã có (FR-PLN-03); "
                "kho cảnh của kênh còn ít. Hãy thêm cảnh/footage hoặc từ chối video cũ không dùng rồi thử lại."
            )
        if rule_rejected > 0:
            raise ValueError(
                "AI dựng kịch bản không dùng đúng các cảnh đã tạo riêng cho ý tưởng này "
                f"({last_rule_error}). Hãy bấm dựng lại."
            )
        raise ValueError("Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI.")

    return created_video_ids
