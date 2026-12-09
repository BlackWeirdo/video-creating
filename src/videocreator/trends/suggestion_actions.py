"""Decisions on a trend suggestion: accept (plan videos from it) or dismiss."""
from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Any, Literal

from videocreator.config import Settings, load_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.jobs import enqueue_job
from videocreator.papercraft.engine import probe_papercraft_gpu
from videocreator.paths import REPO_ROOT, AppPaths
from videocreator.pipeline.asset_resolver import (
    RESOLVE_ASSETS_JOB_KIND,
    is_muse_gateway_online,
    plan_missing_beats,
    save_pending_plan_options,
)
from videocreator.pipeline.plan_request import save_plan_request_params
from videocreator.pipeline.render_inputs import pick_music_asset_record
from videocreator.studio.api_agent import can_start_studio_editor
from videocreator.studio.session import StudioBusyError, create_studio_session, enqueue_studio_job
from videocreator.trends.suggestion_formula import load_suggestion_formula

logger = logging.getLogger("videocreator.trends.suggest")


def _tts_fallback_lang(cfg: Settings) -> Literal["none", "vi", "en"]:
    if cfg.telegram.default_voice_lang in ("vi", "en"):
        return cfg.telegram.default_voice_lang
    fallback_lang = cfg.telegram.default_caption_lang
    tts_prov = cfg.voice.en_provider if fallback_lang == "en" else cfg.voice.vi_provider
    if (tts_prov and str(tts_prov).strip().lower() not in ("", "none", "off")) or (
        REPO_ROOT / "tools" / "MoneyPrinterTurbo"
    ).exists():
        return fallback_lang
    return "none"


def _derive_voice_and_duration(
    cfg: Settings,
    trend_analysis: dict[str, Any],
    *,
    has_music: bool = True,
) -> tuple[Literal["none", "vi", "en"], float]:
    ref_dur = 0.0
    try:
        ref_dur = float(trend_analysis.get("reference_duration_s") or 0.0)
    except (TypeError, ValueError):
        ref_dur = 0.0
    target_duration_s = round(max(5.0, min(60.0, ref_dur)), 1) if ref_dur >= 4.0 else 15.0

    audio_mode = str(trend_analysis.get("audio_mode") or "").strip().lower()
    if audio_mode in ("music_only", "asmr_original"):
        voice_lang: Literal["none", "vi", "en"] = "none" if has_music else _tts_fallback_lang(cfg)
    elif audio_mode == "voiceover":
        voice_lang = _tts_fallback_lang(cfg)
    else:
        voice_lang = (
            cfg.telegram.default_voice_lang
            if (cfg.telegram.default_voice_lang in ("vi", "en") or has_music)
            else _tts_fallback_lang(cfg)
        )

    return voice_lang, target_duration_s


def _has_usable_shots(paths: AppPaths, workspace_id: int | None = None) -> bool:
    if workspace_id is not None and int(workspace_id) > 0:
        rows = query_all(
            paths.db_file,
            """
            SELECT COALESCE(f.path, a.path) AS rel_path
            FROM shots s
            LEFT JOIN footage f ON s.footage_id = f.id
            LEFT JOIN assets a ON s.asset_id = a.id
            WHERE (f.path IS NOT NULL OR a.path IS NOT NULL)
              AND COALESCE(json_extract(a.meta_json, '$.studio_backdrop'), 0) != 1
              AND COALESCE(json_extract(a.meta_json, '$.text_card'), 0) != 1
              AND COALESCE(f.workspace_id, a.workspace_id, 1) = ?
            LIMIT 20
            """,
            (int(workspace_id),),
        )
        return any((paths.media_dir / str(r["rel_path"])).exists() for r in rows if r.get("rel_path"))
    rows = query_all(
        paths.db_file,
        """
        SELECT COALESCE(f.path, a.path) AS rel_path
        FROM shots s
        LEFT JOIN footage f ON s.footage_id = f.id
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE (f.path IS NOT NULL OR a.path IS NOT NULL)
          AND COALESCE(json_extract(a.meta_json, '$.studio_backdrop'), 0) != 1
          AND COALESCE(json_extract(a.meta_json, '$.text_card'), 0) != 1
        LIMIT 20
        """,
    )
    return any((paths.media_dir / str(r["rel_path"])).exists() for r in rows if r.get("rel_path"))


def _build_studio_trend_prompt(
    row: dict[str, Any],
    formula_obj: dict[str, Any],
    trend_analysis: dict[str, Any],
    target_duration_s: float,
) -> str:
    idea = str(row.get("text") or "").strip()
    formula_name = str(formula_obj.get("formula") or "trend-studio").strip()
    hook_layout = str(trend_analysis.get("hook_layout") or "big_center_title")
    cut_pace = trend_analysis.get("cut_pace_s")
    pace_note = f", nhịp cắt khoảng {cut_pace}s/cảnh" if cut_pace else ""
    return (
        f"Dựng video bám sát xu hướng (công thức `{formula_name}`, thời lượng khoảng {target_duration_s:.0f}s"
        f"{pace_note}, bố cục chữ `{hook_layout}`): {idea}"
    )


def accept_suggestion(
    paths: AppPaths,
    suggestion_id: int,
    *,
    count: int = 1,
    auto_render: bool = False,
    actor: str = "ui",
    render_mode: str | None = None,
    workspace_id: int | None = None,
) -> int | None:
    """Atomically accepts `suggestion_id` (`new`/`sent` -> `accepted`) and queues AI production.

    When `auto_render=True` and `count == 1` under `studio_preferred` / `studio_only`, launches a
    `studio` (Remotion) AI editing session with the Trend Blueprint + beat-synced music; seamlessly
    falls back to `plan` -> `render` (FFmpeg Enhanced) when Studio is busy or unavailable.
    """
    row = query_one(
        paths.db_file,
        "SELECT * FROM suggestions WHERE id = ?",
        (suggestion_id,),
    )
    if row is None:
        raise LookupError(f"Suggestion #{suggestion_id} not found")

    eff_ws_id = int(workspace_id if workspace_id is not None and int(workspace_id) > 0 else (row.get("workspace_id") or 1))
    ws_row = query_one(
        paths.db_file,
        "SELECT content_policy, default_aspect_ratio FROM workspaces WHERE id = ?",
        (eff_ws_id,),
    )
    ws_policy = str((ws_row or {}).get("content_policy") or "strict_footage")
    ws_aspect = str((ws_row or {}).get("default_aspect_ratio") or "9:16")

    cfg = load_settings(paths.config_file)
    effective_mode = str(render_mode or cfg.trends.render_mode or "studio_preferred")
    formula_obj = load_suggestion_formula(paths.db_file, suggestion_id) or {}
    trend_analysis = (
        formula_obj.get("trend_analysis")
        if isinstance(formula_obj.get("trend_analysis"), dict)
        else {}
    )
    has_music = (
        pick_music_asset_record(
            paths,
            music_mood=str(trend_analysis.get("music_mood") or ""),
            energy_level=str(trend_analysis.get("energy_level") or ""),
        )
        is not None
    )
    voice_lang, target_duration_s = _derive_voice_and_duration(
        cfg, trend_analysis, has_music=has_music
    )

    shots_ok = _has_usable_shots(paths, eff_ws_id)
    use_asset_resolver = False
    if ws_policy in ("hybrid_remix", "full_ai"):
        missing_beats = plan_missing_beats(paths, suggestion_id)
        if missing_beats:
            has_paper = any(b.get("visual_source") == "papercraft" for b in missing_beats)
            paper_gpu_ok = (
                bool(probe_papercraft_gpu().get("available")) if has_paper else False
            )
            doable_without_muse = all(
                b.get("visual_source") == "text_card"
                or (b.get("visual_source") == "papercraft" and paper_gpu_ok)
                for b in missing_beats
            )
            if doable_without_muse or is_muse_gateway_online(paths):
                use_asset_resolver = True

    if not shots_ok and not use_asset_resolver:
        if ws_policy in ("hybrid_remix", "full_ai"):
            from videocreator.pipeline.assembly import ensure_full_ai_canvas_shot

            ensure_full_ai_canvas_shot(paths, eff_ws_id, ws_aspect)
            shots_ok = True
        else:
            raise RuntimeError(
                "Kho Footage & Shot của Workspace này đang trống (chế độ Strict Footage). "
                "Hãy tải ít nhất 1 video quay thật vào mục 'Kho Footage & Shot' trước khi nhận ý tưởng, "
                "hoặc chuyển Workspace sang chế độ Hybrid / Full AI."
            )

    want_studio = (
        not use_asset_resolver
        and auto_render
        and int(count) == 1
        and effective_mode in ("studio_preferred", "studio_only")
    )
    studio_ready = False
    if want_studio:
        ed_ok, ed_reason = can_start_studio_editor(paths, cfg)
        studio_ready = shots_ok and ed_ok
        if effective_mode == "studio_only" and not studio_ready:
            reason = ed_reason if shots_ok else "Kho shot đang trống; hãy nạp footage trước."
            raise RuntimeError(f"Chế độ Studio bắt buộc nhưng chưa sẵn sàng: {reason}")

    mode_label = (
        "asset_resolver"
        if use_asset_resolver
        else ("studio" if studio_ready else "ffmpeg_enhanced")
    )
    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            UPDATE suggestions
            SET status = 'accepted'
            WHERE id = ? AND status IN ('new', 'sent')
            """,
            (suggestion_id,),
        )
        if cur.rowcount != 1:
            return None
        record_audit(
            conn,
            actor=actor,
            action="suggestion.accepted",
            object_type="suggestion",
            object_id=suggestion_id,
            detail=f"count={count}, auto_render={auto_render}, mode={mode_label}",
        )

    if use_asset_resolver:
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE suggestions SET workspace_id = ? WHERE id = ?",
                (eff_ws_id, suggestion_id),
            )
        save_pending_plan_options(
            paths,
            suggestion_id,
            workspace_id=eff_ws_id,
            count=max(1, int(count)),
            auto_render=auto_render,
            voice_lang=voice_lang,
            caption_lang=cfg.telegram.default_caption_lang,
            target_duration_s=target_duration_s,
        )
        return enqueue_job(
            paths.db_file,
            RESOLVE_ASSETS_JOB_KIND,
            ref_id=int(suggestion_id),
            workspace_id=eff_ws_id,
            dedupe_active=True,
        )

    if want_studio and studio_ready:
        music_rec = pick_music_asset_record(
            paths,
            music_mood=str(trend_analysis.get("music_mood") or ""),
            energy_level=str(trend_analysis.get("energy_level") or ""),
        )
        sfx_row = query_one(paths.db_file, "SELECT id FROM assets WHERE kind = 'sfx' ORDER BY id ASC LIMIT 1")
        formula_name = str(formula_obj.get("formula") or "trend-studio")
        initial_plan = {
            "title": str(row.get("text") or f"Trend #{suggestion_id}")[:60],
            "formula": formula_name,
            "shots": [],
            "trend_analysis": trend_analysis,
        }
        with get_conn(paths.db_file) as conn:
            v_cur = conn.execute(
                """
                INSERT INTO videos (workspace_id, engine, status, suggestion_id, voice_lang, caption_lang, auto_render, plan_json, captions_json)
                VALUES (?, 'studio', 'planned', ?, ?, ?, 1, ?, '{}')
                """,
                (
                    eff_ws_id,
                    suggestion_id,
                    voice_lang,
                    cfg.telegram.default_caption_lang,
                    json.dumps(initial_plan, ensure_ascii=False),
                ),
            )
            video_id = int(v_cur.lastrowid or 0)
        try:
            session_id = create_studio_session(
                paths,
                prompt=_build_studio_trend_prompt(row, formula_obj, trend_analysis, target_duration_s),
                ref_item_id=int(row["trend_item_id"]) if row.get("trend_item_id") is not None else None,
                video_id=video_id,
                options={
                    "auto_run": True,
                    "suggestion_id": suggestion_id,
                    "formula": formula_name,
                    "voice_lang": voice_lang,
                    "caption_lang": cfg.telegram.default_caption_lang,
                    "music_asset_id": int(music_rec["id"]) if music_rec else None,
                    "sfx_asset_id": int(sfx_row["id"]) if sfx_row else None,
                    "trend_blueprint": trend_analysis,
                    "beat_shot_map": formula_obj.get("beat_shot_map") or [],
                },
                workspace_id=eff_ws_id,
                actor=actor,
            )
            return enqueue_studio_job(paths.db_file, session_id)
        except StudioBusyError:
            with get_conn(paths.db_file) as conn:
                conn.execute("DELETE FROM videos WHERE id = ? AND status = 'planned'", (video_id,))
            if effective_mode == "studio_only":
                raise
            logger.info("Studio became busy; falling back to FFmpeg Enhanced for suggestion #%d", suggestion_id)

    # Use negative ref_id (-suggestion_id) so each suggestion's plan request file is isolated and uses library shots
    ref_key = -int(suggestion_id)
    save_plan_request_params(
        paths,
        ref_key,
        count=max(1, int(count)),
        voice_lang=voice_lang,
        caption_lang=cfg.telegram.default_caption_lang,
        target_duration_s=target_duration_s,
        formula=formula_obj,
        suggestion_id=suggestion_id,
        auto_render=auto_render,
        workspace_id=eff_ws_id,
    )
    job_id = enqueue_job(paths.db_file, "plan", ref_id=ref_key, workspace_id=eff_ws_id)
    return job_id


def dismiss_suggestion(
    db_file: Path,
    suggestion_id: int,
    *,
    actor: str = "ui",
) -> bool:
    """Atomically transitions `suggestion_id` from `new`/`sent` to `dismissed`."""
    row = query_one(db_file, "SELECT id FROM suggestions WHERE id = ?", (suggestion_id,))
    if row is None:
        raise LookupError(f"Suggestion #{suggestion_id} not found")

    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            UPDATE suggestions
            SET status = 'dismissed'
            WHERE id = ? AND status IN ('new', 'sent')
            """,
            (suggestion_id,),
        )
        if cur.rowcount != 1:
            return False
        record_audit(
            conn,
            actor=actor,
            action="suggestion.dismissed",
            object_type="suggestion",
            object_id=suggestion_id,
        )
        return True
