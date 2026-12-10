"""Real SQLite + FastAPI tests for L8: resuming planning when re-accepting a suggestion whose old Muse requests already terminated (no mocks)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.pipeline.assets.requests import run_resolve_assets_job
from videocreator.trends.suggestion_formula import load_suggestion_formula
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLE_CLIP = Path(__file__).parent / "samples" / "clip2_6s.mp4"


def _setup_hybrid_suggestion(
    tmp_path: Path,
    name: str,
    *,
    suggestion_id: int = 420,
    suggestion_status: str = "accepted",
    formula: dict[str, Any] | None = None,
) -> tuple[Any, int]:
    app = create_app(data_dir=tmp_path / name, start_worker=False)
    paths = app.state.paths

    cfg = load_settings(paths.config_file)
    cfg.muse_gateway.enabled = False
    save_settings(paths.config_file, cfg)

    ws_id = int(
        create_workspace(
            paths.db_file,
            name="Phụ Kiện & Quà Tặng",
            slug=f"hybrid-{name.replace('_', '-')}",
            content_policy="hybrid_remix",
        )
    )
    eff_formula = formula if formula is not None else {
        "formula": "Welcome hook + mẹo 30s",
        "content_kind": "growth",
        "recommended_shot_ids": [],
        "beats": [
            {
                "role": "cta",
                "duration_s": 4.0,
                "visual_source": "presenter",
                "description": "MC cười nhìn camera",
                "shot_id": None,
            }
        ],
    }

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (
                id, workspace_id, source, external_id, url, author,
                caption, published_at, score, analysis_json, analysis_status
            )
            VALUES (1, ?, 'tiktok', 'tt_l8_1', 'https://tiktok.com/@shop/video/1', 'shop',
                    'Mẹo phối phụ kiện', '2026-12-02T00:00:00Z', 10.0, '{"analysis_mode":"video"}', 'done')
            """,
            (ws_id,),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES (?, ?, 1, 'Gợi ý test nhận lại', ?, ?)
            """,
            (suggestion_id, ws_id, json.dumps(eff_formula, ensure_ascii=False), suggestion_status),
        )
    return app, ws_id


def _create_real_muse_shot(paths: Any, ws_id: int, *, rel_path: str = "assets/muse_ready.mp4") -> int:
    abs_path = paths.media_dir / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP, abs_path)
    with get_conn(paths.db_file) as conn:
        a_cur = conn.execute(
            "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (?, 'broll', ?, 5.0, '{\"source\":\"muse\"}')",
            (ws_id, rel_path),
        )
        aid = int(a_cur.lastrowid or 0)
        s_cur = conn.execute(
            """
            INSERT INTO shots (footage_id, asset_id, idx, start_s, end_s, description, tags_json, has_product, product_ids_json, quality)
            VALUES (NULL, ?, 0, 0.0, 5.0, 'Cảnh Muse đã xong', '["muse_video"]', 1, '[1]', 4)
            """,
            (aid,),
        )
        return int(s_cur.lastrowid or 0)


def test_reaccept_with_failed_asset_and_failed_plan_enqueues_new_plan(tmp_path: Path) -> None:
    app, ws_id = _setup_hybrid_suggestion(tmp_path, "case_42", suggestion_id=420)
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, status, attempts, error)
            VALUES (?, 420, 0, 'cta', 'Presenter scene', 'failed', 1, 'Region blocked')
            """,
            (ws_id,),
        )
        old_jid = int(
            conn.execute(
                """
                INSERT INTO jobs (kind, ref_id, status, workspace_id, lane, error)
                VALUES ('plan', -420, 'failed', ?, 'io', 'Prior failed plan')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )

    msg = run_resolve_assets_job(paths, 420)

    plan_jobs = query_all(
        paths.db_file,
        "SELECT id, status, ref_id FROM jobs WHERE kind = 'plan' AND ref_id = -420 ORDER BY id ASC",
    )
    assert len(plan_jobs) == 2
    assert plan_jobs[0]["id"] == old_jid
    assert plan_jobs[0]["status"] == "failed"
    new_jid = int(plan_jobs[1]["id"])
    assert new_jid != old_jid
    assert plan_jobs[1]["status"] == "queued"
    assert f"đã xếp tác vụ lập kịch bản #{new_jid}" in msg


def test_reaccept_with_ready_and_failed_assets_merges_ready_shot_into_formula_and_enqueues_plan(
    tmp_path: Path,
) -> None:
    app, ws_id = _setup_hybrid_suggestion(
        tmp_path,
        "case_38",
        suggestion_id=438,
        formula={
            "formula": "Promo 2 cảnh",
            "content_kind": "promo",
            "recommended_shot_ids": [],
            "beats": [
                {"role": "product_motion", "duration_s": 4.0, "visual_source": "product_motion", "shot_id": None},
                {"role": "cta", "duration_s": 4.0, "visual_source": "presenter", "shot_id": None},
            ],
        },
    )
    paths = app.state.paths
    ready_shot_id = _create_real_muse_shot(paths, ws_id)

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, shot_id, status, attempts)
            VALUES
              (?, 438, 0, 'product_motion', 'Product closeup', ?, 'ready', 1),
              (?, 438, 1, 'cta', 'Presenter CTA', NULL, 'failed', 1)
            """,
            (ws_id, ready_shot_id, ws_id),
        )
        old_jid = int(
            conn.execute(
                "INSERT INTO jobs (kind, ref_id, status, workspace_id, lane, error) VALUES ('plan', -438, 'failed', ?, 'io', 'Prior failed')",
                (ws_id,),
            ).lastrowid
            or 0
        )

    msg = run_resolve_assets_job(paths, 438)

    plan_jobs = query_all(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = -438 ORDER BY id ASC",
    )
    assert len(plan_jobs) == 2
    assert int(plan_jobs[1]["id"]) != old_jid
    assert plan_jobs[1]["status"] == "queued"
    assert f"đã xếp tác vụ lập kịch bản #{plan_jobs[1]['id']}" in msg

    updated_formula = load_suggestion_formula(paths.db_file, 438)
    assert updated_formula is not None
    mapped_shot_ids = [int(entry["shot_id"]) for entry in updated_formula.get("beat_shot_map") or []]
    assert ready_shot_id in mapped_shot_ids


def test_reaccept_waits_when_any_asset_request_still_generating(tmp_path: Path) -> None:
    app, ws_id = _setup_hybrid_suggestion(tmp_path, "generating", suggestion_id=450)
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, status, attempts)
            VALUES (?, 450, 0, 'cta', 'Still running', 'generating', 1)
            """,
            (ws_id,),
        )

    msg = run_resolve_assets_job(paths, 450)
    assert msg.startswith("Đã xếp ") and "cảnh Muse" in msg
    assert query_all(paths.db_file, "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = -450") == []


def test_reaccept_does_not_duplicate_existing_queued_plan_job(tmp_path: Path) -> None:
    app, ws_id = _setup_hybrid_suggestion(tmp_path, "dup_queued", suggestion_id=460)
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, status, attempts)
            VALUES (?, 460, 0, 'cta', 'Done/failed scene', 'failed', 1)
            """,
            (ws_id,),
        )
        existing_jid = int(
            conn.execute(
                "INSERT INTO jobs (kind, ref_id, status, workspace_id, lane) VALUES ('plan', -460, 'queued', ?, 'io')",
                (ws_id,),
            ).lastrowid
            or 0
        )

    msg1 = run_resolve_assets_job(paths, 460)
    msg2 = run_resolve_assets_job(paths, 460)
    plan_jobs = query_all(paths.db_file, "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = -460")
    assert len(plan_jobs) == 1
    assert int(plan_jobs[0]["id"]) == existing_jid
    assert f"#{existing_jid}" in msg1 and f"#{existing_jid}" in msg2


def test_reaccept_does_not_enqueue_new_plan_when_done_plan_already_exists(tmp_path: Path) -> None:
    app, ws_id = _setup_hybrid_suggestion(tmp_path, "already_done", suggestion_id=470)
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, status, attempts)
            VALUES (?, 470, 0, 'cta', 'Terminal scene', 'failed', 1)
            """,
            (ws_id,),
        )
        done_jid = int(
            conn.execute(
                "INSERT INTO jobs (kind, ref_id, status, workspace_id, lane) VALUES ('plan', -470, 'done', ?, 'io')",
                (ws_id,),
            ).lastrowid
            or 0
        )

    msg = run_resolve_assets_job(paths, 470)
    plan_jobs = query_all(paths.db_file, "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = -470")
    assert len(plan_jobs) == 1
    assert int(plan_jobs[0]["id"]) == done_jid
    assert plan_jobs[0]["status"] == "done"
    assert f"#{done_jid}" in msg


def test_http_accept_reaccepted_suggestion_flow_creates_new_plan_job(tmp_path: Path) -> None:
    # With muse_gateway.enabled=False (per test constraint: do not start a fake gateway just to force asset_resolver branch),
    # accept_suggestion takes its fallback canvas shot path directly to `plan` when no live sidecar is running;
    # we assert HTTP accept succeeds and then verify run_resolve_assets_job against the same suggestion/asset state.
    app, ws_id = _setup_hybrid_suggestion(
        tmp_path,
        "http_reaccept",
        suggestion_id=480,
        suggestion_status="sent",
    )
    paths = app.state.paths

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, status, attempts, error)
            VALUES (?, 480, 0, 'cta', 'Presenter scene', 'failed', 1, 'Region blocked')
            """,
            (ws_id,),
        )
        old_jid = int(
            conn.execute(
                "INSERT INTO jobs (kind, ref_id, status, workspace_id, lane, error) VALUES ('plan', -480, 'failed', ?, 'io', 'Prior failed')",
                (ws_id,),
            ).lastrowid
            or 0
        )

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/suggestions/480/accept",
            json={"workspace_id": ws_id, "count": 1, "auto_render": False},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["accepted"] is True

    if body["job_kind"] == "resolve_assets":
        msg = run_resolve_assets_job(paths, 480)
        plan_jobs = query_all(paths.db_file, "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = -480 ORDER BY id ASC")
        assert len(plan_jobs) == 2
        assert int(plan_jobs[1]["id"]) != old_jid
        assert plan_jobs[1]["status"] == "queued"
        assert f"đã xếp tác vụ lập kịch bản #{plan_jobs[1]['id']}" in msg
    else:
        assert body["job_kind"] == "plan"
        assert int(body["job_id"]) != old_jid
        sug = query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = 480")
        assert sug is not None and sug["status"] == "accepted"
