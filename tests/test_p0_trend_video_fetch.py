"""Real SQLite tests for WP-A reference video fetching & bundled yt-dlp updater (no mocks)."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_all
from videocreator.paths import get_paths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.timeutil import UTC_ISO_FORMAT
from videocreator.trends.analyse import TrendMetadataAnalysisSchema, analyse_trend_item
from videocreator.trends.base import TrendItem
from videocreator.trends.download import (
    _default_yt_dlp_download,
    count_today_reference_downloads,
    fetch_reference_video_detailed,
    update_bundled_yt_dlp,
)
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
CLIP_PORTRAIT = SAMPLES_DIR / "clip1_6s.mp4"


def _seed_trend(db_file: Path, *, ext_id: str, url: str) -> int:
    return upsert_trend_item(
        db_file,
        TrendItem(
            source="tiktok",
            external_id=ext_id,
            url=url,
            author="@creator",
            caption="Test trend caption",
            published_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            metrics={"views": 50000, "likes": 1200},
        ),
    )


def test_fetch_reference_video_detailed_reasons_and_caching(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    assert fetch_reference_video_detailed(paths, 999999) == (None, "missing")

    unsafe_id = _seed_trend(
        paths.db_file,
        ext_id="unsafe_1",
        url="http://127.0.0.1/internal.mp4",
    )
    assert fetch_reference_video_detailed(paths, unsafe_id) == (None, "unsafe_url")

    fail_id = _seed_trend(
        paths.db_file,
        ext_id="fail_1",
        url="https://www.tiktok.com/@creator/video/1001",
    )
    p_fail, r_fail = fetch_reference_video_detailed(
        paths, fail_id, downloader_fn=lambda _u, _d: False
    )
    assert p_fail is None and r_fail == "download_failed"

    # Fill daily cap using real reference_videos rows
    cfg = load_settings(paths.config_file)
    cfg.trends.download_top_n = 1
    save_settings(paths.config_file, cfg)

    fixed_now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    cap_seed_id = _seed_trend(
        paths.db_file,
        ext_id="cap_seed",
        url="https://www.tiktok.com/@creator/video/1002",
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO reference_videos (trend_item_id, path, downloaded_at, deleted_at) VALUES (?, ?, ?, NULL)",
            (cap_seed_id, "reference/ref_cap_seed.mp4", fixed_now.strftime(UTC_ISO_FORMAT)),
        )

    capped_id = _seed_trend(
        paths.db_file,
        ext_id="capped_1",
        url="https://www.tiktok.com/@creator/video/1003",
    )
    p_cap, r_cap = fetch_reference_video_detailed(
        paths,
        capped_id,
        downloader_fn=lambda _u, _d: True,
        now_dt=fixed_now,
    )
    assert p_cap is None and r_cap == "daily_cap"

    # Raise cap, download real sample clip, then verify second call hits cache without downloading
    cfg.trends.download_top_n = 5
    save_settings(paths.config_file, cfg)

    ok_id = _seed_trend(
        paths.db_file,
        ext_id="ok_1",
        url="https://www.tiktok.com/@creator/video/1004",
    )
    calls: list[str] = []

    def _copy_sample(url: str, dest: Path) -> bool:
        calls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)
        return True

    p_ok, r_ok = fetch_reference_video_detailed(
        paths, ok_id, downloader_fn=_copy_sample, now_dt=fixed_now
    )
    assert r_ok == "ok" and p_ok is not None and p_ok.is_file()
    assert len(calls) == 1
    rows = query_all(
        paths.db_file,
        "SELECT trend_item_id, path, deleted_at FROM reference_videos WHERE trend_item_id = ?",
        (ok_id,),
    )
    assert len(rows) == 1 and rows[0]["deleted_at"] is None

    p_cached, r_cached = fetch_reference_video_detailed(
        paths, ok_id, downloader_fn=_copy_sample, now_dt=fixed_now
    )
    assert r_cached == "ok" and p_cached == p_ok
    assert len(calls) == 1


def test_update_bundled_yt_dlp_skips_when_env_override_points_elsewhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom_bin = tmp_path / "custom-yt-dlp.exe"
    custom_bin.write_bytes(b"stub")
    monkeypatch.setenv("VIDEOCREATOR_YTDLP_BIN", str(custom_bin))
    assert update_bundled_yt_dlp() == "skipped"


@pytest.mark.live
def test_default_yt_dlp_download_public_tiktok_live(tmp_path: Path) -> None:
    dest = tmp_path / "tiktok_live.mp4"
    ok = _default_yt_dlp_download(
        "https://www.tiktok.com/@tiktokshop_love/video/7710190083126611218",
        dest,
    )
    assert ok is True
    assert dest.is_file() and dest.stat().st_size > 10_000


def _write_audio_only_mp4(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:a",
            "aac",
            str(dest),
        ]
    )


class _MetadataOnlyWriter:
    name = "claude_api"
    route_kind = "api"

    def generate_json(
        self, prompt: str, schema: type[TrendMetadataAnalysisSchema]
    ) -> TrendMetadataAnalysisSchema:
        return schema.model_validate(
            {
                "hook": "Ý tưởng mở đầu từ caption",
                "why_it_works": "Khớp từ khóa xu hướng",
            }
        )


def test_fetch_reference_video_rejects_audio_only_without_using_daily_slot(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    tid = _seed_trend(
        paths.db_file,
        ext_id="audio_only_1",
        url="https://www.tiktok.com/@creator/video/2001",
    )

    def _dl_audio(_url: str, dest: Path) -> bool:
        _write_audio_only_mp4(dest)
        return True

    path_res, reason = fetch_reference_video_detailed(
        paths, tid, downloader_fn=_dl_audio
    )
    assert path_res is None
    assert reason == "no_video_stream"
    assert not (paths.reference_dir / f"ref_{tid}.mp4").exists()
    rows = query_all(
        paths.db_file,
        "SELECT id FROM reference_videos WHERE trend_item_id = ?",
        (tid,),
    )
    assert rows == []
    assert count_today_reference_downloads(paths.db_file) == 0


def test_analyse_trend_item_falls_back_to_metadata_only_on_audio_only_download(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    tid = _seed_trend(
        paths.db_file,
        ext_id="audio_only_analyse",
        url="https://www.tiktok.com/@creator/video/2002",
    )

    decomp_calls = 0

    def _dl_audio(_url: str, dest: Path) -> bool:
        _write_audio_only_mp4(dest)
        return True

    def _unexpected_rea(_mp4: Path, _out: Path) -> dict:
        nonlocal decomp_calls
        decomp_calls += 1
        return {}

    writer = _MetadataOnlyWriter()
    res = analyse_trend_item(
        paths,
        tid,
        writer_provider=writer,  # type: ignore[arg-type]
        downloader_fn=_dl_audio,
        decompose_fn=_unexpected_rea,
    )
    assert decomp_calls == 0
    assert res["analysis_mode"] == "metadata_only"
    assert res["video_status"] == "no_video_stream"
    assert count_today_reference_downloads(paths.db_file) == 0
