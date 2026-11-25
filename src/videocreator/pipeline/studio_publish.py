"""Shared video finalization and failure-state helpers for Studio renderers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.db import get_conn
from videocreator.paths import AppPaths
from videocreator.pipeline.assembly import save_render_cache
from videocreator.pipeline.render import finalize_master_export
from videocreator.pipeline.subtitles import SubtitleEvent
from videocreator.state import transition


def finalize_and_record_studio_video(
    paths: AppPaths,
    *,
    video_id: int,
    cut_mp4: Path,
    work_dir: Path,
    sub_events: list[SubtitleEvent],
    style_row: dict[str, Any],
    aspect_ratio: str,
    voice_path: Path | None = None,
    music_path: Path | None = None,
    cut_times_s: list[float] | None = None,
    mix_source_audio: bool = False,
    passed_score: float = 8.7,
    failed_score: float = 5.0,
    move_to_pending_approval: bool = True,
) -> tuple[str, str, float, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Exports master MP4, persists render cache, transitions status, and updates the `videos` row."""
    cuts = list(cut_times_s or [])
    rel_out, rel_cover, actual_dur, preflight_map, qc_report = finalize_master_export(
        paths,
        video_id=video_id,
        cut_mp4=cut_mp4,
        work_dir=work_dir,
        sub_events=sub_events,
        style_row=style_row,
        aspect_ratio=aspect_ratio,
        music_path=music_path,
        voice_path=voice_path,
        cut_times_s=cuts,
        mix_source_audio=mix_source_audio,
    )
    render_cache = save_render_cache(
        paths,
        video_id=video_id,
        cut_mp4=cut_mp4,
        voice_path=voice_path,
        sub_events=sub_events,
        cut_times_s=cuts,
        music_asset_id=None,
        aspect_ratio=aspect_ratio,
        mix_source_audio=mix_source_audio,
    )
    transition(paths.db_file, video_id, "rendered", expected_from="rendering")
    if move_to_pending_approval:
        transition(paths.db_file, video_id, "pending_approval", expected_from="rendered")

    q_score = passed_score if qc_report.get("passed") else failed_score
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            UPDATE videos
            SET output_path = ?,
                cover_path = ?,
                duration_s = ?,
                preflight_json = ?,
                qc_json = ?,
                render_cache_json = ?,
                quality_score = ?,
                error = NULL
            WHERE id = ?
            """,
            (
                rel_out,
                rel_cover,
                round(actual_dur, 3),
                json.dumps(preflight_map, ensure_ascii=False),
                json.dumps(qc_report, ensure_ascii=False),
                json.dumps(render_cache, ensure_ascii=False),
                q_score,
                video_id,
            ),
        )
    return rel_out, rel_cover, actual_dur, preflight_map, qc_report, render_cache


def mark_studio_video_failed(db_file: Path, video_id: int | None, exc: BaseException) -> None:
    """Transitions an orphaned studio `videos` row to `failed` without masking the original error."""
    if video_id is None:
        return
    try:
        transition(db_file, video_id, "failed", error=str(exc)[:400])
    except Exception:
        pass
