"""Real FFmpeg + SQLite + TestClient + internal TTS tests for L13: re-voicing a rendered video from cache (no mocks)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.job_handlers import register_job_handlers
from videocreator.jobs import (
    COMPUTE_JOB_KINDS,
    USER_FACING_KINDS,
    JobRegistry,
    JobWorker,
    get_job,
)
from videocreator.paths import AppPaths, find_ffmpeg_binary, get_paths
from videocreator.pipeline.render import render_video, resolve_export_look
from videocreator.pipeline.revoice import (
    LEGACY_MPT_SILENT_NOTE,
    REVOICE_JOB_KIND,
    revoice_reason,
    revoice_video,
)

pytestmark = pytest.mark.local

SAMPLE_CLIP_1 = Path(__file__).parent / "samples" / "clip1_6s.mp4"


def _mean_volume_db(media: Path) -> float:
    proc = subprocess.run(
        [
            find_ffmpeg_binary("ffmpeg"),
            "-hide_banner",
            "-i",
            str(media),
            "-af",
            "volumedetect",
            "-vn",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    match = re.search(r"mean_volume:\s*(-?[\d.]+)\s*dB", proc.stderr)
    assert match is not None, f"volumedetect missing mean_volume for {media}: {proc.stderr}"
    return float(match.group(1))


def _seed_clip_footage_and_shots(paths: AppPaths, *, workspace_id: int = 1) -> tuple[int, list[int]]:
    rel_ftg = f"footage/ws{workspace_id}_clip1_l13.mp4"
    abs_ftg = paths.media_dir / rel_ftg
    abs_ftg.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP_1, abs_ftg)

    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, ?, ?, 6.0, 1080, 1920, 'portrait', '[]', 'analysed')
                """,
                (workspace_id, rel_ftg, f"sha_l13_{workspace_id}"),
            ).lastrowid
            or 0
        )
        s1 = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json, quality)
                VALUES (?, 0, 0.0, 3.0, 'Cận cảnh nhẫn bạc S925', 0, '[]', 5)
                """,
                (ftg_id,),
            ).lastrowid
            or 0
        )
        s2 = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json, quality)
                VALUES (?, 1, 2.5, 5.5, 'Lau sáng nhẫn bạc bằng khăn mềm', 0, '[]', 5)
                """,
                (ftg_id,),
            ).lastrowid
            or 0
        )
    return ftg_id, [s1, s2]


def _render_silent_cached_video(
    paths: AppPaths,
    *,
    ftg_id: int,
    shot_ids: list[int],
    title: str = "Video câm có cache để lồng tiếng lại",
) -> int:
    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "khong_ton_tai"
    save_settings(paths.config_file, cfg)

    plan_payload: dict[str, Any] = {
        "formula": "hook-first",
        "title": title,
        "voice_lang": "vi",
        "caption_lang": "vi",
        "shots": [
            {
                "shot_id": shot_ids[0],
                "start_s": 0.0,
                "duration_s": 2.5,
                "text": "Nhẫn bạc S925 giữ độ sáng tự nhiên.",
            },
            {
                "shot_id": shot_ids[1],
                "start_s": 2.5,
                "duration_s": 2.5,
                "text": "Lau nhẹ bằng khăn mềm sau mỗi lần đeo.",
            },
        ],
    }
    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json)
                VALUES (?, 'ffmpeg', 'vi', 'planned', ?, '{}')
                """,
                (ftg_id, json.dumps(plan_payload, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    render_video(paths, vid)
    row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert row is not None
    out_mp4 = paths.media_dir / str(row["output_path"])
    assert out_mp4.is_file()
    assert _mean_volume_db(out_mp4) < -80.0
    cache = json.loads(str(row["render_cache_json"] or "{}"))
    assert cache.get("voice_wav") == ""
    assert (paths.media_dir / str(cache["cut_mp4"])).is_file()
    assert (paths.media_dir / str(cache["sub_events_file"])).is_file()
    return vid


def test_revoice_approved_silent_video_keeps_approval_and_score_and_cleans_notes(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "approved_l13")
    migrate(paths.db_file)
    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    vid = _render_silent_cached_video(paths, ftg_id=ftg_id, shot_ids=shot_ids)

    with get_conn(paths.db_file) as conn:
        cur = conn.execute("SELECT quality_notes FROM videos WHERE id = ?", (vid,)).fetchone()
        existing = str(cur["quality_notes"] or "").strip() if cur else ""
        mixed_notes = " | ".join(
            p
            for p in [
                LEGACY_MPT_SILENT_NOTE,
                existing,
                "Điểm mạnh: cảnh mở đầu rõ sản phẩm bạc S925",
            ]
            if p
        )
        conn.execute(
            """
            UPDATE videos
            SET status = 'approved',
                quality_score = 8.6,
                quality_notes = ?
            WHERE id = ?
            """,
            (mixed_notes, vid),
        )

    before_count_row = query_one(paths.db_file, "SELECT COUNT(*) AS c FROM videos")
    assert before_count_row is not None
    before_video_count = int(before_count_row["c"])

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    summary = revoice_video(paths, vid)
    assert f"#{vid}" in summary

    after_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert after_row is not None
    assert after_row["status"] == "approved"
    assert float(after_row["quality_score"]) == pytest.approx(8.6)

    after_count_row = query_one(paths.db_file, "SELECT COUNT(*) AS c FROM videos")
    assert after_count_row is not None
    assert int(after_count_row["c"]) == before_video_count

    replan_jobs = query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'replan'")
    assert replan_jobs == []

    out_mp4 = paths.media_dir / str(after_row["output_path"])
    assert out_mp4.is_file()
    assert _mean_volume_db(out_mp4) > -60.0

    cache = json.loads(str(after_row["render_cache_json"] or "{}"))
    voice_rel = str(cache.get("voice_wav") or "")
    assert voice_rel != ""
    assert (paths.media_dir / voice_rel).is_file()

    subs_file = paths.media_dir / str(cache["sub_events_file"])
    subs_items = json.loads(subs_file.read_text(encoding="utf-8"))
    assert len(subs_items) == 2
    for item in subs_items:
        assert isinstance(item.get("words"), list) and len(item["words"]) > 0

    cleaned_notes = str(after_row["quality_notes"] or "")
    assert LEGACY_MPT_SILENT_NOTE not in cleaned_notes
    assert "Không lồng tiếng được (" not in cleaned_notes
    assert "Điểm mạnh: cảnh mở đầu rõ sản phẩm bạc S925" in cleaned_notes

    audits = query_all(
        paths.db_file,
        "SELECT * FROM audit_log WHERE action = 'video.revoiced' AND object_id = ?",
        (vid,),
    )
    assert len(audits) == 1
    assert "provider=local" in str(audits[0]["detail"])


def test_revoice_pending_approval_silent_video_keeps_pending_approval_and_adds_voice(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "pending_l13")
    migrate(paths.db_file)
    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    vid = _render_silent_cached_video(paths, ftg_id=ftg_id, shot_ids=shot_ids)

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    revoice_video(paths, vid)
    after_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert after_row is not None
    assert after_row["status"] == "pending_approval"
    out_mp4 = paths.media_dir / str(after_row["output_path"])
    assert _mean_volume_db(out_mp4) > -60.0


def test_revoice_reason_and_revoice_video_reject_disallowed_states(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "reject_l13")
    migrate(paths.db_file)
    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    vid_cached = _render_silent_cached_video(paths, ftg_id=ftg_id, shot_ids=shot_ids)

    with get_conn(paths.db_file) as conn:
        vid_planned = int(
            conn.execute(
                "INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json) VALUES (?, 'ffmpeg', 'vi', 'planned', '{}', '{}')",
                (ftg_id,),
            ).lastrowid
            or 0
        )
        vid_studio = int(
            conn.execute(
                "INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json) VALUES (?, 'studio', 'vi', 'pending_approval', '{}', '{}')",
                (ftg_id,),
            ).lastrowid
            or 0
        )
        vid_silent_setting = int(
            conn.execute(
                "INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json) VALUES (?, 'ffmpeg', 'none', 'approved', '{}', '{}')",
                (ftg_id,),
            ).lastrowid
            or 0
        )

    row_planned = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_planned,))
    assert row_planned is not None
    exp_planned = "Chỉ lồng tiếng lại được video đang chờ duyệt hoặc đã duyệt (hiện: planned)."
    assert revoice_reason(paths, row_planned) == exp_planned
    with pytest.raises(ValueError) as exc_planned:
        revoice_video(paths, vid_planned)
    assert str(exc_planned.value) == exp_planned

    row_studio = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_studio,))
    assert row_studio is not None
    exp_studio = "Video Studio chưa lồng tiếng lại được ở đây; hãy sửa bằng prompt ở trang Studio."
    assert revoice_reason(paths, row_studio) == exp_studio
    with pytest.raises(ValueError) as exc_studio:
        revoice_video(paths, vid_studio)
    assert str(exc_studio.value) == exp_studio

    row_none = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_silent_setting,))
    assert row_none is not None
    exp_none = "Video này đặt không lồng tiếng (voice_lang = none)."
    assert revoice_reason(paths, row_none) == exp_none
    with pytest.raises(ValueError) as exc_none:
        revoice_video(paths, vid_silent_setting)
    assert str(exc_none.value) == exp_none

    row_cached = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_cached,))
    assert row_cached is not None
    cache = json.loads(str(row_cached["render_cache_json"]))
    (paths.media_dir / str(cache["cut_mp4"])).unlink()

    exp_no_cache = f"Không còn bản cắt tạm của video #{vid_cached} để lồng tiếng lại; hãy bấm Làm lại."
    assert revoice_reason(paths, row_cached) == exp_no_cache
    with pytest.raises(ValueError) as exc_no_cache:
        revoice_video(paths, vid_cached)
    assert str(exc_no_cache.value) == exp_no_cache


def test_revoice_tts_failure_raises_runtime_error_without_touching_mp4_or_db(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "tts_fail_l13")
    migrate(paths.db_file)
    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    vid = _render_silent_cached_video(paths, ftg_id=ftg_id, shot_ids=shot_ids)

    before_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert before_row is not None
    out_mp4 = paths.media_dir / str(before_row["output_path"])
    before_mtime_ns = out_mp4.stat().st_mtime_ns
    before_notes = before_row["quality_notes"]
    before_output_path = before_row["output_path"]

    # Keep vi_provider = "khong_ton_tai" so TTS fails during revoice
    with pytest.raises(RuntimeError, match="Không lồng tiếng được:"):
        revoice_video(paths, vid)

    after_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert after_row is not None
    assert after_row["output_path"] == before_output_path
    assert after_row["quality_notes"] == before_notes
    assert out_mp4.stat().st_mtime_ns == before_mtime_ns


def test_revoice_api_route_and_registered_compute_job_handler(
    tmp_path: Path,
) -> None:
    assert REVOICE_JOB_KIND in COMPUTE_JOB_KINDS
    assert REVOICE_JOB_KIND in USER_FACING_KINDS

    app = create_app(data_dir=tmp_path / "api_l13", start_worker=False)
    paths: AppPaths = app.state.paths
    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    vid_ok = _render_silent_cached_video(paths, ftg_id=ftg_id, shot_ids=shot_ids)

    with get_conn(paths.db_file) as conn:
        vid_planned = int(
            conn.execute(
                "INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json) VALUES (?, 'ffmpeg', 'vi', 'planned', '{}', '{}')",
                (ftg_id,),
            ).lastrowid
            or 0
        )

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    with TestClient(app) as client:
        r_404 = client.post("/api/v1/videos/999999/revoice")
        assert r_404.status_code == 404

        r_400 = client.post(f"/api/v1/videos/{vid_planned}/revoice")
        assert r_400.status_code == 400
        assert (
            r_400.json()["detail"]
            == "Chỉ lồng tiếng lại được video đang chờ duyệt hoặc đã duyệt (hiện: planned)."
        )

        r_200 = client.post(f"/api/v1/videos/{vid_ok}/revoice")
        assert r_200.status_code == 200
        payload = r_200.json()
        assert payload["mode"] == "queued"
        assert payload["video_id"] == vid_ok
        job_id = int(payload["job_id"])
        assert job_id > 0

    queued_job = get_job(paths.db_file, job_id)
    assert queued_job is not None
    assert queued_job["kind"] == REVOICE_JOB_KIND
    assert queued_job["lane"] == "compute"
    assert queued_job["status"] == "queued"

    reg = JobRegistry()
    register_job_handlers(reg, paths)
    worker = JobWorker(paths.db_file, registry=reg)
    assert worker.run_next_once(lane="compute") is True

    done_job = get_job(paths.db_file, job_id)
    assert done_job is not None
    assert done_job["status"] == "done"

    fresh_video = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_ok,))
    assert fresh_video is not None
    out_mp4 = paths.media_dir / str(fresh_video["output_path"])
    assert _mean_volume_db(out_mp4) > -60.0


def test_resolve_export_look_respects_hook_layout_and_default_style(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "look_l13")
    migrate(paths.db_file)

    video_no_style = {"id": 1, "workspace_id": 1, "style_preset": ""}
    style_title, layout_title = resolve_export_look(
        paths, video_no_style, {"hook_layout": "big_center_title"}
    )
    assert style_title is None
    assert layout_title == "big_center_title"

    style_default, layout_default = resolve_export_look(paths, video_no_style, {})
    assert style_default is not None
    assert style_default["id"] == "tiktok_karaoke"
    assert layout_default == "clean_bottom"
