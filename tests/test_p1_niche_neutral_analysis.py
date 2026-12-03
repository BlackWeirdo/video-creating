"""Real SQLite + FFmpeg tests for P1 niche-neutral beat roles, formulas, and caption-primed ASR (no mocks)."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel, ValidationError

from videocreator.app import create_app
from videocreator.paths import REPO_ROOT
from videocreator.pipeline.plan_prompts import _analysis_block
from videocreator.pipeline.plan_schema import DEFAULT_FORMULAS
from videocreator.trends.analyse import (
    TrendAnalysisSchema,
    TrendBeatSchema,
    analyse_trend_item,
    default_transcribe_fn,
    whisper_hint_from_caption,
)
from videocreator.trends.base import TrendItem
from videocreator.trends.rea_reference import _read_rea_outputs
from videocreator.trends.scan import upsert_trend_item
from videocreator.trends.suggest import BeatPlan, BeatShotMapping
from videocreator.trends.suggestion_formula import trim_analysis

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)

SAMPLE_CLIP = REPO_ROOT / "tests" / "samples" / "clip1_6s.mp4"
SAMPLE_REA_DIR = REPO_ROOT / "tests" / "samples" / "rea_clip1"


class _DeterministicVisionProvider:
    name = "claude_api"
    route_kind = "api"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[T],
        *,
        thumbnails: list[Path] | None = None,
    ) -> T:
        self.prompts.append(prompt)
        return schema.model_validate(
            {
                "hook": "Cận cảnh cách pha trà nhanh gọn buổi sáng",
                "hook_spoken": "Đừng pha trà theo cách cũ nữa",
                "hook_onscreen_text": "3 GIÂY PHA TRÀ",
                "structure": [
                    {
                        "t": "0-2s",
                        "duration_s": 2.0,
                        "role": "hook",
                        "what": "Mở đầu gây tò mò",
                        "visual_tags": ["closeup"],
                    },
                    {
                        "t": "2-4s",
                        "duration_s": 2.0,
                        "role": "demo",
                        "what": "Thao tác thực hiện trực tiếp",
                        "visual_tags": ["demo"],
                    },
                    {
                        "t": "4-6s",
                        "duration_s": 2.0,
                        "role": "reveal",
                        "what": "Lộ thành phẩm hoàn chỉnh",
                        "visual_tags": ["reveal"],
                    },
                ],
                "cut_pace_s": 2.0,
                "text_style": "Chữ đậm viền sáng",
                "music_mood": "Tươi sáng, nhẹ nhàng",
                "why_it_works": "Nhịp demo và reveal rõ ràng",
                "analysis_mode": "video",
                "reference_duration_s": 6.0,
                "audio_mode": "music_only",
                "hook_layout": "big_center_title",
                "energy_level": "moderate",
            }
        )


def test_whisper_hint_from_caption_strips_hashtags_urls_and_caps_length() -> None:
    assert (
        whisper_hint_from_caption(
            "Bông tai bạc 925 #bongtai #trangsuc https://x.y/z  siêu xinh"
        )
        == "Bông tai bạc 925 siêu xinh"
    )
    assert whisper_hint_from_caption("#fyp #viral #trangsuc") == ""
    assert whisper_hint_from_caption("   https://example.com/abc   www.shop.vn  ") == ""

    long_caption = "từ khóa " * 50
    hint = whisper_hint_from_caption(long_caption)
    assert len(hint) <= 200
    assert not hint.endswith(" ")


def test_default_transcribe_fn_runs_on_sample_clip_and_in_analyse_trend(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_asr", start_worker=False)
    paths = app.state.paths

    runner = default_transcribe_fn(
        paths,
        "Mẹo bếp sạch #meobep https://example.com/v1 với baking soda",
    )
    segs = runner(SAMPLE_CLIP)
    assert isinstance(segs, list)
    assert len(segs) >= 1

    # Verify `analyse_trend_item(..., transcribe_fn=None)` executes `default_transcribe_fn` end-to-end
    tid = upsert_trend_item(
        paths.db_file,
        TrendItem(
            source="tiktok",
            external_id="tt_niche_1",
            url="https://www.tiktok.com/@chef/video/1",
            author="chef",
            caption="Cách vệ sinh nồi inox #bep #meovat",
            published_at=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            metrics={"views": 50000, "likes": 2000},
        ),
    )

    def _copy_sample(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SAMPLE_CLIP, dest)
        return True

    def _copy_rea(_mp4: Path, out_dir: Path) -> dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(SAMPLE_REA_DIR, out_dir, dirs_exist_ok=True)
        return _read_rea_outputs(out_dir)

    vp = _DeterministicVisionProvider()
    res = analyse_trend_item(
        paths,
        tid,
        vision_provider=vp,  # type: ignore[arg-type]
        downloader_fn=_copy_sample,
        decompose_fn=_copy_rea,
        transcribe_fn=None,
    )
    assert res["video_status"] == "ok"
    assert [b["role"] for b in res["structure"]] == ["hook", "demo", "reveal"]
    assert "sửa các lỗi chính tả do nhận dạng giọng nói khi chắc chắn" in vp.prompts[0]


def test_trend_beat_schema_and_formulas_are_niche_neutral() -> None:
    for role in ("hook", "problem", "setup", "demo", "closeup", "reveal", "proof", "payoff", "cta"):
        beat = TrendBeatSchema(duration_s=2.0, role=role, what="Mô tả nhịp")  # type: ignore[arg-type]
        assert beat.role == role

    for legacy_role in ("wearing", "process"):
        with pytest.raises(ValidationError):
            TrendBeatSchema(duration_s=2.0, role=legacy_role, what="Cũ")  # type: ignore[arg-type]

    assert DEFAULT_FORMULAS == (
        "hook-first",
        "problem-solution",
        "demo-result",
        "story-emotion",
        "collection",
    )
    assert "demo" in (TrendBeatSchema.model_fields["role"].description or "")
    assert "sửa lỗi chính tả" in (TrendAnalysisSchema.model_fields["hook_spoken"].description or "")
    assert "demo" in (BeatShotMapping.model_fields["role"].description or "")
    assert "reveal" in (BeatPlan.model_fields["role"].description or "")


def test_legacy_analysis_with_wearing_role_passes_trim_and_analysis_block() -> None:
    legacy_analysis = {
        "hook": "Cận cảnh đeo khuyên tai dưới nắng",
        "structure": [
            {"t": "0-2s", "duration_s": 2.0, "role": "hook", "what": "Cận cảnh hộp quà"},
            {"t": "2-6s", "duration_s": 4.0, "role": "wearing", "what": "Đeo khuyên tai lên tai"},
            {"t": "6-9s", "duration_s": 3.0, "role": "process", "what": "Đánh bóng mặt bạc"},
        ],
        "cut_pace_s": 3.0,
        "text_style": "Chữ thanh mảnh",
        "music_mood": "Nhẹ nhàng",
        "why_it_works": "Thấy rõ kích thước thực tế khi đeo",
        "analysis_mode": "video",
        "reference_duration_s": 9.0,
        "audio_mode": "music_only",
        "hook_layout": "clean_bottom",
        "energy_level": "calm",
    }
    trimmed = trim_analysis(legacy_analysis)
    assert [b["role"] for b in trimmed["structure"]] == ["hook", "wearing", "process"]
    block = _analysis_block(trimmed)
    assert "wearing" in block
    assert "process" in block
    assert "Đeo khuyên tai lên tai" in block
