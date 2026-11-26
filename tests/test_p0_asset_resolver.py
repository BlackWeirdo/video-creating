"""Real SQLite + FastAPI + FakeMuseGatewayServer + FFmpeg tests for WP-0.4 Asset Resolver v1 (no mocks)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.pipeline.asset_resolver import (
    BeatPromptBatch,
    MAX_GENERATED_SCENES_PER_SUGGESTION,
    build_beat_prompts,
    plan_missing_beats,
    request_assets,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.products import add_product_image, create_product
from videocreator.trends.suggestion_formula import load_suggestion_formula
from videocreator.workspaces import create_workspace, get_workspace

pytestmark = pytest.mark.local


class _DeterministicBeatWriter:
    """In-process deterministic `AIProvider` verifying `BeatPromptBatch` & `channel_label`."""

    name = "local_beat_writer"
    route_kind = "local"

    def __init__(self) -> None:
        self.prompts_seen: list[str] = []

    def generate_json(self, prompt: str, schema: Any) -> Any:
        self.prompts_seen.append(prompt)
        assert schema is BeatPromptBatch
        return schema.model_validate(
            {
                "prompts": [
                    {
                        "beat_idx": idx,
                        "role": "hook" if idx == 0 else "closeup",
                        "prompt": (
                            f"Macro close-up scene #{idx + 1} showcasing specialty roasted coffee beans "
                            f"falling in slow motion, smooth push-in camera, warm golden studio rim light."
                        ),
                    }
                    for idx in range(MAX_GENERATED_SCENES_PER_SUGGESTION)
                ]
            }
        )


def _make_sample_product_png(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x0ea5e9:s=320x320:d=0.1",
            "-frames:v",
            "1",
            "-c:v",
            "png",
            str(dest),
        ]
    )
    return dest


def test_full_ai_empty_library_three_beats_generates_muse_shots_and_enqueues_plan(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.mode = "local_sidecar"
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        cfg.ai.routes.writer = []
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Xưởng Trà Ô Long Cao Sơn",
            slug="tra-olong-cao-son",
            content_policy="full_ai",
        )
        prod_id = create_product(
            paths.db_file,
            name="Trà Ô Long Thượng Hạng",
            material="Búp trà tươi rang củi",
            workspace_id=ws_id,
        )
        png_file = _make_sample_product_png(tmp_path / "prod_tea.png")
        add_product_image(
            paths,
            prod_id,
            temp_file=png_file,
            original_filename="tra_olong.png",
        )

        analysis_3_beats = {
            "hook": "Cận cảnh búp trà Ô Long bung nở trong ấm thủy tinh",
            "structure": [
                {"t": "0-2.5s", "duration_s": 5.0, "role": "hook", "what": "Rót nước sôi vào ấm trà"},
                {"t": "2.5-6s", "duration_s": 5.0, "role": "process", "what": "Lá trà xoay nhẹ tỏa hương"},
                {"t": "6-10s", "duration_s": 5.0, "role": "payoff", "what": "Rót chén trà vàng óng"},
            ],
            "cut_pace_s": 3.0,
            "music_mood": "Thư thái, sang trọng",
            "why_it_works": "Hình ảnh cận cảnh giàu cảm giác thật ngay 2 giây đầu",
            "analysis_mode": "video",
            "reference_duration_s": 12.0,
            "audio_mode": "music_only",
            "hook_layout": "clean_bottom",
            "energy_level": "calm",
        }

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO trend_items (
                    id, workspace_id, source, external_id, url, author,
                    caption, published_at, score, analysis_json, analysis_status
                )
                VALUES (11, ?, 'tiktok', 'tt_tea_1', 'https://tiktok.com/@tea/video/11', 'tea_master',
                        'Thưởng trà sáng sớm', '2026-11-26T00:00:00Z', 91.0, ?, 'done')
                """,
                (ws_id, json.dumps(analysis_3_beats, ensure_ascii=False)),
            )
            conn.execute(
                """
                INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
                VALUES (501, ?, 11, 'Đề xuất 3 cảnh pha Trà Ô Long Thượng Hạng',
                        '{"formula":"hook-process-payoff","recommended_shot_ids":[]}', 'new')
                """,
                (ws_id,),
            )

        with TestClient(app) as client:
            acc = client.post(
                "/api/v1/suggestions/501/accept",
                json={"workspace_id": ws_id, "count": 1, "auto_render": False},
            )
            assert acc.status_code == 200, acc.text
            acc_body = acc.json()
            assert acc_body["accepted"] is True
            assert acc_body["producing_assets"] is True
            assert acc_body["job_kind"] == "resolve_assets"

            # `plan` job must NOT be queued before Muse finishes generating the 3 missing scenes
            plan_jobs_before = query_all(
                paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -501"
            )
            assert plan_jobs_before == []

            reqs = query_all(
                paths.db_file,
                "SELECT * FROM asset_requests WHERE suggestion_id = 501 ORDER BY beat_idx ASC",
            )
            tasks = query_all(
                paths.db_file,
                "SELECT * FROM muse_tasks WHERE purpose = 'asset_resolver' AND ref_id = 501 ORDER BY id ASC",
            )
            assert len(reqs) == 3
            assert len(tasks) == 3
            assert [int(r["beat_idx"]) for r in reqs] == [0, 1, 2]
            assert all(r["status"] == "generating" for r in reqs)
            assert all(int(r["product_id"]) == prod_id for r in reqs)

            # Check `/api/v1/suggestions` summary & `/api/v1/suggestions/501/assets` while generating
            sugs_resp = client.get(f"/api/v1/suggestions?workspace_id={ws_id}")
            assert sugs_resp.status_code == 200
            sug_item = next(s for s in sugs_resp.json()["suggestions"] if s["id"] == 501)
            assert sug_item["asset_summary"] == {
                "total": 3,
                "ready": 0,
                "generating": 3,
                "rejected": 0,
                "failed": 0,
            }

            assets_before = client.get("/api/v1/suggestions/501/assets")
            assert assets_before.status_code == 200
            assert len(assets_before.json()["assets"]) == 3
            assert all(a["media_url"] is None for a in assets_before.json()["assets"])

            # Tick 1 submits all 3 tasks (resolving product image from `products.images_json` to data URL)
            tick_submit = run_muse_dispatcher_tick(paths)
            assert tick_submit["submitted_now"] == 3
            assert len(gw.state.submitted_payloads) == 3
            for sent in gw.state.submitted_payloads:
                assert sent.get("images") and sent["images"][0].startswith("data:image/png;base64,")

            # Tick 2 polls succeeded tasks, imports 3 real MP4 shots, marks requests ready, enqueues `plan`
            tick_import = run_muse_dispatcher_tick(paths)
            assert tick_import["completed_now"] == 3

            assets_after = client.get("/api/v1/suggestions/501/assets")
            assert assets_after.status_code == 200
            after_body = assets_after.json()
            assert after_body["summary"] == {
                "total": 3,
                "ready": 3,
                "generating": 0,
                "rejected": 0,
                "failed": 0,
            }
            shot_ids = [int(a["shot_id"]) for a in after_body["assets"]]
            assert len(set(shot_ids)) == 3
            assert all(
                isinstance(a["media_url"], str) and a["media_url"].startswith("/files/assets/muse_vid_")
                for a in after_body["assets"]
            )

            # Shot API exposes `source_kind == 'muse'` and stamps `has_product=True` + `product_ids`
            shots_resp = client.get(f"/api/v1/shots?workspace_id={ws_id}")
            assert shots_resp.status_code == 200
            shots_by_id = {int(s["id"]): s for s in shots_resp.json()["shots"]}
            for sid in shot_ids:
                assert shots_by_id[sid]["source_kind"] == "muse"
                assert shots_by_id[sid]["has_product"] is True
                assert shots_by_id[sid]["product_ids"] == [prod_id]

            # `plan` job is now enqueued with exact `recommended_shot_ids` in `plan_req_-501.json`
            plan_jobs_after = query_all(
                paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -501"
            )
            assert len(plan_jobs_after) == 1
            assert int(plan_jobs_after[0]["workspace_id"]) == ws_id

            plan_req_file = paths.work_dir / "plan_req_-501.json"
            assert plan_req_file.is_file()
            saved_req = json.loads(plan_req_file.read_text(encoding="utf-8"))[0]
            assert saved_req["formula"]["recommended_shot_ids"] == shot_ids


def test_build_beat_prompts_uses_writer_channel_label_and_caps_at_four_scenes(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data2", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Cà Phê Đặc Sản Đà Lạt",
        slug="ca-phe-da-lat",
        content_policy="hybrid_remix",
    )
    six_beats_analysis = {
        "hook": "Tiếng xay hạt cà phê rang mộc giòn tan",
        "look": {"lighting": "warm morning window light", "color_grade": "rich espresso"},
        "structure": [
            {"duration_s": 4.0, "role": "hook", "what": f"Nhịp thứ {i + 1}"}
            for i in range(6)
        ],
    }
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
            VALUES (22, ?, 'youtube', 'yt_22', 'https://youtube.com/shorts/22', '2026-11-26T00:00:00Z', ?, 'done')
            """,
            (ws_id, json.dumps(six_beats_analysis, ensure_ascii=False)),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES (601, ?, 22, '6 nhịp pha pour-over tại nhà', '{"formula":"six-beat"}', 'new')
            """,
            (ws_id,),
        )

    missing = plan_missing_beats(paths, 601)
    assert len(missing) == MAX_GENERATED_SCENES_PER_SUGGESTION == 4
    assert [m["beat_idx"] for m in missing] == [0, 1, 2, 3]

    ws = get_workspace(paths.db_file, ws_id)
    assert ws is not None
    sug_row = query_one(paths.db_file, "SELECT * FROM suggestions WHERE id = 601")
    assert sug_row is not None
    formula = load_suggestion_formula(paths.db_file, 601) or {}

    writer = _DeterministicBeatWriter()
    prompt_map = build_beat_prompts(
        paths,
        ws=ws,
        suggestion_row=sug_row,
        formula_obj=formula,
        missing_beats=missing,
        writer_provider=writer,
    )
    assert len(writer.prompts_seen) == 1
    assert "Cà Phê Đặc Sản Đà Lạt" in writer.prompts_seen[0]
    assert "warm morning window light" in writer.prompts_seen[0]
    assert set(prompt_map.keys()) == {0, 1, 2, 3}
    assert "specialty roasted coffee beans" in prompt_map[0]


def test_strict_footage_never_creates_requests_and_muse_disabled_falls_back_to_studio_backdrop(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data3", start_worker=False)
    paths = app.state.paths

    strict_ws_id = create_workspace(
        paths.db_file,
        name="Strict Craft WS",
        slug="strict-craft-ws",
        content_policy="strict_footage",
    )
    ai_ws_id = create_workspace(
        paths.db_file,
        name="Full AI Offline Muse WS",
        slug="full-ai-offline-ws",
        content_policy="full_ai",
    )

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
            VALUES
                (31, ?, 'tiktok', 'tt_31', 'https://tiktok.com/31', '2026-11-26T00:00:00Z', '{"hook":"Hook A","structure":[{"role":"hook","what":"Cảnh 1"}]}', 'done'),
                (32, ?, 'tiktok', 'tt_32', 'https://tiktok.com/32', '2026-11-26T00:00:00Z', '{"hook":"Hook B","structure":[{"role":"hook","what":"Cảnh 1"}]}', 'done')
            """,
            (strict_ws_id, ai_ws_id),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES
                (701, ?, 31, 'Đề xuất Strict không có footage', '{"formula":"hook-first"}', 'new'),
                (702, ?, 32, 'Đề xuất Full AI khi Muse tắt', '{"formula":"hook-first"}', 'new')
            """,
            (strict_ws_id, ai_ws_id),
        )

    with FakeMuseGatewayServer(tmp_path) as gw:
        # 1. Even when Muse Gateway is enabled and online, `strict_footage` NEVER creates asset_requests
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.base_url = gw.base_url
        save_settings(paths.config_file, cfg)

        with pytest.raises(PermissionError):
            request_assets(paths, 701)

        with TestClient(app) as client:
            strict_res = client.post(
                "/api/v1/suggestions/701/accept",
                json={"workspace_id": strict_ws_id},
            )
            assert strict_res.status_code == 400
            assert query_all(paths.db_file, "SELECT * FROM asset_requests WHERE suggestion_id = 701") == []
            assert query_all(paths.db_file, "SELECT * FROM muse_tasks WHERE ref_id = 701") == []

            # 2. When Muse Gateway is disabled, `full_ai` falls back to Studio Backdrop and queues `plan` directly
            cfg_off = load_settings(paths.config_file)
            cfg_off.muse_gateway.enabled = False
            save_settings(paths.config_file, cfg_off)

            off_res = client.post(
                "/api/v1/suggestions/702/accept",
                json={"workspace_id": ai_ws_id},
            )
            assert off_res.status_code == 200, off_res.text
            off_body = off_res.json()
            assert off_body["accepted"] is True
            assert off_body["producing_assets"] is False
            assert off_body["job_kind"] == "plan"
            assert query_all(paths.db_file, "SELECT * FROM asset_requests WHERE suggestion_id = 702") == []

            shots_res = client.get(f"/api/v1/shots?workspace_id={ai_ws_id}")
            assert shots_res.status_code == 200
            ws_shots = shots_res.json()["shots"]
            assert len(ws_shots) == 1
            assert ws_shots[0]["source_kind"] == "studio_backdrop"
