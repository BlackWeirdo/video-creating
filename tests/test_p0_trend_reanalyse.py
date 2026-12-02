"""Real SQLite & FastAPI TestClient tests for WP-C metadata-only filtering and re-analysis (no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.paths import get_paths
from videocreator.timeutil import utc_now_iso
from videocreator.trends.analyse import TrendMetadataAnalysisSchema
from videocreator.trends.analyse_queue import enqueue_top_trends
from videocreator.trends.base import TrendItem
from videocreator.trends.links import run_analyse_trend_job
from videocreator.trends.rea_reference import ReaVideoError
from videocreator.trends.scan import upsert_trend_item
from videocreator.trends.suggest import (
    SuggestionsBatchSchema,
    make_suggestions,
    select_suggestion_candidates,
)

pytestmark = pytest.mark.local


def _seed_trend(
    db_file: Path,
    *,
    source: str = "tiktok",
    ext_id: str = "t1",
    url: str = "https://www.tiktok.com/@creator/video/1",
    score: float = 80.0,
    pinned: bool = False,
    analysis: dict[str, Any] | None = None,
) -> int:
    metrics: dict[str, Any] = {"views": 50000, "likes": 1500}
    if pinned:
        metrics["pinned"] = True
    tid = upsert_trend_item(
        db_file,
        TrendItem(
            source=source,
            external_id=ext_id,
            url=url,
            author="@creator",
            caption="Mẹo đeo bông tai cho mặt tròn",
            published_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            metrics=metrics,
        ),
    )
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE trend_items SET score = ?, analysis_json = ? WHERE id = ?",
            (
                score,
                json.dumps(analysis, ensure_ascii=False) if analysis is not None else None,
                tid,
            ),
        )
    return tid


class _InvalidTidSuggestWriter:
    def generate_json(self, prompt: str, schema: type[SuggestionsBatchSchema]) -> SuggestionsBatchSchema:
        return schema.model_validate(
            {
                "suggestions": [
                    {
                        "trend_item_id": 999999,
                        "text": "Gợi ý gắn sai trend_item_id",
                        "formula_name": "bad-id",
                    }
                ]
            }
        )


class _DeterministicMetadataWriter:
    def generate_json(self, prompt: str, schema: type) -> Any:
        if schema is TrendMetadataAnalysisSchema:
            return schema.model_validate(
                {
                    "hook": "Ý tưởng mở đầu mới từ caption",
                    "why_it_works": "Câu hỏi trực tiếp gây tò mò",
                }
            )
        if schema is SuggestionsBatchSchema:
            return schema.model_validate({"suggestions": []})
        return schema.model_validate({"format_id": None, "new_format": None})


def test_select_suggestion_candidates_filters_unpinned_metadata_only(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    unpinned_meta = _seed_trend(
        paths.db_file,
        ext_id="unpinned_meta",
        score=999.0,
        pinned=False,
        analysis={"hook": "Caption", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    pinned_meta = _seed_trend(
        paths.db_file,
        ext_id="pinned_meta",
        score=20.0,
        pinned=True,
        analysis={"hook": "Pinned caption", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    video_item = _seed_trend(
        paths.db_file,
        ext_id="video_item",
        score=50.0,
        pinned=False,
        analysis={"hook": "Real video", "why_it_works": "W", "analysis_mode": "video"},
    )

    auto_cands = select_suggestion_candidates(paths.db_file)
    auto_ids = [int(c["id"]) for c in auto_cands]
    assert unpinned_meta not in auto_ids
    assert auto_ids == [pinned_meta, video_item]

    explicit_cands = select_suggestion_candidates(paths.db_file, trend_item_ids=[unpinned_meta])
    assert [int(c["id"]) for c in explicit_cands] == [unpinned_meta]


def test_make_suggestions_skips_invalid_trend_item_id(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    _seed_trend(
        paths.db_file,
        ext_id="valid_vid",
        analysis={"hook": "Video thật", "why_it_works": "Hay", "analysis_mode": "video"},
    )

    created = make_suggestions(
        paths,
        writer_provider=_InvalidTidSuggestWriter(),
        notify=False,
        auto_produce=False,
    )
    assert created == []
    assert query_all(paths.db_file, "SELECT id FROM suggestions") == []


def test_enqueue_top_trends_requeues_only_legacy_metadata_only(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    legacy_tt = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="legacy_tt",
        analysis={"hook": "Cũ", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    failed_dl_tt = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="failed_dl_tt",
        analysis={
            "hook": "Tải lỗi",
            "why_it_works": "W",
            "analysis_mode": "metadata_only",
            "video_status": "download_failed",
        },
    )
    ad_lib = _seed_trend(
        paths.db_file,
        source="ad_library",
        ext_id="ad_meta",
        analysis={"hook": "Ad", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    video_done = _seed_trend(
        paths.db_file,
        source="youtube",
        ext_id="yt_video",
        analysis={
            "hook": "Video",
            "why_it_works": "W",
            "analysis_mode": "video",
            "video_status": "ok",
        },
    )

    queued = enqueue_top_trends(paths, top_n=5)
    assert queued == [legacy_tt]
    assert failed_dl_tt not in queued
    assert ad_lib not in queued
    assert video_done not in queued


def test_api_v1_analyse_trend_reanalyse_and_dedupe(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    meta_id = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="meta_api",
        analysis={"hook": "Cũ", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    video_id = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="vid_api",
        analysis={"hook": "Video", "why_it_works": "W", "analysis_mode": "video"},
    )

    with TestClient(app) as client:
        r1 = client.post(f"/api/v1/trends/{meta_id}/analyse")
        assert r1.status_code == 200
        assert r1.json() == {"queued": True, "item_id": meta_id}

        jobs = query_all(
            paths.db_file,
            "SELECT kind, ref_id, status FROM jobs WHERE kind = 'analyse_trend' AND ref_id = ?",
            (meta_id,),
        )
        assert jobs == [{"kind": "analyse_trend", "ref_id": meta_id, "status": "queued"}]

        r2 = client.post(f"/api/v1/trends/{meta_id}/analyse")
        assert r2.status_code == 200
        assert r2.json() == {"queued": False, "item_id": meta_id}

        r3 = client.post(f"/api/v1/trends/{video_id}/analyse")
        assert r3.status_code == 200
        assert r3.json() == {"queued": False, "item_id": video_id}


def test_run_analyse_trend_job_reanalyses_metadata_only_and_preserves_on_rea_error(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    meta_unsafe_id = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="meta_unsafe",
        url="http://127.0.0.1/x",
        analysis={"hook": "Cũ", "why_it_works": "W", "analysis_mode": "metadata_only"},
    )
    video_payload = {"hook": "Video giữ nguyên", "why_it_works": "W", "analysis_mode": "video"}
    video_id = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="vid_keep",
        analysis=video_payload,
    )

    run_analyse_trend_job(paths, meta_unsafe_id, writer_provider=_DeterministicMetadataWriter())
    row_meta = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (meta_unsafe_id,))
    assert row_meta is not None
    updated = json.loads(row_meta["analysis_json"])
    assert updated["video_status"] == "unsafe_url"
    assert updated["hook"] == "Ý tưởng mở đầu mới từ caption"

    msg_vid = run_analyse_trend_job(paths, video_id, writer_provider=_DeterministicMetadataWriter())
    assert "already analysed" in msg_vid
    row_vid = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (video_id,))
    assert row_vid is not None and json.loads(row_vid["analysis_json"]) == video_payload

    # Re-analysis failure (ReaVideoError) must preserve old analysis_json and record analysis_error
    old_meta = {"hook": "Giữ nguyên khi lỗi", "why_it_works": "W", "analysis_mode": "metadata_only"}
    rea_fail_id = _seed_trend(
        paths.db_file,
        source="tiktok",
        ext_id="rea_fail_keep",
        url="https://www.tiktok.com/@creator/video/999",
        analysis=old_meta,
    )
    bad_mp4 = paths.reference_dir / f"ref_{rea_fail_id}.mp4"
    bad_mp4.parent.mkdir(parents=True, exist_ok=True)
    bad_mp4.write_bytes(b"not-a-valid-video")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO reference_videos (trend_item_id, path, downloaded_at, deleted_at) VALUES (?, ?, ?, NULL)",
            (rea_fail_id, f"reference/ref_{rea_fail_id}.mp4", utc_now_iso()),
        )

    with pytest.raises(ReaVideoError):
        run_analyse_trend_job(paths, rea_fail_id, writer_provider=_DeterministicMetadataWriter())

    row_fail = query_one(
        paths.db_file,
        "SELECT analysis_json, analysis_status, analysis_error FROM trend_items WHERE id = ?",
        (rea_fail_id,),
    )
    assert row_fail is not None
    assert json.loads(row_fail["analysis_json"]) == old_meta
    assert row_fail["analysis_status"] == "failed"
    assert row_fail["analysis_error"] and "rea-video" in row_fail["analysis_error"]
