"""Real SQLite + FastAPI TestClient tests for v2 `/api/v1/approvals/{id}/redo` (no mocks)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from support import seed
from support.ai import CleanFactChecker, IdenticalPlanWriter
from support.db import make_client
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.db import get_conn, query_all, query_one
from videocreator.catalog.offers import create_offer
from videocreator.paths import AppPaths
from videocreator.pipeline.replan import replan_video

pytestmark = pytest.mark.local


def _seed_variant_redo_scenario(
    data_dir: Path,
    *,
    ws_name: str,
    camp_name: str,
) -> tuple[FastAPI, TestClient, AppPaths, dict[str, Any], int, int, tuple[int, int, int]]:
    app, client = make_client(data_dir)
    paths = app.state.paths
    ws_id = seed.workspace(
        paths.db_file,
        name=ws_name,
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    shot_id = seed.footage_shot(paths, ws_id, has_product=0, duration_s=4.0)
    offer = create_offer(paths.db_file, ws_id, name="Bình giữ nhiệt", kind="own")
    camp = seed.campaign(
        paths.db_file,
        ws_id,
        name=camp_name,
        offer_id=offer["id"],
        daily_target=1,
        autonomy_level=2,
        hook_variants=3,
    )
    sid = seed.suggestion(
        paths.db_file,
        ws_id,
        text="Ý tưởng promo",
        content_kind="promo",
        offer_id=offer["id"],
        formula={"formula": "hook-demo", "angle": "review", "offer_id": offer["id"]},
    )
    iid = seed.content_item(
        paths.db_file,
        campaign_id=camp["id"],
        workspace_id=ws_id,
        kind="promo",
        stage="qa",
        suggestion_id=sid,
    )
    variants: list[int] = []
    for idx, score in enumerate((7.5, 9.1, 8.0), start=1):
        vid = seed.video(
            paths.db_file,
            workspace_id=ws_id,
            suggestion_id=sid,
            quality_score=score,
            qc_passed=False,
            plan={"title": f"Biến thể {idx}", "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}]},
        )
        variants.append(vid)
    return app, client, paths, camp, shot_id, iid, (variants[0], variants[1], variants[2])


def test_api_v1_approval_redo_succeeds_and_enforces_limit(tmp_path: Path) -> None:
    app, client = make_client(tmp_path / "data_redo_ok")
    paths = app.state.paths
    ws_id = seed.workspace(paths.db_file, name="Kênh Làm Lại V2", niche="Trang sức")
    assert ws_id != 1

    vid1 = seed.video(paths.db_file, workspace_id=ws_id, status="pending_approval", engine="ffmpeg")

    with client:
        # 1. Redo #1 on pending_approval ffmpeg video -> 200
        r1 = client.post(f"/api/v1/approvals/{vid1}/redo", json={})
        assert r1.status_code == 200, r1.text
        body1 = r1.json()
        assert body1["video_id"] == vid1
        vid2 = int(body1["new_video_id"])
        assert vid2 != vid1

        old_row = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vid1,))
        assert old_row is not None and old_row["status"] == "superseded"

        new_row2 = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid2,))
        assert new_row2 is not None
        assert new_row2["status"] == "planned"
        assert int(new_row2["workspace_id"]) == ws_id
        assert int(new_row2["supersedes_id"]) == vid1
        assert int(new_row2["redo_count"]) == 1

        replan_job2 = query_one(
            paths.db_file,
            "SELECT * FROM jobs WHERE kind = 'replan' AND ref_id = ?",
            (vid2,),
        )
        assert replan_job2 is not None

        audit2 = query_one(
            paths.db_file,
            "SELECT actor, action FROM audit_log WHERE object_type = 'video' AND object_id = ? AND action = 'video.redone'",
            (vid2,),
        )
        assert audit2 == {"actor": "api", "action": "video.redone"}

        # 2. Redo #2 on the new planned video (redo_count = 1 -> 2), then redo #3 -> 409
        r2 = client.post(f"/api/v1/approvals/{vid2}/redo", json={})
        assert r2.status_code == 200, r2.text
        vid3 = int(r2.json()["new_video_id"])
        new_row3 = query_one(paths.db_file, "SELECT redo_count, supersedes_id FROM videos WHERE id = ?", (vid3,))
        assert new_row3 is not None
        assert int(new_row3["redo_count"]) == 2
        assert int(new_row3["supersedes_id"]) == vid2

        r3 = client.post(f"/api/v1/approvals/{vid3}/redo", json={})
        assert r3.status_code == 409, r3.text
        assert "tối đa 2 lần" in r3.json()["detail"]


def test_api_v1_approval_redo_rejects_studio_approved_and_missing(tmp_path: Path) -> None:
    app, client = make_client(tmp_path / "data_redo_err")
    paths = app.state.paths
    ws_id = seed.workspace(paths.db_file, name="Kênh Lỗi Redo", niche="Gốm")

    vid_studio = seed.video(paths.db_file, workspace_id=ws_id, status="pending_approval", engine="studio")
    vid_approved = seed.video(paths.db_file, workspace_id=ws_id, status="approved", engine="ffmpeg")

    with client:
        # 3. Studio video -> 409, status untouched
        rs = client.post(f"/api/v1/approvals/{vid_studio}/redo", json={})
        assert rs.status_code == 409
        assert "Studio" in rs.json()["detail"]
        studio_row = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vid_studio,))
        assert studio_row is not None and studio_row["status"] == "pending_approval"

        # 4. Already approved video -> 409, no new video row
        before_cnt = len(query_all(paths.db_file, "SELECT id FROM videos"))
        ra = client.post(f"/api/v1/approvals/{vid_approved}/redo", json={})
        assert ra.status_code == 409
        assert "đã được xử lý" in ra.json()["detail"]
        assert len(query_all(paths.db_file, "SELECT id FROM videos")) == before_cnt

        # 5. Nonexistent video -> 404
        rn = client.post("/api/v1/approvals/999999/redo", json={})
        assert rn.status_code == 404


def test_api_v1_approval_redo_chosen_variant_follows_successor_on_conductor(
    tmp_path: Path,
) -> None:
    _app, client, paths, camp, _shot_id, iid, (vr1, vr2, vr3) = _seed_variant_redo_scenario(
        tmp_path / "data_redo_variant",
        ws_name="Kênh Redo Biến Thể API",
        camp_name="Camp API Redo",
    )

    t_now = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)
    tick1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick1["variants_resolved"] == 1
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": vr2,
        "stage": "ready",
    }

    with client:
        resp = client.post(f"/api/v1/approvals/{vr2}/redo", json={})
        assert resp.status_code == 200, resp.text
        new_vid = int(resp.json()["new_video_id"])
        assert new_vid != vr2

    tick2 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick2["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT chosen_video_id, video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": new_vid,
        "video_id": new_vid,
        "stage": "rendering",
    }

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET status = 'pending_approval', qc_json = '{\"passed\": true}', quality_score = 9.3 WHERE id = ?",
            (new_vid,),
        )
    tick3 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick3["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid,)) == {"stage": "ready"}
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vr1,)) == {"status": "superseded"}
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vr3,)) == {"status": "superseded"}


def test_api_v1_approval_redo_replan_failure_restores_chosen_variant_on_conductor(
    tmp_path: Path,
) -> None:
    _app, client, paths, camp, shot_id, iid, (_vr1, vr2, _vr3) = _seed_variant_redo_scenario(
        tmp_path / "data_redo_replan_fail",
        ws_name="Kênh Redo Thất Bại",
        camp_name="Camp Replan Fail",
    )

    t_now = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)
    tick1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick1["variants_resolved"] == 1
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": vr2,
        "stage": "ready",
    }

    with client:
        resp = client.post(f"/api/v1/approvals/{vr2}/redo", json={})
        assert resp.status_code == 200, resp.text
        new_id = int(resp.json()["new_video_id"])
        assert new_id != vr2

    tick2 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick2["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT chosen_video_id, video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": new_id,
        "video_id": new_id,
        "stage": "rendering",
    }

    msg = replan_video(
        paths,
        new_id,
        writer_provider=IdenticalPlanWriter(shot_id),
        checker_provider=CleanFactChecker(),
    )
    assert "Không thể làm lại" in msg

    tick3 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick3["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vr2,)) == {"status": "pending_approval"}
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (new_id,)) == {"status": "superseded"}
    assert query_one(paths.db_file, "SELECT chosen_video_id, video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": vr2,
        "video_id": vr2,
        "stage": "ready",
    }
    assert query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'render' AND ref_id = ?", (new_id,)) == []
