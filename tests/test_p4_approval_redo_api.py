"""Real SQLite + FastAPI TestClient tests for v2 `/api/v1/approvals/{id}/redo` (no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from _trend_helpers import PlanBatchWriterAdapter
from videocreator.app import create_app
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    VideoPlanItem,
)
from videocreator.pipeline.replan import replan_video
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _insert_video(
    db_file: Path,
    *,
    workspace_id: int,
    status: str = "pending_approval",
    engine: str = "ffmpeg",
    suggestion_id: int | None = None,
    quality_score: float | None = None,
    qc_passed: bool = True,
) -> int:
    plan = {"title": "Video test làm lại", "shots": []}
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, suggestion_id, engine, status, plan_json,
                    qc_json, preflight_json, captions_json, quality_score
                )
                VALUES (?, ?, ?, ?, ?, ?, '{}', '{}', ?)
                """,
                (
                    workspace_id,
                    suggestion_id,
                    engine,
                    status,
                    json.dumps(plan, ensure_ascii=False),
                    json.dumps({"passed": qc_passed}),
                    quality_score,
                ),
            ).lastrowid
            or 0
        )


def test_api_v1_approval_redo_succeeds_and_enforces_limit(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_redo_ok", start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Làm Lại V2", niche="Trang sức"))
    assert ws_id != 1

    vid1 = _insert_video(paths.db_file, workspace_id=ws_id, status="pending_approval", engine="ffmpeg")

    with TestClient(app) as client:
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
    app = create_app(data_dir=tmp_path / "data_redo_err", start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Lỗi Redo", niche="Gốm"))

    vid_studio = _insert_video(paths.db_file, workspace_id=ws_id, status="pending_approval", engine="studio")
    vid_approved = _insert_video(paths.db_file, workspace_id=ws_id, status="approved", engine="ffmpeg")

    with TestClient(app) as client:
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
    app = create_app(data_dir=tmp_path / "data_redo_variant", start_worker=False)
    paths = app.state.paths
    ws_id = int(
        create_workspace(
            paths.db_file,
            name="Kênh Redo Biến Thể API",
            niche="Gia dụng",
            content_policy="hybrid_remix",
        )
    )

    rel_path = "footage/hv_api.mp4"
    full_path = paths.media_dir / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(b"fake-mp4-header")
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_hv_api', ?, 4.0, 360, 640, 'ready')",
                (ws_id, rel_path),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh quay thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )

    offer = create_offer(paths.db_file, ws_id, name="Bình giữ nhiệt", kind="own")
    camp = create_campaign(paths.db_file, ws_id, name="Camp API Redo", offer_id=offer["id"], daily_target=1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET autonomy_level = 2, hook_variants = 3 WHERE id = ?",
            (camp["id"],),
        )
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, 'Ý tưởng promo', ?, 'accepted', 'promo', ?)",
                (ws_id, json.dumps({"formula": "hook-demo", "angle": "review", "offer_id": offer["id"]}), offer["id"]),
            ).lastrowid
            or 0
        )
        iid = int(
            conn.execute(
                "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id) VALUES (?, ?, 'promo', 'qa', ?)",
                (camp["id"], ws_id, sid),
            ).lastrowid
            or 0
        )

    vr1 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=7.5, qc_passed=False)
    vr2 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=9.1, qc_passed=False)
    vr3 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=8.0, qc_passed=False)
    for vid in (vr1, vr2, vr3):
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE videos SET plan_json = ? WHERE id = ?",
                (json.dumps({"title": f"Biến thể {vid}", "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}]}), vid),
            )

    t_now = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)
    tick1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick1["variants_resolved"] == 1
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": vr2,
        "stage": "ready",
    }

    with TestClient(app) as client:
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


class _IdenticalPlanWriter:
    """Writer stand-in that always proposes the exact same shot as the parent video."""

    def __init__(self, shot_id: int) -> None:
        self._shot_id = shot_id
        cap = PlatformCaption(text="Bình giữ nhiệt", hashtags=["#giadung"])
        self._adapter = PlanBatchWriterAdapter(
            [
                VideoPlanItem(
                    formula="hook-demo",
                    title="Kịch bản trùng lặp",
                    shots=[
                        PlannedShot(shot_id=self._shot_id, start_s=0.0, duration_s=1.5, text="Mở đầu"),
                        PlannedShot(shot_id=self._shot_id, start_s=1.5, duration_s=1.5, text="Cận cảnh"),
                    ],
                    captions=PlatformCaptions(facebook=cap, instagram=cap, threads=cap, tiktok=cap),
                )
            ]
        )

    def generate_json(self, prompt: str, schema: type) -> object:
        return self._adapter.generate_json(prompt, schema)


class _CleanChecker:
    def generate_json(self, prompt: str, schema: type[FactCheckResult]) -> FactCheckResult:
        return FactCheckResult(unverified_claims=[])


def test_api_v1_approval_redo_replan_failure_restores_chosen_variant_on_conductor(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_redo_replan_fail", start_worker=False)
    paths = app.state.paths
    ws_id = int(
        create_workspace(
            paths.db_file,
            name="Kênh Redo Thất Bại",
            niche="Gia dụng",
            content_policy="hybrid_remix",
        )
    )

    rel_path = "footage/hv_replan_fail.mp4"
    full_path = paths.media_dir / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(b"fake-mp4-header")
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_hv_fail', ?, 4.0, 360, 640, 'ready')",
                (ws_id, rel_path),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh quay thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )

    offer = create_offer(paths.db_file, ws_id, name="Bình giữ nhiệt", kind="own")
    camp = create_campaign(paths.db_file, ws_id, name="Camp Replan Fail", offer_id=offer["id"], daily_target=1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET autonomy_level = 2, hook_variants = 3 WHERE id = ?",
            (camp["id"],),
        )
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, 'Ý tưởng promo', ?, 'accepted', 'promo', ?)",
                (ws_id, json.dumps({"formula": "hook-demo", "angle": "review", "offer_id": offer["id"]}), offer["id"]),
            ).lastrowid
            or 0
        )
        iid = int(
            conn.execute(
                "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id) VALUES (?, ?, 'promo', 'qa', ?)",
                (camp["id"], ws_id, sid),
            ).lastrowid
            or 0
        )

    vr1 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=7.5, qc_passed=False)
    vr2 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=9.1, qc_passed=False)
    vr3 = _insert_video(paths.db_file, workspace_id=ws_id, suggestion_id=sid, quality_score=8.0, qc_passed=False)
    for vid in (vr1, vr2, vr3):
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE videos SET plan_json = ? WHERE id = ?",
                (json.dumps({"title": f"Biến thể {vid}", "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}]}), vid),
            )

    t_now = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)
    tick1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick1["variants_resolved"] == 1
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid,)) == {
        "chosen_video_id": vr2,
        "stage": "ready",
    }

    with TestClient(app) as client:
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
        writer_provider=_IdenticalPlanWriter(shot_id),
        checker_provider=_CleanChecker(),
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
