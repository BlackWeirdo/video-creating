"""Re-voices an already rendered video from its render cache without altering its script, score, or approval status."""
from __future__ import annotations

import json
import shutil
from typing import Any

from videocreator.db import get_conn, query_one, record_audit
from videocreator.job_store import report_active_job_progress
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.assembly import save_render_cache
from videocreator.pipeline.probe import probe_duration
from videocreator.pipeline.render import finalize_master_export, resolve_export_look
from videocreator.pipeline.render_inputs import pick_music_asset_record
from videocreator.pipeline.render_steps import (
    add_internal_voice_over,
    subtitle_events_from_json,
)
from videocreator.tts import TTS_NOTE_PREFIXES

REVOICE_JOB_KIND = "revoice_video"

LEGACY_MPT_SILENT_NOTE = (
    "Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi); video chỉ có phụ đề"
)


def revoice_reason(paths: AppPaths, video_row: dict[str, Any]) -> str | None:
    """Returns a Vietnamese rejection reason if `video_row` cannot be revoiced from cache, else `None`."""
    status = str(video_row.get("status") or "").strip()
    if status not in ("pending_approval", "approved"):
        return f"Chỉ lồng tiếng lại được video đang chờ duyệt hoặc đã duyệt (hiện: {status})."

    engine = str(video_row.get("engine") or "").strip()
    if engine == "studio":
        return "Video Studio chưa lồng tiếng lại được ở đây; hãy sửa bằng prompt ở trang Studio."

    voice_lang = str(video_row.get("voice_lang") or "none").strip() or "none"
    if voice_lang not in ("vi", "en"):
        return f"Video này đặt không lồng tiếng (voice_lang = {voice_lang})."

    vid = int(video_row["id"])
    cache = loads_or(video_row.get("render_cache_json"), {})
    if not isinstance(cache, dict):
        cache = {}
    cut_rel = str(cache.get("cut_mp4") or "").strip()
    subs_rel = str(cache.get("sub_events_file") or "").strip()
    cut_mp4 = (paths.media_dir / cut_rel) if cut_rel else None
    subs_file = (paths.media_dir / subs_rel) if subs_rel else None
    if cut_mp4 is None or not cut_mp4.is_file() or subs_file is None or not subs_file.is_file():
        return f"Không còn bản cắt tạm của video #{vid} để lồng tiếng lại; hãy bấm Làm lại."

    return None


def clean_revoice_quality_notes(
    existing_notes: str | None,
    tts_notes: list[str],
) -> str | None:
    """Strips stale silent/TTS-failure and previous-voice TTS notes from `existing_notes`, then appends fresh `tts_notes`."""
    kept: list[str] = []
    for line in str(existing_notes or "").split("\n"):
        for part in line.split(" | "):
            cleaned = part.strip()
            if not cleaned:
                continue
            if cleaned == LEGACY_MPT_SILENT_NOTE:
                continue
            if cleaned.startswith("Không lồng tiếng được ("):
                continue
            if cleaned.startswith(TTS_NOTE_PREFIXES):
                continue
            kept.append(cleaned)
    for note in tts_notes:
        cleaned_note = str(note or "").strip()
        if cleaned_note:
            kept.append(cleaned_note)
    joined = " | ".join(kept)
    return joined if joined else None


def revoice_video(
    paths: AppPaths,
    video_id: int,
    *,
    preset: str = "veryfast",
) -> str:
    """Synthesizes fresh internal TTS audio + word-timed subtitles onto the cached cut of `video_id`."""
    v_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if v_row is None:
        raise LookupError(f"Video #{video_id} not found")

    reason = revoice_reason(paths, v_row)
    if reason is not None:
        raise ValueError(reason)

    cache = loads_or(v_row.get("render_cache_json"), {})
    assert isinstance(cache, dict)
    cached_cut = paths.media_dir / str(cache["cut_mp4"]).strip()
    cached_subs = paths.media_dir / str(cache["sub_events_file"]).strip()

    plan = loads_or(v_row.get("plan_json"), {})
    if not isinstance(plan, dict):
        plan = {}
    planned_shots = plan.get("shots") if isinstance(plan.get("shots"), list) else []
    voice_lang = str(v_row.get("voice_lang") or "vi").strip()
    voice_name = str(plan.get("voice_id") or "").strip() or None

    work_dir = paths.work_dir / f"revoice_{video_id}"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        report_active_job_progress(0.15, f"Đang nạp bản cắt tạm video #{video_id}...")
        work_cut = work_dir / "cut.mp4"
        shutil.copy2(cached_cut, work_cut)
        dur = probe_duration(work_cut)

        report_active_job_progress(0.35, f"Đang tổng hợp giọng đọc cho video #{video_id}...")
        track, sub_events, tts_notes = add_internal_voice_over(
            paths,
            video_id,
            planned_shots=planned_shots,
            voice_lang=voice_lang,
            work_dir=work_dir,
            video_duration_s=dur,
            voice_name=voice_name,
        )
        if track is None:
            raise RuntimeError("Không lồng tiếng được: " + "; ".join(tts_notes))

        if sub_events is None:
            sub_items = loads_or(cached_subs.read_text(encoding="utf-8"), [])
            sub_events = subtitle_events_from_json(
                sub_items if isinstance(sub_items, list) else []
            )

        use_style, hook_layout = resolve_export_look(paths, v_row, plan)
        cached_music_id = cache.get("music_asset_id")
        music_rec = (
            pick_music_asset_record(paths, music_asset_id=int(cached_music_id))
            if cached_music_id is not None
            else None
        )
        music_path = music_rec["path"] if music_rec is not None else None

        aspect_ratio = (
            str(cache.get("aspect_ratio") or v_row.get("aspect_ratio") or "9:16").strip()
            or "9:16"
        )
        cut_times_s = [float(t) for t in (cache.get("cut_times_s") or [])]
        mix_source_audio = bool(cache.get("mix_source_audio"))

        report_active_job_progress(0.75, f"Đang ghép giọng đọc & xuất master video #{video_id}...")
        rel_out, rel_cover, actual_duration_s, preflight_map, qc_report = finalize_master_export(
            paths,
            video_id=video_id,
            cut_mp4=work_cut,
            work_dir=work_dir,
            sub_events=sub_events,
            style_row=use_style,
            hook_layout=hook_layout,
            aspect_ratio=aspect_ratio,
            music_path=music_path,
            voice_path=track.audio_path,
            cut_times_s=cut_times_s,
            mix_source_audio=mix_source_audio,
            preset=preset,
        )

        updated_cache = save_render_cache(
            paths,
            video_id=video_id,
            cut_mp4=work_cut,
            voice_path=track.audio_path,
            sub_events=sub_events,
            cut_times_s=cut_times_s,
            music_asset_id=int(cached_music_id) if cached_music_id is not None else None,
            aspect_ratio=aspect_ratio,
            mix_source_audio=mix_source_audio,
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    with get_conn(paths.db_file) as conn:
        cur_row = conn.execute(
            "SELECT quality_notes FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        raw_existing_notes = (
            cur_row["quality_notes"] if cur_row is not None else v_row.get("quality_notes")
        )
        cleaned_notes = clean_revoice_quality_notes(raw_existing_notes, tts_notes)
        conn.execute(
            """
            UPDATE videos
            SET output_path = ?,
                cover_path = ?,
                duration_s = ?,
                preflight_json = ?,
                qc_json = ?,
                render_cache_json = ?,
                quality_notes = ?,
                error = NULL
            WHERE id = ?
            """,
            (
                rel_out,
                rel_cover,
                round(actual_duration_s, 3),
                json.dumps(preflight_map, ensure_ascii=False),
                json.dumps(qc_report, ensure_ascii=False),
                json.dumps(updated_cache, ensure_ascii=False),
                cleaned_notes,
                video_id,
            ),
        )
        record_audit(
            conn,
            actor="worker",
            action="video.revoiced",
            object_type="video",
            object_id=video_id,
            detail=(
                f"provider={track.provider}, voice_s={track.duration_s:.2f}s, "
                f"duration={actual_duration_s:.2f}s"
            ),
        )
    report_active_job_progress(0.95, f"Hoàn tất lồng tiếng lại video #{video_id}")
    return (
        f"Revoiced video #{video_id} with '{track.provider}' "
        f"(voice={track.duration_s:.2f}s, duration={actual_duration_s:.2f}s) -> {rel_out}"
    )


def run_revoice_job(paths: AppPaths, video_id: int) -> str:
    from videocreator.pipeline.compute_job import compute_job_scope

    with compute_job_scope():
        return revoice_video(paths, video_id)
