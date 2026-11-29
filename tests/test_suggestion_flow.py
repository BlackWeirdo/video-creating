"""Real SQLite + FastAPI + FFmpeg tests for workspace-scoped Trend Suggestion -> Videos flow
and clean Studio Backdrop / Trend Batch A/B planning (zero mocks per CLAUDE.md).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one
from videocreator.pipeline.batch_studio import create_batch_run, run_batch_run
from videocreator.pipeline.plan_request import run_plan_footage, save_plan_request_params
from videocreator.pipeline.plan_schema import FactCheckResult
from videocreator.pipeline.planner import create_remix_plans
from videocreator.pipeline.qc import run_video_qc
from videocreator.pipeline.render import render_video
from videocreator.workspaces import create_workspace


class _RealSuggestionPlanWriter:
    """Deterministic structured-output provider implementing the `AIProvider` protocol."""

    name = "local_test_writer"
    route_kind = "local"

    def __init__(self, shot_id: int) -> None:
        self.shot_id = shot_id

    def generate_json(self, prompt: str, schema: Any) -> Any:
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        cap = {
            "text": "Khám phá vòng bạc chế tác tinh xảo",
            "hashtags": ["trangsucbac", "bac925", "xuongbac"],
        }
        return schema.model_validate(
            {
                "plans": [
                    {
                        "formula": "hook-price-reveal",
                        "title": "Bí quyết chọn vòng bạc sáng bền",
                        "shots": [
                            {
                                "shot_id": self.shot_id,
                                "start_s": 0.0,
                                "duration_s": 2.4,
                                "text": "Vì sao vòng bạc chuẩn S925 luôn giữ độ sáng?",
                            },
                            {
                                "shot_id": self.shot_id,
                                "start_s": 2.4,
                                "duration_s": 2.4,
                                "text": "Xem chi tiết bề mặt đánh bóng thủ công ngay",
                            },
                        ],
                        "captions": {
                            p: cap for p in ("facebook", "instagram", "threads", "tiktok")
                        },
                    }
                ]
            }
        )


@pytest.mark.local
def test_accept_suggestion_workspace_scoping_empty_library_and_clean_backdrop_render(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    strict_ws = create_workspace(
        paths.db_file,
        name="Strict Brand WS",
        slug="strict-brand-ws",
        content_policy="strict_footage",
    )
    ai_ws = create_workspace(
        paths.db_file,
        name="Full AI Trend WS",
        slug="full-ai-trend-ws",
        content_policy="full_ai",
    )
    strict_ws_id = int(strict_ws)
    ai_ws_id = int(ai_ws)

    analysis_payload = {
        "hook": "Cận cảnh ánh bạc dưới nắng tự nhiên trong 2 giây đầu",
        "structure": [
            {"t": "0-2.5s", "duration_s": 2.5, "role": "hook", "what": "Mở hộp vòng bạc"},
            {"t": "2.5-5s", "duration_s": 2.5, "role": "payoff", "what": "Đeo lên cổ tay"},
        ],
        "cut_pace_s": 2.4,
        "text_style": "Chữ karaoke nổi bật",
        "music_mood": "Sôi động",
        "why_it_works": "Đi thẳng vào độ bóng thật ngay giây đầu tiên",
        "analysis_mode": "video",
        "reference_duration_s": 5.0,
        "audio_mode": "music_only",
        "hook_layout": "clean_bottom",
        "energy_level": "moderate",
    }

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (id, workspace_id, source, external_id, url, author, caption, published_at, score, analysis_json, analysis_status)
            VALUES
                (10, ?, 'tiktok', 'tt_strict', 'https://tiktok.com/@shop/video/10', 'shop_strict', 'Mẫu nhẫn bạc #bac925', '2026-11-26T00:00:00Z', 75.0, ?, 'done'),
                (20, ?, 'tiktok', 'tt_ai', 'https://tiktok.com/@nanonaon_/video/20', 'nanonaon_', 'Cận cảnh BST Bạc 925 #trangsuc @nanonaon_', '2026-11-26T00:00:00Z', 88.0, ?, 'done')
            """,
            (
                strict_ws_id,
                json.dumps(analysis_payload, ensure_ascii=False),
                ai_ws_id,
                json.dumps(analysis_payload, ensure_ascii=False),
            ),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES
                (101, ?, 10, 'Đề xuất cho Strict WS khi chưa có footage', '{"formula":"hook-first","recommended_shot_ids":[]}', 'new'),
                (202, ?, 20, 'Đề xuất cho Full AI WS khi chưa có footage', '{"formula":"hook-price-reveal","recommended_shot_ids":[]}', 'new')
            """,
            (strict_ws_id, ai_ws_id),
        )

    with TestClient(app) as client:
        # 1. Accepting in a Full AI workspace with 0 shots auto-creates Studio Backdrop shot and queues `plan` in `ai_ws_id`
        ok_resp = client.post(
            "/api/v1/suggestions/202/accept",
            json={"workspace_id": ai_ws_id, "count": 1, "auto_render": False},
        )
        assert ok_resp.status_code == 200, ok_resp.text
        ok_data = ok_resp.json()
        assert ok_data["accepted"] is True
        plan_job_id = int(ok_data["job_id"])

        job_row = query_one(paths.db_file, "SELECT * FROM jobs WHERE id = ?", (plan_job_id,))
        assert job_row is not None
        assert job_row["kind"] == "plan"
        assert int(job_row["workspace_id"]) == ai_ws_id

        ws_shots = query_all(
            paths.db_file,
            """
            SELECT s.*, a.path AS asset_path
            FROM shots s
            JOIN assets a ON s.asset_id = a.id
            WHERE a.workspace_id = ?
            """,
            (ai_ws_id,),
        )
        assert len(ws_shots) == 1
        backdrop_shot_id = int(ws_shots[0]["id"])
        assert "Nền Studio Chuyển Động" in str(ws_shots[0]["description"])
        backdrop_mp4 = paths.media_dir / str(ws_shots[0]["asset_path"])
        assert backdrop_mp4.exists()

        # 2. Strict Footage workspace STILL rejects cleanly with HTTP 400 (no cross-workspace shot leak) and keeps status='new'
        strict_resp = client.post(
            "/api/v1/suggestions/101/accept",
            json={"workspace_id": strict_ws_id},
        )
        assert strict_resp.status_code == 400
        assert "Kho Footage & Shot" in strict_resp.json()["detail"]
        s101 = query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = 101")
        assert s101 is not None and s101["status"] == "new"

        # 3. Execute planner for Suggestion #202 into `ai_ws_id` and verify `/api/v1/videos?workspace_id=...`
        req_file = paths.work_dir / "plan_req_-202.json"
        assert req_file.exists()
        saved_entries = json.loads(req_file.read_text(encoding="utf-8"))
        assert saved_entries[0]["workspace_id"] == ai_ws_id
        req_file.unlink(missing_ok=True)

        writer = _RealSuggestionPlanWriter(backdrop_shot_id)
        created_vids = create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="none",
            caption_lang="vi",
            target_duration_s=5.0,
            formula=saved_entries[0]["formula"],
            suggestion_id=202,
            auto_render=False,
            writer_provider=writer,
            checker_provider=writer,
            workspace_id=ai_ws_id,
        )
        assert len(created_vids) == 1
        vid_id = created_vids[0]

        vids_resp = client.get(f"/api/v1/videos?workspace_id={ai_ws_id}")
        assert vids_resp.status_code == 200
        vids_list = vids_resp.json()["videos"]
        assert len(vids_list) == 1
        assert vids_list[0]["id"] == vid_id
        assert vids_list[0]["plan"]["title"] == "Bí quyết chọn vòng bạc sáng bền"

        # Default workspace (1) does NOT wrongly receive `ai_ws_id`'s video
        ws1_vids = client.get("/api/v1/videos?workspace_id=1").json()["videos"]
        assert all(v["id"] != vid_id for v in ws1_vids)

        # Render the video on the Studio Backdrop shot and verify technical QC passes
        render_video(paths, vid_id, preset="ultrafast", report_progress=False)
        rendered_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_id,))
        assert rendered_row is not None and rendered_row["status"] == "pending_approval"
        out_mp4 = paths.media_dir / str(rendered_row["output_path"])
        qc = run_video_qc(out_mp4, expect_voice=False)
        assert qc["passed"] is True
        assert qc["black_duration_s"] == 0.0

        # 4. Trend Batch A/B ("Tạo A/B") sets proper title and never uses raw author handle as dialogue
        batch = create_batch_run(
            paths,
            workspace_id=ai_ws_id,
            title="Test Trend Batch",
            source_kind="trends",
            items=[20],
            ab_count=2,
            style_presets=["tiktok_karaoke", "neon_glow"],
            aspect_ratio="9:16",
            target_lang="vi",
        )
        finished_batch = run_batch_run(paths, int(batch["id"]))
        assert finished_batch["status"] == "completed"
        for b_item in finished_batch["items"]:
            b_vid = query_one(
                paths.db_file, "SELECT * FROM videos WHERE id = ?", (int(b_item["video_id"]),)
            )
            assert b_vid is not None
            b_plan = json.loads(b_vid["plan_json"])
            assert b_plan.get("title") and "Cận cảnh BST Bạc 925" in b_plan["title"]
            for s in b_plan["shots"]:
                assert "nanonaon_" not in s["text"]
                assert not re.search(r"[#@]\S+", s["text"])


@pytest.mark.local
def test_failed_plan_job_reopens_accepted_suggestion_as_sent(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (id, workspace_id, source, external_id, url, author, published_at, score, analysis_json)
            VALUES (30, 1, 'tiktok', 'tt_30', 'https://tiktok.com/30', 'maker', '2026-11-26T00:00:00Z', 50.0, '{"hook":"Test"}')
            """
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES (303, 1, 30, 'Ý tưởng cần rollback nếu lỗi', '{"formula":"hook-first"}', 'accepted')
            """
        )

    # Workspace 1 is `strict_footage` with 0 shots -> `run_plan_footage` raises ValueError and reopens suggestion #303 as `sent`
    # (`new` would make Telegram push the same card again on its next flush)
    save_plan_request_params(
        paths,
        -303,
        count=1,
        voice_lang="none",
        caption_lang="vi",
        suggestion_id=303,
        workspace_id=1,
    )
    with pytest.raises(ValueError):
        run_plan_footage(paths, -303)

    sug = query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = 303")
    assert sug is not None and sug["status"] == "sent"

    # Still actionable: listed as open on /trends.
    with TestClient(app) as client:
        res = client.get("/api/v1/suggestions?workspace_id=1")
    assert res.status_code == 200
    reopened = [x for x in res.json()["suggestions"] if int(x["id"]) == 303]
    assert reopened and reopened[0]["status"] == "sent"


def test_derive_voice_and_duration_enables_internal_tts_for_voiceover() -> None:
    from videocreator.config import Settings
    from videocreator.trends.suggestion_actions import _derive_voice_and_duration

    cfg = Settings()
    assert cfg.telegram.default_voice_lang == "none"
    assert cfg.telegram.default_caption_lang == "vi"
    assert cfg.voice.vi_provider == "edge"

    vlang, dur = _derive_voice_and_duration(
        cfg, {"audio_mode": "voiceover", "reference_duration_s": 30}
    )
    assert vlang == "vi"
    assert dur == 30.0

    for silent_mode in ("music_only", "asmr_original"):
        m_lang, _ = _derive_voice_and_duration(
            cfg, {"audio_mode": silent_mode, "reference_duration_s": 18}, has_music=True
        )
        assert m_lang == "none"
        fb_lang, _ = _derive_voice_and_duration(
            cfg, {"audio_mode": silent_mode, "reference_duration_s": 18}, has_music=False
        )
        assert fb_lang == "vi"
