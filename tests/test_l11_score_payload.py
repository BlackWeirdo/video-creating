"""Real FFmpeg + SQLite tests for L11: fitting reference storyboard into the scoring image budget and vision CLI-first route default (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from videocreator.app import create_app
from videocreator.config_ai import AIRoutesConfig
from videocreator.db import get_conn, query_one
from videocreator.paths import find_ffmpeg_binary
from videocreator.pipeline.ffmpeg import run_subprocess_hidden
from videocreator.pipeline.quality_frames import (
    SCORE_IMAGE_BUDGET_BYTES,
    STORYBOARD_MAX_SIDES,
    extract_score_frames,
    fit_storyboard,
    frame_times,
)
from videocreator.pipeline.quality_score import score_studio_video
from videocreator.pipeline.thumbs import extract_thumbnail

pytestmark = pytest.mark.local


def _probe_image_dims(img_path: Path) -> tuple[int, int]:
    ffprobe_bin = find_ffmpeg_binary("ffprobe")
    proc = run_subprocess_hidden(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(img_path),
        ],
        timeout=15.0,
    )
    assert proc.returncode == 0, f"ffprobe failed on {img_path}: {proc.stderr}"
    streams = json.loads(proc.stdout)["streams"]
    return int(streams[0]["width"]), int(streams[0]["height"])


def _run_raw_ffmpeg(args: list[str]) -> None:
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    proc = run_subprocess_hidden(
        [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", *args],
        timeout=60.0,
    )
    assert proc.returncode == 0, f"ffmpeg failed: {proc.stderr}"


def _make_noisy_storyboard_jpg(dest: Path) -> Path:
    """Builds a real 1200x2576 noisy JPEG >= 600 KB via FFmpeg `testsrc2` + `noise`."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run_raw_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=1200x2576:r=1:d=1",
            "-vf",
            "noise=alls=95:allf=t+u",
            "-frames:v",
            "1",
            "-q:v",
            "1",
            "-update",
            "1",
            str(dest),
        ]
    )
    assert dest.is_file()
    assert dest.stat().st_size >= 600 * 1024, (
        f"Expected noisy storyboard >= 600 KB, got {dest.stat().st_size} bytes"
    )
    return dest


def _make_real_frame_jpg(dest: Path, *, width: int = 540, height: int = 768, noise_amp: int = 15, q: int = 8) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["-f", "lavfi", "-i", f"testsrc2=s={width}x{height}:r=1:d=1"]
    if noise_amp > 0:
        cmd.extend(["-vf", f"noise=alls={noise_amp}:allf=t+u"])
    cmd.extend(["-frames:v", "1", "-q:v", str(q), "-update", "1", str(dest)])
    _run_raw_ffmpeg(cmd)
    return dest


def _make_vertical_mp4(dest: Path, *, noisy: bool, duration_s: float = 12.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    crf = "10" if noisy else "26"
    cmd = ["-f", "lavfi", "-i", f"testsrc2=s=768x1366:r=15:d={duration_s}"]
    if noisy:
        cmd.extend(["-vf", "noise=alls=100:allf=t+u"])
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            "-crf",
            crf,
            str(dest),
        ]
    )
    _run_raw_ffmpeg(cmd)
    return dest


def _trend_score_answer() -> dict[str, Any]:
    def crit(score: int, evidence: str) -> dict[str, Any]:
        return {"evidence": evidence, "score": score}

    return {
        "can_judge": True,
        "cannot_judge_reason": "",
        "hook": crit(8, "0.3s-2.3s mở đầu rõ nét"),
        "product_clarity": crit(9, "4.5s chi tiết rõ"),
        "text_safe_zone": crit(8, "chữ gọn trong vùng an toàn"),
        "pacing_sync": crit(8, "nhịp cắt khớp lời"),
        "trend_alignment": crit(9, "bám nhịp mẫu xu hướng"),
        "notes": "Video bám tốt cấu trúc mẫu xu hướng.",
    }


class _RecordedVision:
    """In-process vision provider recording `prompt` and thumbnail sizes/dimensions before `work_dir` cleanup."""

    name = "claude_cli"
    route_kind = "subscription"

    def __init__(self, answers: list[dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.calls: list[dict[str, Any]] = []

    def describe_video(self, video: Path, prompt: str, schema: Any, *, thumbnails: list[Path] | None = None) -> Any:
        thumb_paths = [Path(t) for t in (thumbnails or [])]
        assert all(p.is_file() for p in thumb_paths)
        thumb_meta = [
            {
                "path": p,
                "name": p.name,
                "bytes": p.stat().st_size,
                "dims": _probe_image_dims(p),
            }
            for p in thumb_paths
        ]
        self.calls.append(
            {
                "video": Path(video),
                "prompt": prompt,
                "thumbs": thumb_meta,
                "total_bytes": sum(m["bytes"] for m in thumb_meta),
            }
        )
        return schema.model_validate(self.answers.pop(0))


def _seed_trend_linked_video(paths: Any, mp4_source: Path, storyboard_source: Path, *, tag: str) -> tuple[int, dict[str, Any]]:
    plan = {
        "title": f"Video kiểm L11 {tag}",
        "formula": "hook-first",
        "shots": [
            {"shot_id": 1, "start_s": 0.0, "duration_s": 2.0, "text": "Mở đầu"},
            {"shot_id": 2, "start_s": 2.0, "duration_s": 2.0, "text": "Nhịp 2"},
            {"shot_id": 3, "start_s": 4.0, "duration_s": 2.0, "text": "Nhịp 3"},
            {"shot_id": 4, "start_s": 6.0, "duration_s": 2.0, "text": "Nhịp 4"},
            {"shot_id": 5, "start_s": 8.0, "duration_s": 2.0, "text": "Nhịp 5"},
            {"shot_id": 6, "start_s": 10.0, "duration_s": 2.0, "text": "Kết bài"},
        ],
    }
    analysis = {
        "hook": "Mở đầu cận cảnh trong 2 giây đầu",
        "cut_pace_s": 2.0,
        "hook_layout": "big_center_title",
        "audio_mode": "voiceover",
        "energy_level": "medium",
    }
    with get_conn(paths.db_file) as conn:
        t_id = int(
            conn.execute(
                """
                INSERT INTO trend_items (
                    workspace_id, source, external_id, url, author,
                    caption, published_at, score, analysis_json, analysis_status
                )
                VALUES (1, 'tiktok', ?, 'https://example.com/t', 'author_l11', 'Mẫu xu hướng L11', '2026-12-09T00:00:00Z', 90.0, ?, 'done')
                """,
                (f"ext_l11_{tag}", json.dumps(analysis, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        sug_id = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind)
                VALUES (1, ?, 'Ý tưởng bám xu hướng L11', '{"formula":"hook-first"}', 'accepted', 'promo')
                """,
                (t_id,),
            ).lastrowid
            or 0
        )
        rel_out = f"output/video_l11_{tag}.mp4"
        dest_mp4 = paths.media_dir / rel_out
        dest_mp4.parent.mkdir(parents=True, exist_ok=True)
        dest_mp4.write_bytes(mp4_source.read_bytes())

        vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, suggestion_id, status, output_path, plan_json, captions_json)
                VALUES (1, ?, 'pending_approval', ?, ?, '{}')
                """,
                (sug_id, rel_out, json.dumps(plan, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    rea_sb = paths.media_dir / "reference" / f"rea_{t_id}" / "storyboard.jpg"
    rea_sb.parent.mkdir(parents=True, exist_ok=True)
    rea_sb.write_bytes(storyboard_source.read_bytes())
    return vid, plan


def test_fit_storyboard_selects_1024_then_768_then_none_and_handles_corrupt_file(
    tmp_path: Path,
) -> None:
    assert SCORE_IMAGE_BUDGET_BYTES == 600 * 1024
    assert STORYBOARD_MAX_SIDES == (1024, 768)

    sb = _make_noisy_storyboard_jpg(tmp_path / "storyboard_orig.jpg")

    measure_dir = tmp_path / "measure"
    m1024 = extract_thumbnail(sb, 0.0, measure_dir / "s1024.jpg", max_side=1024)
    m768 = extract_thumbnail(sb, 0.0, measure_dir / "s768.jpg", max_side=768)
    s1024 = m1024.stat().st_size
    s768 = m768.stat().st_size
    assert 0 < s768 < s1024 < SCORE_IMAGE_BUDGET_BYTES
    gap = s1024 - s768

    # Build a real small FFmpeg JPEG frame guaranteed smaller than (s1024 - s768)
    unit_frame = _make_real_frame_jpg(
        tmp_path / "unit_frame.jpg", width=320, height=480, noise_amp=0, q=14
    )
    unit_bytes = unit_frame.stat().st_size
    assert 0 < unit_bytes < gap, (
        f"Expected unit frame ({unit_bytes}B) < s1024 - s768 ({gap}B)"
    )

    def _frames_with_count(n: int) -> list[tuple[float, Path]]:
        return [(round(0.3 + i * 0.5, 2), unit_frame) for i in range(n)]

    # (a) frames + s1024 <= budget -> returns 1024 variant with max(w, h) <= 1024
    count_for_1024 = (SCORE_IMAGE_BUDGET_BYTES - s1024) // unit_bytes
    frames_1024 = _frames_with_count(count_for_1024)
    assert sum(p.stat().st_size for _, p in frames_1024) + s1024 <= SCORE_IMAGE_BUDGET_BYTES
    fitted_1024 = fit_storyboard(sb, frames_1024, tmp_path / "work_1024")
    assert fitted_1024 is not None
    assert fitted_1024.name == "storyboard_1024.jpg"
    assert max(_probe_image_dims(fitted_1024)) <= 1024

    # (b) frames + s1024 > budget, but frames + s768 <= budget -> returns 768 variant
    count_for_768 = count_for_1024 + 1
    frames_768 = _frames_with_count(count_for_768)
    total_768_frames = sum(p.stat().st_size for _, p in frames_768)
    assert total_768_frames + s1024 > SCORE_IMAGE_BUDGET_BYTES
    assert total_768_frames + s768 <= SCORE_IMAGE_BUDGET_BYTES
    fitted_768 = fit_storyboard(sb, frames_768, tmp_path / "work_768")
    assert fitted_768 is not None
    assert fitted_768.name == "storyboard_768.jpg"
    assert max(_probe_image_dims(fitted_768)) <= 768

    # (c) frames + s768 > budget -> returns None
    count_over = ((SCORE_IMAGE_BUDGET_BYTES - s768) // unit_bytes) + 1
    frames_over = _frames_with_count(count_over)
    assert sum(p.stat().st_size for _, p in frames_over) + s768 > SCORE_IMAGE_BUDGET_BYTES
    assert fit_storyboard(sb, frames_over, tmp_path / "work_over") is None

    # (d) corrupt storyboard (not an image) -> returns None without raising
    corrupt_sb = tmp_path / "corrupt_storyboard.jpg"
    corrupt_sb.write_bytes(b"not a valid jpeg image payload")
    assert fit_storyboard(corrupt_sb, frames_1024[:3], tmp_path / "work_corrupt") is None


def test_score_studio_video_fits_large_storyboard_within_budget_and_saves_score(
    tmp_path: Path,
) -> None:
    paths = create_app(data_dir=tmp_path / "app_fit", start_worker=False).state.paths
    sb = _make_noisy_storyboard_jpg(tmp_path / "sb_fit.jpg")
    clean_mp4 = _make_vertical_mp4(tmp_path / "clean.mp4", noisy=False, duration_s=12.0)

    vid, _plan = _seed_trend_linked_video(paths, clean_mp4, sb, tag="fit")
    vision = _RecordedVision([_trend_score_answer()])

    score, notes, _hint = score_studio_video(paths, vid, provider=vision)  # type: ignore[arg-type]
    assert score == 8.4
    assert "Video bám tốt cấu trúc mẫu xu hướng." in notes
    assert len(vision.calls) == 1

    call = vision.calls[0]
    assert call["total_bytes"] <= SCORE_IMAGE_BUDGET_BYTES
    last_thumb = call["thumbs"][-1]
    assert last_thumb["name"].startswith("storyboard_")
    assert max(last_thumb["dims"]) <= 1024
    assert "Storyboard tham khảo" in call["prompt"]

    saved = query_one(
        paths.db_file,
        "SELECT status, quality_score, quality_notes FROM videos WHERE id = ?",
        (vid,),
    )
    assert saved is not None
    assert saved["status"] == "pending_approval"
    assert saved["quality_score"] == 8.4


def test_score_studio_video_omits_storyboard_when_frames_leave_no_budget(
    tmp_path: Path,
) -> None:
    paths = create_app(data_dir=tmp_path / "app_heavy", start_worker=False).state.paths
    sb = _make_noisy_storyboard_jpg(tmp_path / "sb_heavy.jpg")
    heavy_mp4 = _make_vertical_mp4(tmp_path / "heavy.mp4", noisy=True, duration_s=12.0)

    vid, plan = _seed_trend_linked_video(paths, heavy_mp4, sb, tag="heavy")
    expected_frames = extract_score_frames(
        heavy_mp4, frame_times(plan, 12.0), tmp_path / "probe_heavy_frames"
    )
    s768 = extract_thumbnail(sb, 0.0, tmp_path / "probe_s768.jpg", max_side=768).stat().st_size
    assert (
        sum(p.stat().st_size for _, p in expected_frames) + s768 > SCORE_IMAGE_BUDGET_BYTES
    )

    vision = _RecordedVision([_trend_score_answer()])
    score, _notes, _hint = score_studio_video(paths, vid, provider=vision)  # type: ignore[arg-type]
    assert score == 8.4
    assert len(vision.calls) == 1

    call = vision.calls[0]
    assert len(call["thumbs"]) == len(expected_frames)
    assert all(not t["name"].startswith("storyboard_") for t in call["thumbs"])
    assert "Storyboard tham khảo" not in call["prompt"]

    saved = query_one(
        paths.db_file, "SELECT quality_score FROM videos WHERE id = ?", (vid,)
    )
    assert saved is not None
    assert saved["quality_score"] == 8.4


def test_default_vision_route_starts_with_claude_cli_then_claude_api() -> None:
    assert AIRoutesConfig().vision == ["claude_cli", "claude_api"]
