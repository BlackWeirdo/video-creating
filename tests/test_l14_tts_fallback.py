"""Real Edge-TTS/VieNeu fallback logging + quality-notes cleanup tests for L14 (no mocks)."""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

import pytest

from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.render import render_video
from videocreator.pipeline.revoice import (
    LEGACY_MPT_SILENT_NOTE,
    clean_revoice_quality_notes,
    revoice_video,
)
from videocreator.tts import (
    TTS_FALLBACK_NOTE_PREFIX,
    TTS_NOTE_PREFIXES,
    synthesize_speech_segments,
)

pytestmark = pytest.mark.local

SAMPLE_CLIP_1 = Path(__file__).parent / "samples" / "clip1_6s.mp4"


def _seed_installed_vieneu_in_temp_db(target_paths: AppPaths) -> None:
    """Points `local_models` in `target_paths.db_file` (temp DB) at the pre-installed VieNeu ONNX directory on disk without touching the real DB."""
    vieneu_dir = get_paths().models_dir / "vieneu_tts_vi"
    assert vieneu_dir.is_dir(), f"Expected installed VieNeu model directory at {vieneu_dir}"
    migrate(target_paths.db_file)
    with get_conn(target_paths.db_file) as conn:
        conn.execute(
            """
            UPDATE local_models
            SET status = 'ready',
                smoke_tested = 1,
                progress = 1.0,
                local_path = ?
            WHERE model_id = 'vieneu_tts_vi'
            """,
            (str(vieneu_dir),),
        )


@pytest.mark.live
def test_edge_invalid_voice_falls_back_to_vieneu_with_note(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    paths = get_paths(tmp_path / "live_l14")
    _seed_installed_vieneu_in_temp_db(paths)

    with caplog.at_level(logging.WARNING):
        track, warnings = synthesize_speech_segments(
            [("Trang sức bạc sáng bóng.", 3.0)],
            lang="vi",
            voice="vi-VN-KhongTonTaiNeural",
            provider_name="edge",
            work_dir=tmp_path / "work_edge_fb",
            paths=paths,
        )

    assert track.provider == "vieneu"
    assert track.audio_path.is_file()
    assert track.duration_s > 0.3

    fb_warnings = [w for w in warnings if w.startswith("Giọng dự phòng: edge lỗi (")]
    assert len(fb_warnings) == 1
    assert "vieneu" in fb_warnings[0]

    edge_warns = [
        r
        for r in caplog.records
        if r.levelno == logging.WARNING and r.name == "videocreator.tts.edge_engine"
    ]
    synth_warns = [
        r
        for r in caplog.records
        if r.levelno == logging.WARNING and r.name == "videocreator.tts.synthesizer"
    ]
    assert len(edge_warns) >= 1
    assert "edge_tts Python API failed" in edge_warns[0].getMessage()
    assert len(synth_warns) >= 1
    assert "falling back to vieneu" in synth_warns[0].getMessage()


def test_clean_revoice_quality_notes_strips_all_stale_tts_prefixes_and_keeps_score_notes() -> None:
    assert TTS_FALLBACK_NOTE_PREFIX == "Giọng dự phòng:"
    assert TTS_NOTE_PREFIXES == (
        "Giọng dự phòng:",
        "Đang dùng âm hiệu nhịp kiểm thử",
        "Tự động tăng nhịp giọng",
        "Lời đọc dài",
    )

    score_note = "Mở đầu 8/10: cận cảnh nhẫn bạc S925 rõ nét ngay khung hình đầu"
    old_notes = " | ".join(
        [
            LEGACY_MPT_SILENT_NOTE,
            "Giọng dự phòng: edge lỗi (NoAudioReceived: No audio was received), đã dùng vieneu 'Trúc Ly'",
            "Tự động tăng nhịp giọng x1.17 để khớp tổng thời lượng hình 6.0s",
            "Lời đọc dài 12.0s vượt hình 6.0s: phần cuối có thể bị cắt, nên rút gọn chữ (vi)",
            score_note,
        ]
    )
    new_atempo_note = "Tự động tăng nhịp giọng x1.05 để khớp tổng thời lượng hình 6.0s"

    cleaned = clean_revoice_quality_notes(old_notes, [new_atempo_note])
    assert cleaned == f"{score_note} | {new_atempo_note}"


def test_revoice_video_replaces_stale_fallback_note_with_fresh_voice_notes(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "revoice_l14")
    migrate(paths.db_file)

    rel_ftg = "footage/clip1_l14.mp4"
    abs_ftg = paths.media_dir / rel_ftg
    abs_ftg.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP_1, abs_ftg)

    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (1, ?, 'sha_l14_clip1', 6.0, 1080, 1920, 'portrait', '[]', 'analysed')
                """,
                (rel_ftg,),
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

    cfg = load_settings(paths.config_file)
    cfg.voice.vi_provider = "khong_ton_tai"
    save_settings(paths.config_file, cfg)

    plan_payload = {
        "formula": "hook-first",
        "title": "Video có ghi chú giọng dự phòng cũ",
        "voice_lang": "vi",
        "caption_lang": "vi",
        "shots": [
            {"shot_id": s1, "start_s": 0.0, "duration_s": 2.5, "text": "Nhẫn bạc S925 sáng tự nhiên."},
            {"shot_id": s2, "start_s": 2.5, "duration_s": 2.5, "text": "Giữ độ bóng đẹp bền lâu."},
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

    stale_fb_note = (
        "Giọng dự phòng: edge lỗi (Edge TTS không kết nối được máy chủ hoặc chưa cài đặt), "
        "đã dùng vieneu 'Trúc Ly'"
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET quality_notes = ? WHERE id = ?",
            (f"{stale_fb_note} | Điểm mạnh: bố cục rõ ràng", vid),
        )

    cfg.voice.vi_provider = "local"
    save_settings(paths.config_file, cfg)

    revoice_video(paths, vid)

    after_row = query_one(paths.db_file, "SELECT quality_notes, status FROM videos WHERE id = ?", (vid,))
    assert after_row is not None
    assert after_row["status"] == "pending_approval"
    notes = str(after_row["quality_notes"] or "")
    assert "Giọng dự phòng:" not in notes
    assert "Đang dùng âm hiệu nhịp kiểm thử" in notes
    assert "Điểm mạnh: bố cục rõ ràng" in notes
