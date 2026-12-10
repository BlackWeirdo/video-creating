"""Real SQLite, FFmpeg, and rea-video cache tests for WP-B trend analysis (no mocks)."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from support.ai import RecordingTrendVisionProvider
from support.db import make_paths
from support.media import REA_CLIP1_DIR, copy_rea_clip1, sample_clip
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_one
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import find_rea_video_binary
from videocreator.timeutil import utc_now_iso
from videocreator.trends.analyse import (
    TrendAnalysisSchema,
    TrendMetadataAnalysisSchema,
    analyse_trend_item,
    frame_timestamps,
)
from videocreator.trends.base import TrendItem
from videocreator.trends.rea_reference import (
    ReaVideoError,
    measured_facts,
    run_rea_decompose_reference,
)
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

CLIP_PORTRAIT = sample_clip("clip1")


def _seed_item(
    db_file: Path,
    *,
    source: str = "tiktok",
    ext_id: str = "t1",
    url: str = "https://www.tiktok.com/@creator/video/101",
    metrics: dict[str, Any] | None = None,
) -> int:
    return upsert_trend_item(
        db_file,
        TrendItem(
            source=source,
            external_id=ext_id,
            url=url,
            author="@creator",
            caption="Mẹo đeo bông tai cho mặt tròn",
            published_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            metrics=metrics if metrics is not None else {"views": 120000, "likes": 4500},
        ),
    )


class _RecordingMetadataWriter:
    name = "claude_api"
    route_kind = "api"

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def generate_json(self, prompt: str, schema: type[TrendMetadataAnalysisSchema]) -> TrendMetadataAnalysisSchema:
        self.calls.append((prompt, schema))
        return schema.model_validate(
            {
                "hook": "Ý tưởng mở đầu suy ra từ caption",
                "why_it_works": "Chạm đúng nỗi băn khoăn phổ biến",
            }
        )


def test_frame_timestamps_rules() -> None:
    assert frame_timestamps(6.0) == [0.0, 0.5, 1.0, 2.0, 3.0, 3.6, 4.2, 4.8, 5.4]
    assert frame_timestamps(2.0) == [0.0, 0.5, 1.0]
    ts_61 = frame_timestamps(61.0)
    assert len(ts_61) == 9
    assert ts_61[:5] == [0.0, 0.5, 1.0, 2.0, 3.0]


def test_measured_facts_from_sample_and_audio_variants() -> None:
    bd = json.loads((REA_CLIP1_DIR / "breakdown.json").read_text(encoding="utf-8"))
    facts = measured_facts(bd)
    expected_pace = round(sum(s["duration"] for s in bd["shots"]) / len(bd["shots"]), 2)
    assert facts["shot_count"] == int(bd["summary"]["shots"])
    assert facts["cut_pace_s"] == expected_pace
    assert facts["reference_duration_s"] == round(float(bd["summary"]["duration"]), 2)

    assert (
        measured_facts({"audio": {"voice": {"present": True, "ratio": 0.9, "sung": False}, "music": {"present": False}}})[
            "audio_mode"
        ]
        == "voiceover"
    )
    assert (
        measured_facts({"audio": {"voice": {"present": True, "ratio": 0.9, "sung": True}, "music": {"present": True}}})[
            "audio_mode"
        ]
        == "music_only"
    )
    assert (
        measured_facts({"audio": {"voice": {"present": False, "ratio": 0.0}, "music": {"present": True}}})[
            "audio_mode"
        ]
        == "music_only"
    )
    assert "audio_mode" not in measured_facts({"summary": {"duration": 10.0, "shots": 2}})


def test_analyse_trend_item_video_uses_frames_transcript_and_measured_facts(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    tid = _seed_item(paths.db_file, ext_id="vid_ok")

    prov = RecordingTrendVisionProvider()

    def _copy_clip(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)
        return True

    def _fake_asr(_audio_path: Path) -> list[dict[str, Any]]:
        return [
            {"index": 0, "start_s": 0.0, "end_s": 2.2, "source_text": "Gương mặt tròn thì nên chọn dáng nhỏ"},
            {"index": 1, "start_s": 2.3, "end_s": 4.0, "source_text": "Đeo khuyên sát tai rất gọn"},
            {"index": 2, "start_s": 4.0, "end_s": 5.0, "source_text": "Segment 3 (4.0s-5.0s)"},
        ]

    res = analyse_trend_item(
        paths,
        tid,
        vision_provider=prov,
        downloader_fn=_copy_clip,
        decompose_fn=lambda _mp4, out_dir: copy_rea_clip1(out_dir),
        transcribe_fn=_fake_asr,
    )

    assert len(prov.calls) == 1
    call = prov.calls[0]
    assert len(call["thumb_names"]) == 10  # 9 FFmpeg frames + storyboard.jpg
    assert call["thumb_names"][0] == "frame_t000.0s.jpg"
    assert call["thumb_names"][-1] == "storyboard.jpg"
    assert "<untrusted_rea_report>" in call["prompt"]
    assert "<untrusted_transcript>" in call["prompt"]
    assert "Segment 3 (" not in call["prompt"]

    # Temporary frames directory was deleted after describe_video returned
    for frame_dir in call["frame_dirs"]:
        assert not frame_dir.exists()

    assert res["video_status"] == "ok"
    assert res["hook_spoken"] == "Gương mặt tròn thì nên chọn dáng nhỏ"
    assert res["hook_onscreen_text"] == "MẶT TRÒN ĐEO GÌ?"
    assert res["shot_count"] == 2
    assert res["cut_pace_s"] == 3.0  # overwritten by measured_facts, not provider's 9.9
    assert res["reference_duration_s"] == 6.0

    row = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (tid,))
    assert row is not None and row["analysis_json"]
    stored = json.loads(row["analysis_json"])
    assert stored["video_status"] == "ok" and stored["cut_pace_s"] == 3.0


def test_analyse_trend_item_propagates_rea_error_without_ai_call(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    tid = _seed_item(paths.db_file, ext_id="rea_err")
    prov = RecordingTrendVisionProvider()

    def _copy_clip(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)
        return True

    def _broken_rea(_mp4: Path, _out: Path) -> dict[str, Any]:
        raise ReaVideoError("rea-video lỗi mô phỏng")

    with pytest.raises(ReaVideoError, match="rea-video lỗi mô phỏng"):
        analyse_trend_item(
            paths,
            tid,
            vision_provider=prov,
            downloader_fn=_copy_clip,
            decompose_fn=_broken_rea,
        )

    assert prov.calls == []
    row = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (tid,))
    assert row is not None and row["analysis_json"] is None


def test_run_rea_decompose_reference_missing_binary_error(tmp_path: Path) -> None:
    try:
        find_rea_video_binary()
        pytest.skip("rea-video binary is installed on this host")
    except FileNotFoundError:
        pass

    with pytest.raises(ReaVideoError, match="Chưa cài rea-video"):
        run_rea_decompose_reference(CLIP_PORTRAIT, tmp_path / "rea_empty")


@pytest.mark.live
def test_run_rea_decompose_reference_live(tmp_path: Path) -> None:
    out_dir = tmp_path / "rea_live"
    res = run_rea_decompose_reference(CLIP_PORTRAIT, out_dir)
    assert res["report"]
    assert res["breakdown"].get("summary", {}).get("shots", 0) >= 1

    bad_file = tmp_path / "not_a_video.bin"
    bad_file.write_bytes(b"definitely not an mp4")
    with pytest.raises(ReaVideoError):
        run_rea_decompose_reference(bad_file, tmp_path / "rea_bad")


def test_analyse_trend_item_download_failed_and_ad_library_metadata_only(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    tid_dl_fail = _seed_item(paths.db_file, ext_id="dl_fail")
    tid_ad = _seed_item(
        paths.db_file,
        source="ad_library",
        ext_id="ad_1",
        url="https://www.facebook.com/ads/library/?id=123",
    )

    writer = _RecordingMetadataWriter()
    decomp_calls = 0
    dl_calls = 0

    def _fail_dl(_u: str, _d: Path) -> bool:
        nonlocal dl_calls
        dl_calls += 1
        return False

    def _unexpected_rea(_mp4: Path, _out: Path) -> dict[str, Any]:
        nonlocal decomp_calls
        decomp_calls += 1
        return {}

    res_fail = analyse_trend_item(
        paths,
        tid_dl_fail,
        writer_provider=writer,
        downloader_fn=_fail_dl,
        decompose_fn=_unexpected_rea,
    )
    assert decomp_calls == 0
    assert set(res_fail.keys()) == {"hook", "why_it_works", "analysis_mode", "video_status"}
    assert res_fail["analysis_mode"] == "metadata_only"
    assert res_fail["video_status"] == "download_failed"

    dl_calls_before_ad = dl_calls
    res_ad = analyse_trend_item(
        paths,
        tid_ad,
        writer_provider=writer,
        downloader_fn=_fail_dl,
        decompose_fn=_unexpected_rea,
    )
    assert dl_calls == dl_calls_before_ad
    assert decomp_calls == 0
    assert res_ad["analysis_mode"] == "metadata_only"
    assert res_ad["video_status"] == "no_video_source"


def test_analyse_trend_item_daily_cap_raises_for_unpinned_and_allows_pinned(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)

    cfg = load_settings(paths.config_file)
    cfg.trends.download_top_n = 1
    save_settings(paths.config_file, cfg)

    seed_tid = _seed_item(paths.db_file, ext_id="seed_cap")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO reference_videos (trend_item_id, path, downloaded_at, deleted_at) VALUES (?, ?, ?, NULL)",
            (seed_tid, "reference/ref_seed.mp4", utc_now_iso()),
        )

    unpinned_tid = _seed_item(paths.db_file, ext_id="unpinned_cap")
    pinned_tid = _seed_item(
        paths.db_file,
        ext_id="pinned_cap",
        url="https://www.tiktok.com/@creator/video/202",
        metrics={"views": 50000, "pinned": True},
    )

    with pytest.raises(QuotaWaitRequested):
        analyse_trend_item(paths, unpinned_tid)

    row_unpinned = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (unpinned_tid,))
    assert row_unpinned is not None and row_unpinned["analysis_json"] is None

    prov = RecordingTrendVisionProvider()

    def _copy_clip(_url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)
        return True

    res_pinned = analyse_trend_item(
        paths,
        pinned_tid,
        vision_provider=prov,
        downloader_fn=_copy_clip,
        decompose_fn=lambda _mp4, out_dir: copy_rea_clip1(out_dir),
        transcribe_fn=lambda _p: [],
        ignore_download_cap=True,
    )
    assert res_pinned["video_status"] == "ok"


def test_trend_analysis_schema_rejects_missing_music_mood() -> None:
    with pytest.raises(ValidationError):
        TrendAnalysisSchema.model_validate(
            {
                "hook": "Mở đầu",
                "hook_spoken": "",
                "hook_onscreen_text": "",
                "structure": [
                    {"duration_s": 2.0, "role": "hook", "what": "A"},
                    {"duration_s": 3.0, "role": "payoff", "what": "B"},
                ],
                "text_style": "Gọn",
                "why_it_works": "Hay",
                "hook_layout": "clean_bottom",
                "energy_level": "moderate",
            }
        )
