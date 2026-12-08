"""Real SQLite + FFmpeg tests for 90-second reference video head trimming and partial rea-dir cleanup (no mocks)."""
from __future__ import annotations

import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from videocreator.db import migrate
from videocreator.paths import find_ffmpeg_binary, get_paths
from videocreator.pipeline.ffmpeg import no_window_creationflags
from videocreator.pipeline.probe import probe_video
from videocreator.trends.analyse import TrendAnalysisSchema, analyse_trend_item
from videocreator.trends.base import TrendItem
from videocreator.trends.rea_reference import _read_rea_outputs
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
CLIP_SHORT_6S = SAMPLES_DIR / "clip1_6s.mp4"
REA_CLIP1_DIR = SAMPLES_DIR / "rea_clip1"
_FRAME_NAME_RE = re.compile(r"^frame_t(\d+(?:\.\d+)?)s\.jpg$")


def _make_long_video_100s(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x568:rate=30:duration=100",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=100",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-shortest",
            str(dest),
        ],
        check=True,
        creationflags=no_window_creationflags(),
    )
    return dest


def _copy_rea_clip1(out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REA_CLIP1_DIR / "VIDEO.md", out_dir / "VIDEO.md")
    shutil.copy2(REA_CLIP1_DIR / "breakdown.json", out_dir / "breakdown.json")
    shutil.copy2(REA_CLIP1_DIR / "storyboard.jpg", out_dir / "storyboard.jpg")
    (out_dir / "video").mkdir(parents=True, exist_ok=True)
    for md_file in (REA_CLIP1_DIR / "video").glob("*.md"):
        shutil.copy2(md_file, out_dir / "video" / md_file.name)
    return _read_rea_outputs(out_dir)


def _seed_trend_item(db_file: Path, *, ext_id: str) -> int:
    return upsert_trend_item(
        db_file,
        TrendItem(
            source="tiktok",
            external_id=ext_id,
            url=f"https://www.tiktok.com/@creator/video/{ext_id}",
            author="@creator",
            caption="Video hướng dẫn dài 100 giây",
            published_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            metrics={"views": 150000, "likes": 6000},
        ),
    )


class _RecordingVisionProvider:
    name = "claude_api"
    route_kind = "api"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[TrendAnalysisSchema],
        *,
        thumbnails: list[Path] | None = None,
    ) -> TrendAnalysisSchema:
        self.calls.append(
            {
                "video": video,
                "prompt": prompt,
                "thumb_names": [p.name for p in (thumbnails or [])],
            }
        )
        return schema.model_validate(
            {
                "hook": "Mở đầu rõ ràng trong 3 giây đầu",
                "hook_spoken": "Xin chào mọi người",
                "hook_onscreen_text": "MẸO NHANH",
                "structure": [
                    {
                        "t": "0-3s",
                        "duration_s": 3.0,
                        "role": "hook",
                        "what": "Giới thiệu chủ đề",
                        "visual_tags": ["closeup"],
                    },
                    {
                        "t": "3-15s",
                        "duration_s": 12.0,
                        "role": "demo",
                        "what": "Thao tác chi tiết",
                        "visual_tags": ["demo"],
                    },
                ],
                "cut_pace_s": 2.5,
                "text_style": "Chữ trắng viền đen",
                "music_mood": "Nhẹ nhàng",
                "why_it_works": "Vào thẳng trọng tâm",
                "analysis_mode": "video",
                "reference_duration_s": 90.0,
                "audio_mode": "voiceover",
                "hook_layout": "big_center_title",
                "energy_level": "moderate",
            }
        )


def test_trim_reference_head_100s_video(tmp_path: Path) -> None:
    from videocreator.trends.analyse import _trim_reference_head

    src_100s = _make_long_video_100s(tmp_path / "long_100s.mp4")
    trim_dir = tmp_path / "trim_work"
    trim_dir.mkdir(parents=True, exist_ok=True)

    trimmed = _trim_reference_head(src_100s, trim_dir)
    assert trimmed.parent == trim_dir
    assert trimmed.is_file()

    trimmed_info = probe_video(trimmed)
    assert 89.0 <= trimmed_info.duration_s <= 90.5
    assert trimmed_info.has_audio is True

    orig_info = probe_video(src_100s)
    assert orig_info.duration_s >= 99.0


def test_analyse_trend_item_trims_long_reference_to_90s_head(tmp_path: Path) -> None:
    src_100s = _make_long_video_100s(tmp_path / "source_100s.mp4")
    paths = get_paths(tmp_path / "app_data")
    migrate(paths.db_file)
    tid = _seed_trend_item(paths.db_file, ext_id="long_100")
    prov = _RecordingVisionProvider()
    seen_decompose: list[tuple[Path, float]] = []
    seen_asr_paths: list[Path] = []

    def _copy_long(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_100s, dest)
        return True

    def _record_decompose(mp4_path: Path, out_dir: Path) -> dict[str, Any]:
        seen_decompose.append((mp4_path, probe_video(mp4_path).duration_s))
        return _copy_rea_clip1(out_dir)

    def _record_asr(media_path: Path) -> list[dict[str, Any]]:
        seen_asr_paths.append(media_path)
        return [{"index": 0, "start_s": 0.0, "end_s": 2.0, "source_text": "Xin chào mọi người"}]

    analyse_trend_item(
        paths,
        tid,
        vision_provider=prov,
        downloader_fn=_copy_long,
        decompose_fn=_record_decompose,
        transcribe_fn=_record_asr,
    )

    ref_mp4 = paths.reference_dir / f"ref_{tid}.mp4"
    assert ref_mp4.is_file()
    assert probe_video(ref_mp4).duration_s >= 99.0

    assert len(seen_decompose) == 1
    decomp_path, decomp_dur = seen_decompose[0]
    assert decomp_path.resolve() != ref_mp4.resolve()
    assert decomp_dur <= 90.5
    assert not decomp_path.exists()

    assert len(seen_asr_paths) == 1
    assert seen_asr_paths[0].resolve() == decomp_path.resolve()

    assert len(prov.calls) == 1
    call = prov.calls[0]
    assert Path(call["video"]).resolve() == decomp_path.resolve()
    frame_stamps = [
        float(m.group(1))
        for name in call["thumb_names"]
        for m in [_FRAME_NAME_RE.match(name)]
        if m is not None
    ]
    assert len(frame_stamps) >= 5
    assert all(ts <= 90.0 for ts in frame_stamps)
    assert "chỉ phân tích 90 giây đầu" in call["prompt"]


def test_analyse_trend_item_short_6s_video_is_not_trimmed(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "app_data")
    migrate(paths.db_file)
    tid = _seed_trend_item(paths.db_file, ext_id="short_6")
    prov = _RecordingVisionProvider()
    seen_decompose: list[Path] = []

    def _copy_short(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_SHORT_6S, dest)
        return True

    def _record_decompose(mp4_path: Path, out_dir: Path) -> dict[str, Any]:
        seen_decompose.append(mp4_path)
        return _copy_rea_clip1(out_dir)

    analyse_trend_item(
        paths,
        tid,
        vision_provider=prov,
        downloader_fn=_copy_short,
        decompose_fn=_record_decompose,
        transcribe_fn=lambda _p: [],
    )

    ref_mp4 = paths.reference_dir / f"ref_{tid}.mp4"
    assert len(seen_decompose) == 1
    assert seen_decompose[0].resolve() == ref_mp4.resolve()
    assert len(prov.calls) == 1
    assert "chỉ phân tích 90 giây đầu" not in prov.calls[0]["prompt"]


def test_prepare_rea_dir_wipes_partial_and_preserves_full_cache(tmp_path: Path) -> None:
    from videocreator.trends.rea_reference import _prepare_rea_dir

    partial_dir = tmp_path / "rea_partial"
    (partial_dir / "shots").mkdir(parents=True, exist_ok=True)
    (partial_dir / "stems").mkdir(parents=True, exist_ok=True)
    (partial_dir / "shots" / "shot_001_strip.jpg").write_bytes(b"partial-jpg")
    (partial_dir / "stems" / "original.wav").write_bytes(b"partial-wav")

    assert _prepare_rea_dir(partial_dir) is False
    assert partial_dir.is_dir()
    assert list(partial_dir.iterdir()) == []

    full_dir = tmp_path / "rea_full"
    _copy_rea_clip1(full_dir)
    (full_dir / "stems").mkdir(parents=True, exist_ok=True)
    marker = full_dir / "stems" / "vocals.wav"
    marker.write_bytes(b"cached-vocals")

    assert _prepare_rea_dir(full_dir) is True
    assert (full_dir / "VIDEO.md").is_file()
    assert (full_dir / "breakdown.json").is_file()
    assert (full_dir / "storyboard.jpg").is_file()
    assert marker.read_bytes() == b"cached-vocals"
