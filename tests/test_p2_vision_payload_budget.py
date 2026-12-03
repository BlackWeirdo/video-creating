"""Real SQLite + FFmpeg tests for trend vision payload budgeting and timeout sizing (no mocks)."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.ai.claude import _read_timeout_for_role
from videocreator.app import create_app
from videocreator.paths import REPO_ROOT
from videocreator.pipeline.probe import probe_video
from videocreator.trends.analyse import (
    VISION_IMAGE_BUDGET_B64,
    _extract_vision_images,
    analyse_trend_item,
    frame_timestamps,
)
from videocreator.trends.base import TrendItem
from videocreator.trends.rea_reference import _read_rea_outputs
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)

SAMPLE_CLIP = REPO_ROOT / "tests" / "samples" / "clip1_6s.mp4"
SAMPLE_REA_DIR = REPO_ROOT / "tests" / "samples" / "rea_clip1"
SAMPLE_STORYBOARD = SAMPLE_REA_DIR / "storyboard.jpg"


def _b64_total(paths_list: list[Path]) -> int:
    return sum(((p.stat().st_size + 2) // 3) * 4 for p in paths_list)


def _max_side(path: Path) -> int:
    info = probe_video(path)
    return max(int(info.width), int(info.height))


class _CapturingVisionProvider:
    name = "claude_api"
    route_kind = "api"

    def __init__(self) -> None:
        self.captured_b64_total = 0
        self.captured_names: list[str] = []

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[T],
        *,
        thumbnails: list[Path] | None = None,
    ) -> T:
        thumbs = list(thumbnails or [])
        self.captured_b64_total = _b64_total(thumbs)
        self.captured_names = [p.name for p in thumbs]
        return schema.model_validate(
            {
                "hook": "Cận cảnh hướng dẫn nhanh",
                "hook_spoken": "",
                "hook_onscreen_text": "",
                "structure": [
                    {"t": "0-3s", "duration_s": 3.0, "role": "hook", "what": "Mở đầu", "visual_tags": []},
                    {"t": "3-6s", "duration_s": 3.0, "role": "payoff", "what": "Kết quả", "visual_tags": []},
                ],
                "cut_pace_s": 2.0,
                "text_style": "Chữ trắng viền đen",
                "music_mood": "Nhẹ nhàng",
                "why_it_works": "Gọn và rõ",
                "analysis_mode": "video",
                "reference_duration_s": 6.0,
                "audio_mode": "music_only",
                "hook_layout": "big_center_title",
                "energy_level": "moderate",
            }
        )


def test_extract_vision_images_default_budget_scales_storyboard_in_tmp(tmp_path: Path) -> None:
    stamps = frame_timestamps(6.0)
    work = tmp_path / "t1"
    work.mkdir()
    imgs = _extract_vision_images(
        SAMPLE_CLIP, stamps, SAMPLE_STORYBOARD, work, trend_item_id=1
    )

    assert len(imgs) == len(stamps) + 1
    assert _b64_total(imgs) <= VISION_IMAGE_BUDGET_B64
    sb = imgs[-1]
    assert sb.name == "storyboard.jpg"
    assert sb.parent == work
    assert sb.resolve() != SAMPLE_STORYBOARD.resolve()
    assert _max_side(sb) <= 1024


def test_extract_vision_images_steps_down_to_middle_tier_when_first_exceeds(tmp_path: Path) -> None:
    stamps = frame_timestamps(6.0)
    # Build a synthetic mid-tier target by checking tier-1 size vs a tight middle budget
    work_tier1 = tmp_path / "t_full"
    work_tier1.mkdir()
    tier1_imgs = _extract_vision_images(
        SAMPLE_CLIP, stamps, SAMPLE_STORYBOARD, work_tier1, trend_item_id=2
    )
    tier1_b64 = _b64_total(tier1_imgs)

    # First verify tier 2 produces smaller bytes than tier 1, then set budget right above tier 2
    from videocreator.pipeline.thumbs import extract_thumbnail

    work_probe2 = tmp_path / "t_probe2"
    work_probe2.mkdir()
    tier2_probe: list[Path] = []
    for ts in stamps:
        out = work_probe2 / f"frame_t{ts:05.1f}s.jpg"
        extract_thumbnail(SAMPLE_CLIP, ts, out, max_side=560)
        tier2_probe.append(out)
    sb2 = work_probe2 / "storyboard.jpg"
    extract_thumbnail(SAMPLE_STORYBOARD, 0.0, sb2, max_side=800)
    tier2_probe.append(sb2)
    tier2_b64 = _b64_total(tier2_probe)
    assert tier2_b64 < tier1_b64

    work_mid = tmp_path / "t_mid"
    work_mid.mkdir()
    imgs = _extract_vision_images(
        SAMPLE_CLIP,
        stamps,
        SAMPLE_STORYBOARD,
        work_mid,
        trend_item_id=2,
        budget_b64=tier2_b64,
    )
    assert len(imgs) == len(stamps) + 1
    assert _b64_total(imgs) <= tier2_b64
    for f_img in imgs[:-1]:
        assert _max_side(f_img) <= 560
    assert imgs[-1].name == "storyboard.jpg"
    assert _max_side(imgs[-1]) <= 800


def test_extract_vision_images_drops_storyboard_at_lowest_tier_when_still_over_budget(
    tmp_path: Path,
) -> None:
    stamps = frame_timestamps(6.0)
    work = tmp_path / "t_drop"
    work.mkdir()
    imgs = _extract_vision_images(
        SAMPLE_CLIP,
        stamps,
        SAMPLE_STORYBOARD,
        work,
        trend_item_id=3,
        budget_b64=1,
    )

    assert len(imgs) == len(stamps)
    assert all(p.name != "storyboard.jpg" for p in imgs)
    assert not (work / "storyboard.jpg").exists()
    for f_img in imgs:
        assert _max_side(f_img) <= 420


def test_extract_vision_images_without_storyboard(tmp_path: Path) -> None:
    stamps = frame_timestamps(6.0)
    work = tmp_path / "t_nosb"
    work.mkdir()
    imgs = _extract_vision_images(
        SAMPLE_CLIP, stamps, None, work, trend_item_id=4
    )

    assert len(imgs) == len(stamps)
    assert all(p.name.startswith("frame_t") for p in imgs)


def test_analyse_trend_item_passes_budgeted_thumbnails_with_storyboard(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths

    tid = upsert_trend_item(
        paths.db_file,
        TrendItem(
            source="tiktok",
            external_id="tt_budget_1",
            url="https://www.tiktok.com/@creator/video/991",
            author="creator",
            caption="Test budget vision",
            published_at=datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc),
            metrics={"views": 50000, "likes": 1500},
        ),
    )

    def _copy_clip(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SAMPLE_CLIP, dest)
        return True

    def _copy_rea(_mp4: Path, out_dir: Path) -> dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(SAMPLE_REA_DIR, out_dir, dirs_exist_ok=True)
        return _read_rea_outputs(out_dir)

    vp = _CapturingVisionProvider()
    res = analyse_trend_item(
        paths,
        tid,
        vision_provider=vp,  # type: ignore[arg-type]
        downloader_fn=_copy_clip,
        decompose_fn=_copy_rea,
        transcribe_fn=lambda _p: [],
    )

    assert res["video_status"] == "ok"
    assert 0 < vp.captured_b64_total <= VISION_IMAGE_BUDGET_B64
    assert vp.captured_names[-1] == "storyboard.jpg"


def test_read_timeout_for_role() -> None:
    assert _read_timeout_for_role("vision") == 240.0
    assert _read_timeout_for_role("writer") == 120.0
    assert _read_timeout_for_role("checker") == 120.0
