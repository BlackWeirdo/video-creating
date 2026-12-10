"""Real SQLite + FFmpeg tests for 90-second reference video head trimming and partial rea-dir cleanup (no mocks)."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from support.ai import RecordingTrendVisionProvider
from support.db import make_paths
from support.media import copy_rea_clip1, sample_clip, sine_testsrc_video
from videocreator.pipeline.probe import probe_video
from videocreator.trends.analyse import analyse_trend_item
from videocreator.trends.base import TrendItem
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

CLIP_SHORT_6S = sample_clip("clip1")
_FRAME_NAME_RE = re.compile(r"^frame_t(\d+(?:\.\d+)?)s\.jpg$")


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


def test_trim_reference_head_100s_video(tmp_path: Path) -> None:
    from videocreator.trends.analyse import _trim_reference_head

    src_100s = sine_testsrc_video(tmp_path / "long_100s.mp4")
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
    src_100s = sine_testsrc_video(tmp_path / "source_100s.mp4")
    paths = make_paths(tmp_path / "app_data")
    tid = _seed_trend_item(paths.db_file, ext_id="long_100")
    prov = RecordingTrendVisionProvider()
    seen_decompose: list[tuple[Path, float]] = []
    seen_asr_paths: list[Path] = []

    def _copy_long(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_100s, dest)
        return True

    def _record_decompose(mp4_path: Path, out_dir: Path) -> dict[str, Any]:
        seen_decompose.append((mp4_path, probe_video(mp4_path).duration_s))
        return copy_rea_clip1(out_dir)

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
    paths = make_paths(tmp_path / "app_data")
    tid = _seed_trend_item(paths.db_file, ext_id="short_6")
    prov = RecordingTrendVisionProvider()
    seen_decompose: list[Path] = []

    def _copy_short(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_SHORT_6S, dest)
        return True

    def _record_decompose(mp4_path: Path, out_dir: Path) -> dict[str, Any]:
        seen_decompose.append(mp4_path)
        return copy_rea_clip1(out_dir)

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
    copy_rea_clip1(full_dir)
    (full_dir / "stems").mkdir(parents=True, exist_ok=True)
    marker = full_dir / "stems" / "vocals.wav"
    marker.write_bytes(b"cached-vocals")

    assert _prepare_rea_dir(full_dir) is True
    assert (full_dir / "VIDEO.md").is_file()
    assert (full_dir / "breakdown.json").is_file()
    assert (full_dir / "storyboard.jpg").is_file()
    assert marker.read_bytes() == b"cached-vocals"
