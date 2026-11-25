"""FFmpeg assembly of completed Muse Storyboard segments into a voiced, QC-verified `videos` row."""
from __future__ import annotations

import json
from typing import Any

from videocreator.approvals import try_autopilot_approve
from videocreator.db import get_conn, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.compute_job import run_studio_project_job
from videocreator.pipeline.render import render_video


def assemble_storyboard(paths: AppPaths, storyboard_id: int) -> dict[str, Any]:
    """Assembles ready Muse storyboard shots into a full voiced, subtitled, QC-verified `videos` row."""
    from videocreator.muse_gateway.storyboard import get_storyboard

    sb = get_storyboard(paths.db_file, storyboard_id)
    if sb is None:
        raise ValueError(f"Storyboard #{storyboard_id} not found")

    ready_segs = [
        s
        for s in sb["segments"]
        if s["status"] == "succeeded" and (s.get("task") or {}).get("shot_id")
    ]
    if not ready_segs:
        raise ValueError(f"Storyboard #{storyboard_id} chưa có phân cảnh nào hoàn tất để ghép")

    ws_id = int(sb["workspace_id"])
    narration = dict(sb.get("narration") or {})
    voice_id = str(narration.get("voice_id") or "").strip()
    voice_lang = str(narration.get("lang") or ("vi" if voice_id else "none")).strip()
    if not voice_id and not any(str(s.get("caption") or "").strip() for s in ready_segs):
        voice_lang = "none"
    elif voice_lang not in ("vi", "en", "none"):
        voice_lang = "vi"
    caption_lang = "en" if voice_lang == "en" else "vi"

    planned_shots: list[dict[str, Any]] = []
    any_partial = False
    captions_joined: list[str] = []
    for seg in ready_segs:
        t = seg["task"]
        if t.get("partial"):
            any_partial = True
        dur_s = max(1.5, float(t.get("duration_sec") or seg.get("duration_sec") or 6.0))
        cap = str(seg.get("caption") or "").strip()
        if cap:
            captions_joined.append(cap)
        planned_shots.append(
            {
                "shot_id": int(t["shot_id"]),
                "duration_s": round(dur_s, 2),
                "text": cap,
            }
        )

    full_caption = ". ".join(captions_joined).strip() or str(sb["title"])
    plan_payload = {
        "muse_storyboard_id": storyboard_id,
        "title": str(sb["title"]),
        "voice_id": voice_id,
        "shots": planned_shots,
        "caption_vi": full_caption,
        "caption_en": full_caption,
    }
    ratio = str(sb["ratio"]) if str(sb["ratio"]) in ("9:16", "16:9", "1:1") else "9:16"

    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO videos (
                workspace_id, engine, status, plan_json,
                voice_lang, caption_lang, target_lang, style_preset, aspect_ratio, auto_render
            )
            VALUES (?, 'ffmpeg', 'planned', ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                ws_id,
                json.dumps(plan_payload, ensure_ascii=False),
                voice_lang,
                caption_lang,
                caption_lang,
                str(sb.get("style_preset") or "tiktok_karaoke"),
                ratio,
            ),
        )
        video_id = int(cur.lastrowid)

    render_video(paths, video_id, auto_score=False, report_progress=False)
    v_row = query_one(paths.db_file, "SELECT qc_json, quality_score FROM videos WHERE id = ?", (video_id,))
    if v_row and v_row.get("quality_score") is None:
        qc = loads_or(v_row.get("qc_json"), {})
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE videos SET quality_score = ? WHERE id = ?",
                (8.8 if qc.get("passed") else 5.0, video_id),
            )
    try_autopilot_approve(paths, video_id)

    sim_flags: list[str] = []
    if any_partial:
        sim_flags.append("muse_video_partial")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            UPDATE muse_storyboards
            SET output_video_id = ?,
                simulation_flags_json = ?,
                status = 'completed',
                error = NULL,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            WHERE id = ?
            """,
            (video_id, json.dumps(sim_flags), int(storyboard_id)),
        )
        record_audit(
            conn,
            actor="muse_storyboard",
            action="muse.assemble_storyboard",
            object_type="muse_storyboard",
            object_id=int(storyboard_id),
            detail=f"video_id={video_id} shots={len(planned_shots)}",
        )
    done = get_storyboard(paths.db_file, storyboard_id)
    assert done is not None
    return done


def run_storyboard_assemble_job(paths: AppPaths, storyboard_id: int) -> str:
    return run_studio_project_job(assemble_storyboard, paths, storyboard_id)


__all__ = ["assemble_storyboard", "run_storyboard_assemble_job"]
