"""Asset request orchestration and `resolve_assets` worker job execution."""
from __future__ import annotations

import logging
from typing import Any

from videocreator.ai import AIProvider
from videocreator.channels import get_channel_profile
from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.muse_gateway.client import MuseGatewayClient
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.muse_gateway.errors import MuseGatewayError
from videocreator.muse_gateway.refs import validate_muse_refs_policy
from videocreator.muse_gateway.store import create_muse_task
from videocreator.papercraft.planning import (
    find_or_queue_papercraft_clip,
    papercraft_beat_label,
)
from videocreator.paths import AppPaths
from videocreator.pipeline.assembly import render_text_card_shot
from videocreator.pipeline.assets import ASSET_RESOLVER_PURPOSE
from videocreator.pipeline.assets.beats import (
    build_beat_prompts,
    plan_missing_beats,
    select_workspace_product,
)
from videocreator.pipeline.assets.planning import (
    enqueue_plan_for_suggestion,
    finalize_suggestion_assets_into_plan,
    load_pending_plan_options,
    save_pending_plan_options,
)
from videocreator.products import get_product
from videocreator.secrets_store import SecretsStore
from videocreator.trends.suggestion_formula import load_suggestion_formula
from videocreator.workspaces import require_workspace

logger = logging.getLogger("videocreator.pipeline.asset_resolver")

_NON_PRODUCT_ROLES: frozenset[str] = frozenset({"broll", "ambient", "environment", "lifestyle_bg"})


def is_muse_gateway_online(paths: AppPaths) -> bool:
    """Returns True when Muse Gateway is enabled in settings and passes health/safety probe."""
    cfg = load_settings(paths.config_file).muse_gateway
    if not cfg.enabled:
        return False
    client = MuseGatewayClient(cfg, SecretsStore(paths.secrets_file))
    try:
        client.verify_ready_and_safe()
        return True
    except MuseGatewayError:
        return False


def request_assets(
    paths: AppPaths,
    suggestion_id: int,
    *,
    count: int = 1,
    auto_render: bool = False,
    voice_lang: str = "none",
    caption_lang: str = "vi",
    target_duration_s: float = 15.0,
    writer_provider: AIProvider | None = None,
    actor: str = "api",
) -> int:
    """Creates `asset_requests` + `muse_tasks` (`purpose='asset_resolver'`) for missing beats."""
    sug = query_one(paths.db_file, "SELECT * FROM suggestions WHERE id = ?", (int(suggestion_id),))
    if sug is None:
        raise LookupError(f"Suggestion #{suggestion_id} not found")

    ws_id = int(sug.get("workspace_id") or 1)
    ws = require_workspace(paths.db_file, ws_id)
    policy = str(ws.get("content_policy") or "strict_footage")
    if policy == "strict_footage":
        # Enforce BR-PRD-01 via validate_muse_refs_policy and block all AI scene generation in strict_footage
        validate_muse_refs_policy(
            paths,
            workspace_id=ws_id,
            refs=[{"type": "product", "id": 0}],
            actor=actor,
        )
        raise PermissionError("Workspace 'strict_footage' cấm tự sinh cảnh AI.")

    existing = query_all(
        paths.db_file,
        "SELECT id FROM asset_requests WHERE suggestion_id = ? ORDER BY beat_idx ASC",
        (int(suggestion_id),),
    )
    if existing:
        return len(existing)

    missing = plan_missing_beats(paths, int(suggestion_id))
    if not missing:
        return 0

    formula_obj = load_suggestion_formula(paths.db_file, int(suggestion_id)) or {}
    trend_analysis = (
        formula_obj.get("trend_analysis")
        if isinstance(formula_obj.get("trend_analysis"), dict)
        else {}
    )
    content_kind = str(
        sug.get("content_kind") or formula_obj.get("content_kind") or "promo"
    ).strip().lower()

    paper_resolutions: dict[int, tuple[int | None, int, str]] = {}
    for beat in missing:
        if beat.get("visual_source") != "papercraft":
            continue
        b_idx = int(beat["beat_idx"])
        p_world = str(beat.get("papercraft_world") or "").strip()
        p_preset = str(beat.get("papercraft_preset") or "").strip()
        p_mood = str(beat.get("papercraft_mood") or "").strip()
        p_shot_id, p_render_id = find_or_queue_papercraft_clip(
            paths,
            ws_id,
            world=p_world,
            preset=p_preset,
            mood=p_mood,
        )
        if p_render_id is None:
            beat["visual_source"] = "ai_broll"
            beat.pop("papercraft_world", None)
            beat.pop("papercraft_preset", None)
            beat.pop("papercraft_mood", None)
        else:
            paper_resolutions[b_idx] = (
                p_shot_id,
                int(p_render_id),
                papercraft_beat_label(p_world, p_preset, p_mood),
            )

    muse_beats = [
        b for b in missing if b.get("visual_source") not in ("text_card", "papercraft")
    ]
    prof = get_channel_profile(paths.db_file, ws_id)
    persona_voice = str((prof.get("persona") or {}).get("voice") or "").strip()
    raw_pres_id = prof.get("presenter_character_id")
    presenter_char: dict[str, Any] | None = None
    if raw_pres_id is not None:
        presenter_char = query_one(
            paths.db_file,
            "SELECT id, workspace_id, name, appearance_prompt FROM characters WHERE id = ? AND workspace_id = ?",
            (int(raw_pres_id), ws_id),
        )

    product: dict[str, Any] | None = None
    prod_refs: list[dict[str, Any]] = []
    prompt_map: dict[int, str] = {}

    if muse_beats:
        if content_kind != "growth":
            raw_fpid = formula_obj.get("product_id")
            if raw_fpid is not None and str(raw_fpid).isdigit() and int(raw_fpid) > 0:
                cand_prod = get_product(paths.db_file, int(raw_fpid))
                if (
                    cand_prod is not None
                    and int(cand_prod.get("workspace_id") or 0) == ws_id
                    and cand_prod.get("images")
                    and isinstance(cand_prod["images"], list)
                    and str(cand_prod["images"][0] or "").strip()
                ):
                    product = cand_prod
            else:
                product = select_workspace_product(
                    paths.db_file,
                    ws_id,
                    str(sug.get("text") or ""),
                    str(trend_analysis.get("hook") or ""),
                )
        if product is not None:
            first_img = str(product["images"][0]).strip()
            prod_refs = [{"type": "product", "id": int(product["id"]), "path": first_img}]
        validate_muse_refs_policy(paths, workspace_id=ws_id, refs=prod_refs, actor=actor)

        prompt_map = build_beat_prompts(
            paths,
            ws=ws,
            suggestion_row=sug,
            formula_obj=formula_obj,
            missing_beats=muse_beats,
            product=product,
            presenter=presenter_char,
            persona_voice=persona_voice,
            writer_provider=writer_provider,
        )

    save_pending_plan_options(
        paths,
        int(suggestion_id),
        workspace_id=ws_id,
        count=count,
        auto_render=auto_render,
        voice_lang=voice_lang,
        caption_lang=caption_lang,
        target_duration_s=target_duration_s,
    )

    cfg = load_settings(paths.config_file).muse_gateway
    chosen_model = (cfg.default_video_model or "muse-video").strip()
    ws_ratio = str(ws.get("default_aspect_ratio") or "9:16").strip()
    if ws_ratio not in ("9:16", "16:9", "1:1", "4:3", "3:4"):
        ws_ratio = "9:16"

    created = 0
    had_failed = False
    for beat in missing:
        b_idx = int(beat["beat_idx"])
        role = str(beat["role"])
        if beat.get("visual_source") == "text_card":
            tc_shot_id = render_text_card_shot(
                paths,
                ws_id,
                ws_ratio,
                seed=int(suggestion_id) * 31 + b_idx,
            )
            tc_desc = str(beat.get("what") or "Thẻ chữ chuyển tiếp")[:500]
            with get_conn(paths.db_file) as conn:
                cur = conn.execute(
                    """
                    INSERT INTO asset_requests (
                        workspace_id, suggestion_id, beat_idx, role, prompt,
                        product_id, muse_task_id, shot_id, status, attempts
                    )
                    VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, 'ready', 0)
                    """,
                    (ws_id, int(suggestion_id), b_idx, role, tc_desc, tc_shot_id),
                )
                req_id = int(cur.lastrowid or 0)
                record_audit(
                    conn,
                    actor=actor,
                    action="asset_resolver.text_card_ready",
                    object_type="asset_request",
                    object_id=req_id,
                    detail=f"suggestion={suggestion_id} beat={b_idx} shot={tc_shot_id}",
                )
            continue

        if beat.get("visual_source") == "papercraft":
            p_shot_id, p_render_id, p_label = paper_resolutions[b_idx]
            if p_shot_id is not None:
                with get_conn(paths.db_file) as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO asset_requests (
                            workspace_id, suggestion_id, beat_idx, role, prompt,
                            product_id, muse_task_id, papercraft_render_id, shot_id, status, attempts
                        )
                        VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?, 'ready', 0)
                        """,
                        (
                            ws_id,
                            int(suggestion_id),
                            b_idx,
                            role,
                            p_label[:500],
                            p_render_id,
                            int(p_shot_id),
                        ),
                    )
                    req_id = int(cur.lastrowid or 0)
                    record_audit(
                        conn,
                        actor=actor,
                        action="asset_resolver.papercraft_reused",
                        object_type="asset_request",
                        object_id=req_id,
                        detail=f"suggestion={suggestion_id} beat={b_idx} render={p_render_id} shot={p_shot_id}",
                    )
            else:
                with get_conn(paths.db_file) as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO asset_requests (
                            workspace_id, suggestion_id, beat_idx, role, prompt,
                            product_id, muse_task_id, papercraft_render_id, shot_id, status, attempts
                        )
                        VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, NULL, 'generating', 1)
                        """,
                        (
                            ws_id,
                            int(suggestion_id),
                            b_idx,
                            role,
                            p_label[:500],
                            p_render_id,
                        ),
                    )
                    req_id = int(cur.lastrowid or 0)
                    record_audit(
                        conn,
                        actor=actor,
                        action="asset_resolver.papercraft_queued",
                        object_type="asset_request",
                        object_id=req_id,
                        detail=f"suggestion={suggestion_id} beat={b_idx} render={p_render_id}",
                    )
                created += 1
            continue

        prompt = prompt_map[b_idx]
        if "product_visible" in beat:
            use_prod = bool(prod_refs) and bool(beat["product_visible"])
        else:
            use_prod = bool(prod_refs) and (b_idx == 0 or role.lower() not in _NON_PRODUCT_ROLES)
        beat_refs: list[dict[str, Any]] = []
        if beat.get("visual_source") == "presenter" and presenter_char is not None:
            beat_refs.append({"type": "character", "id": int(presenter_char["id"])})
        if use_prod:
            beat_refs.extend(prod_refs)
        if beat_refs:
            validate_muse_refs_policy(paths, workspace_id=ws_id, refs=beat_refs, actor=actor)
        beat_pid = int(product["id"]) if (use_prod and product is not None) else None

        with get_conn(paths.db_file) as conn:
            cur = conn.execute(
                """
                INSERT INTO asset_requests (
                    workspace_id, suggestion_id, beat_idx, role, prompt,
                    product_id, status, attempts
                )
                VALUES (?, ?, ?, ?, ?, ?, 'generating', 1)
                """,
                (ws_id, int(suggestion_id), b_idx, role, prompt, beat_pid),
            )
            req_id = int(cur.lastrowid or 0)

        try:
            task = create_muse_task(
                paths.db_file,
                workspace_id=ws_id,
                kind="video",
                model=chosen_model,
                purpose=ASSET_RESOLVER_PURPOSE,
                ref_type="suggestion",
                ref_id=int(suggestion_id),
                prompt=prompt,
                params={
                    "duration": int(beat["duration_s"]),
                    "ratio": ws_ratio,
                    "new_chat": True,
                    "beat_idx": b_idx,
                    "asset_request_id": req_id,
                },
                refs=beat_refs,
            )
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE asset_requests SET muse_task_id = ? WHERE id = ?",
                    (int(task["id"]), req_id),
                )
                record_audit(
                    conn,
                    actor=actor,
                    action="asset_resolver.requested",
                    object_type="asset_request",
                    object_id=req_id,
                    detail=f"suggestion={suggestion_id} beat={b_idx} muse_task={task['id']}",
                )
            created += 1
        except Exception as exc:
            had_failed = True
            logger.error(
                "Failed to queue Muse task for suggestion #%s beat #%d (request #%d): %s",
                suggestion_id,
                b_idx,
                req_id,
                exc,
            )
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE asset_requests SET status = 'failed', error = ? WHERE id = ?",
                    (str(exc)[:500], req_id),
                )

    if created == 0 or had_failed:
        finalize_suggestion_assets_into_plan(paths, int(suggestion_id))

    return created


def run_resolve_assets_job(
    paths: AppPaths,
    suggestion_id: int,
    *,
    writer_provider: AIProvider | None = None,
) -> str:
    """Worker handler for `resolve_assets`: creates requests, kicks Muse dispatcher, and finalizes terminal requests into `plan`."""
    sid = abs(int(suggestion_id))
    opts = load_pending_plan_options(paths, sid)
    cnt = request_assets(
        paths,
        sid,
        count=int(opts.get("count") or 1),
        auto_render=bool(opts.get("auto_render", False)),
        voice_lang=str(opts.get("voice_lang") or "none"),
        caption_lang=str(opts.get("caption_lang") or "vi"),
        target_duration_s=float(opts.get("target_duration_s") or 15.0),
        writer_provider=writer_provider,
        actor="worker",
    )
    if cnt == 0:
        has_any = query_one(
            paths.db_file,
            "SELECT 1 AS c FROM asset_requests WHERE suggestion_id = ? LIMIT 1",
            (sid,),
        )
        if has_any is None:
            plan_jid = enqueue_plan_for_suggestion(paths, sid, [])
            return f"Kho shot đã đủ; đã xếp tác vụ lập kịch bản #{plan_jid}"
    tick = run_muse_dispatcher_tick(paths)
    plan_jid = finalize_suggestion_assets_into_plan(paths, sid)
    if plan_jid is not None:
        return f"Các cảnh đã xong; đã xếp tác vụ lập kịch bản #{plan_jid}"
    return f"Đã xếp {cnt} cảnh Muse (gửi ngay: {tick.get('submitted_now', 0)})"


__all__ = [
    "is_muse_gateway_online",
    "request_assets",
    "run_resolve_assets_job",
]
