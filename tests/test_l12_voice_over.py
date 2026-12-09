"""Real FFmpeg + SQLite + internal TTS tests for L12: planner engine='ffmpeg', legacy engine='mpt' voice-over, resolve_tts_voice, and Studio scene voices (no mocks)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.api.routes_assets import import_audio_asset
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.paths import find_ffmpeg_binary, get_paths
from videocreator.pipeline.channel_voices import resolve_tts_voice
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.plan_schema import FactCheckResult, ScriptBatch, ShotMapping
from videocreator.pipeline.planner import create_remix_plans
from videocreator.pipeline.probe import probe_video
from videocreator.pipeline.render import render_video
from videocreator.studio.audio import synthesize_scene_voices
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)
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


class _InProcessTwoStepWriter:
    """In-process AIProvider for testing `create_remix_plans` -> `save_plan`."""

    name = "in_process_two_step_writer"
    route_kind = "local"

    def __init__(self, shot_ids: list[int]) -> None:
        self._shot_ids = shot_ids

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        if schema is ScriptBatch:
            return schema.model_validate(
                {
                    "scripts": [
                        {
                            "formula": "hook-first",
                            "title": "Nhẫn bạc S925 chế tác thủ công",
                            "hook_options": [
                                "Nhẫn bạc S925 giữ sáng thế nào?",
                                "Một mẹo nhỏ giúp bạc luôn sáng bóng",
                                "Đừng bỏ qua bí quyết giữ bạc này",
                            ],
                            "chosen_hook": 0,
                            "lines": [
                                "Nhẫn bạc S925 giữ sáng thế nào?",
                                "Chỉ cần lau nhẹ bằng khăn mềm sau mỗi lần đeo.",
                            ],
                        }
                    ]
                }
            )
        if schema is ShotMapping:
            cap = {
                "text": "Mẹo bảo quản trang sức bạc S925",
                "hashtags": ["bac925", "trangsuc", "meohay"],
            }
            return schema.model_validate(
                {
                    "shots": [
                        {"shot_id": self._shot_ids[0], "start_s": 0.0, "duration_s": 2.5},
                        {"shot_id": self._shot_ids[1], "start_s": 2.5, "duration_s": 2.5},
                    ],
                    "captions": {
                        "facebook": cap,
                        "instagram": cap,
                        "threads": {"text": "Mẹo bảo quản bạc S925", "hashtags": ["bac925"]},
                        "tiktok": cap,
                    },
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


def _seed_clip_footage_and_shots(paths: Any, *, workspace_id: int = 1) -> tuple[int, list[int]]:
    rel_ftg = f"footage/ws{workspace_id}_clip1.mp4"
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
                (workspace_id, rel_ftg, f"sha_l12_{workspace_id}"),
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


def test_save_plan_via_create_remix_plans_always_writes_ffmpeg_engine_for_voiced_video(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "plan_engine_l12", start_worker=False)
    paths = app.state.paths
    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    ws_id = int(create_workspace(paths.db_file, name="Kênh Bạc L12", niche="Trang sức bạc"))
    _ftg_id, shot_ids = _seed_clip_footage_and_shots(paths, workspace_id=ws_id)
    writer = _InProcessTwoStepWriter(shot_ids)

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=6.0,
        formula={"content_kind": "growth"},
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    vrow = query_one(
        paths.db_file,
        "SELECT engine, voice_lang, status FROM videos WHERE id = ?",
        (vids[0],),
    )
    assert vrow is not None
    assert vrow["voice_lang"] == "vi"
    assert vrow["engine"] == "ffmpeg"
    assert vrow["status"] == "planned"


def test_render_legacy_mpt_video_uses_internal_tts_without_fallback_note_or_audit(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "render_legacy_mpt_l12")
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    plan_payload = {
        "formula": "hook-first",
        "title": "Hàng cũ engine=mpt được lồng tiếng nội bộ",
        "voice_lang": "vi",
        "caption_lang": "vi",
        "shots": [
            {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 2.5, "text": "Nhẫn bạc S925 nguyên khối."},
            {"shot_id": shot_ids[1], "start_s": 2.5, "duration_s": 2.5, "text": "Giữ độ sáng bền bỉ mỗi ngày."},
        ],
    }
    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json)
                VALUES (?, 'mpt', 'vi', 'planned', ?, '{}')
                """,
                (ftg_id, json.dumps(plan_payload, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    render_video(paths, vid)
    vrow = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert vrow is not None
    assert vrow["status"] == "pending_approval"
    assert "Không lồng tiếng được" not in str(vrow["quality_notes"] or "")

    fallback_audits = query_all(
        paths.db_file,
        "SELECT * FROM audit_log WHERE action = 'video.mpt_fallback_to_ffmpeg' AND object_id = ?",
        (vid,),
    )
    assert fallback_audits == []

    out_mp4 = paths.media_dir / str(vrow["output_path"])
    assert out_mp4.is_file()
    info = probe_video(out_mp4)
    assert (info.width, info.height) == (1080, 1920)
    assert info.has_audio
    assert _mean_volume_db(out_mp4) > -60.0


def test_render_ffmpeg_silent_video_with_voice_lang_none_keeps_silent_behavior(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "render_silent_l12")
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    # Import a pure silent background track so `voice_lang='none'` stays music-only without auto-TTS fallback
    silent_wav = tmp_path / "silent_bg.wav"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t",
            "6.0",
            str(silent_wav),
        ]
    )
    music_id = import_audio_asset(paths, silent_wav, kind="music", title="Silent Ambient")

    ftg_id, shot_ids = _seed_clip_footage_and_shots(paths)
    plan_payload = {
        "formula": "hook-first",
        "title": "Video không lồng tiếng",
        "voice_lang": "none",
        "caption_lang": "vi",
        "shots": [
            {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 2.5, "text": "Cận cảnh bạc 925"},
            {"shot_id": shot_ids[1], "start_s": 2.5, "duration_s": 2.5, "text": "Ánh bạc tự nhiên"},
        ],
    }
    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (footage_id, engine, voice_lang, status, plan_json, captions_json)
                VALUES (?, 'ffmpeg', 'none', 'planned', ?, '{}')
                """,
                (ftg_id, json.dumps(plan_payload, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    render_video(paths, vid, music_asset_id=music_id)
    vrow = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert vrow is not None
    assert vrow["status"] == "pending_approval"
    cache_obj = json.loads(str(vrow["render_cache_json"] or "{}"))
    assert cache_obj.get("voice_path") is None
    assert "test_tone" not in str(vrow["quality_notes"] or "")

    out_mp4 = paths.media_dir / str(vrow["output_path"])
    assert out_mp4.is_file()
    assert _mean_volume_db(out_mp4) < -75.0


def test_resolve_tts_voice_reads_config_by_lang_and_honors_voice_name_override(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "resolve_voice_l12")
    migrate(paths.db_file)

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    cfg.voice.vi_voice = "vi-VN-HoaiMyNeural"
    cfg.voice.en_provider = "local"
    cfg.voice.en_voice = "en-US-GuyNeural"
    save_settings(paths.config_file, cfg)

    assert resolve_tts_voice(paths, "vi") == ("local", "vi-VN-HoaiMyNeural", None)
    assert resolve_tts_voice(paths, "en") == ("local", "en-US-GuyNeural", None)
    assert resolve_tts_voice(paths, "vi", voice_name="vi-VN-NamMinhNeural") == (
        "local",
        "vi-VN-NamMinhNeural",
        None,
    )


def test_synthesize_scene_voices_generates_audio_reuses_cache_and_handles_bad_provider(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "studio_voice_l12")
    migrate(paths.db_file)

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "local"
    cfg.voice.vi_voice = "vi-VN-HoaiMyNeural"
    save_settings(paths.config_file, cfg)

    session_dir = tmp_path / "studio_session_1"
    scenes = [
        {"shot_id": 1, "start_s": 0.0, "duration_s": 3.0, "from_frame": 0, "text": "Bạc S925 sáng đẹp tự nhiên."},
        {"shot_id": 2, "start_s": 0.0, "duration_s": 2.0, "from_frame": 90, "text": ""},
        {"shot_id": 3, "start_s": 0.0, "duration_s": 3.5, "from_frame": 150, "text": "Lau nhẹ bằng khăn mềm mỗi tối."},
    ]

    clips_1 = synthesize_scene_voices(paths, session_dir, scenes, "vi")
    assert clips_1 is not None
    assert len(clips_1) == 3
    assert clips_1[0] is not None and clips_1[0].is_file() and clips_1[0].name == "voice.wav"
    assert clips_1[1] is None
    assert clips_1[2] is not None and clips_1[2].is_file() and clips_1[2].name == "voice.wav"
    assert _mean_volume_db(clips_1[0]) > -60.0
    assert _mean_volume_db(clips_1[2]) > -60.0

    mtime_0 = clips_1[0].stat().st_mtime_ns
    mtime_2 = clips_1[2].stat().st_mtime_ns

    # Second call reuses cached voice.wav files without re-synthesizing
    clips_2 = synthesize_scene_voices(paths, session_dir, scenes, "vi")
    assert clips_2 == clips_1
    assert clips_2[0].stat().st_mtime_ns == mtime_0  # type: ignore[union-attr]
    assert clips_2[2].stat().st_mtime_ns == mtime_2  # type: ignore[union-attr]

    # Non-existent provider returns None cleanly without raising
    cfg.voice.vi_provider = "khong_ton_tai"
    save_settings(paths.config_file, cfg)
    clips_bad = synthesize_scene_voices(paths, tmp_path / "studio_session_bad", scenes, "vi")
    assert clips_bad is None
