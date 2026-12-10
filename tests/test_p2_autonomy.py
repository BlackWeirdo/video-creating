"""Real SQLite + FastAPI TestClient tests for WP-2.6 Campaign Autonomy Level 2 (D20–D23, no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.approvals import try_autopilot_approve
from videocreator.campaigns.crud import (
    autonomy_eligibility,
    create_campaign,
    end_campaign,
    pause_campaign,
    update_campaign,
)
from videocreator.campaigns.digest import build_workspace_campaign_digest
from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.posting.accounts import upsert_account
from videocreator.workspaces import create_workspace, update_workspace

pytestmark = pytest.mark.local


def _seed_campaign_decided_video(
    db_file: Path,
    ws_id: int,
    camp_id: int,
    *,
    status: str = "approved",
) -> int:
    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Ý tưởng kiểm lịch sử', '{}', 'accepted', 'growth')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, ?, '{}')",
                (ws_id, sid, status),
            ).lastrowid
            or 0
        )
        conn.execute(
            "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id, video_id) VALUES (?, ?, 'growth', 'ready', ?, ?)",
            (camp_id, ws_id, sid, vid),
        )
        return vid


def _seed_pending_video(
    db_file: Path,
    ws_id: int,
    *,
    camp_id: int | None,
    shot_id: int,
    quality_score: float = 8.6,
    unsupported_claims: list[str] | None = None,
) -> int:
    plan_payload = json.dumps(
        {
            "title": "Video Kiểm Mức Tự Động",
            "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}],
        },
        ensure_ascii=False,
    )
    claims_json = json.dumps(unsupported_claims or [], ensure_ascii=False)
    with get_conn(db_file) as conn:
        sid: int | None = None
        if camp_id is not None:
            sid = int(
                conn.execute(
                    "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Ý tưởng campaign', '{}', 'accepted', 'growth')",
                    (ws_id,),
                ).lastrowid
                or 0
            )
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, suggestion_id, status, plan_json,
                    qc_json, preflight_json, quality_score, unsupported_claims_json
                )
                VALUES (?, ?, 'pending_approval', ?, '{"passed": true}', '{}', ?, ?)
                """,
                (ws_id, sid, plan_payload, quality_score, claims_json),
            ).lastrowid
            or 0
        )
        if camp_id is not None and sid is not None:
            conn.execute(
                "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id) VALUES (?, ?, 'growth', 'ready', ?)",
                (camp_id, ws_id, sid),
            )
        return vid


def test_autonomy_level_patch_eligibility_edit_audit_rejection_and_level_3_guard(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_elig", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Đủ 10 Video", niche="Gia dụng")
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch Kiểm Duyệt Sạch")
    cid = camp["id"]

    with TestClient(app) as client:
        # 1. Level 3 from level 1 -> 400; level 0 -> 400
        r_lvl3 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_lvl3.status_code == 400
        assert r_lvl3.json()["detail"] == "Chỉ nâng lên mức 3 từ mức 2."

        r_lvl0 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 0})
        assert r_lvl0.status_code == 400
        assert (
            r_lvl0.json()["detail"]
            == "Mức tự động (autonomy_level) chỉ nhận 1 (luôn chờ duyệt), 2 (tự duyệt khi đạt chuẩn) hoặc 3 (tự động hoàn toàn, chỉ nhận digest)."
        )

        # 2. Only 9 clean decided videos (plus 1 `superseded` ignored per D23) -> 400 with reason
        for idx in range(9):
            st = ("approved", "scheduled", "posted", "partially_posted")[idx % 4]
            _seed_campaign_decided_video(paths.db_file, ws_id, cid, status=st)
        _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="superseded")

        r_9 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 2})
        assert r_9.status_code == 400
        assert "9/10" in r_9.json()["detail"]

        # 3. 10th clean video -> PATCH autonomy_level=2 succeeds (200), downgrade back to 1 always succeeds
        _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="posted")
        elig_ok = autonomy_eligibility(paths.db_file, cid)
        assert elig_ok["eligible"] is True
        assert elig_ok["clean"] == 10

        r_10 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 2})
        assert r_10.status_code == 200
        assert r_10.json()["campaign"]["autonomy_level"] == 2
        assert r_10.json()["campaign"]["autonomy_eligibility"]["eligible"] is True

        r_down = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 1})
        assert r_down.status_code == 200
        assert r_down.json()["campaign"]["autonomy_level"] == 1

        # 4. A `video.plan_updated` audit on one of the latest 10 videos -> 400
        v_edited = _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="approved")
        with get_conn(paths.db_file) as conn:
            record_audit(
                conn,
                actor="ui",
                action="video.plan_updated",
                object_type="video",
                object_id=v_edited,
                detail="Edited hook line",
            )
        r_edited = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 2})
        assert r_edited.status_code == 400
        assert "chỉnh sửa" in r_edited.json()["detail"]

        # Push the edited video out of the 10-video window with 10 clean videos, then add 1 `rejected` video -> 400
        for _ in range(10):
            _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="posted")
        assert autonomy_eligibility(paths.db_file, cid)["eligible"] is True

        _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="rejected")
        r_rej = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 2})
        assert r_rej.status_code == 400
        assert "từ chối" in r_rej.json()["detail"]


def test_level_2_gates_daily_post_cap_digest_and_level_1_blocks_workspace_autopilot(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_autopilot", start_worker=False)
    paths = app.state.paths

    # Workspace has `approval_mode='autopilot'` (so non-campaign videos auto-approve, while level-1 campaign videos MUST NOT!)
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Tự Động Có Kiểm Soát",
        niche="Đồ bếp",
        content_policy="hybrid_remix",
    )
    update_workspace(paths.db_file, ws_id, approval_mode="autopilot")
    update_channel_profile(
        paths.db_file, ws_id, {"daily_post_cap": 2}, actor="test"
    )
    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_auto_1",
        name="FB Auto",
        access_token="tok_auto",
        workspace_id=ws_id,
    )

    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_auto', 'footage/a.mp4', 4.0, 360, 640, 'ready')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh bếp thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )

    camp_lvl1 = create_campaign(paths.db_file, ws_id, name="Campaign Mức 1")
    camp_lvl2 = create_campaign(paths.db_file, ws_id, name="Campaign Mức 2")
    for _ in range(10):
        _seed_campaign_decided_video(paths.db_file, ws_id, camp_lvl2["id"], status="posted")
    update_campaign(paths.db_file, camp_lvl2["id"], {"autonomy_level": 2}, actor="test")

    t_now = datetime(2026, 11, 27, 3, 0, tzinfo=timezone.utc)

    # 1. Level-1 campaign in `approval_mode='autopilot'` workspace -> MUST NOT auto-approve!
    v_camp1 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_lvl1["id"], shot_id=shot_id, quality_score=9.2
    )
    assert try_autopilot_approve(paths, v_camp1, now_dt=t_now) is False
    r_camp1 = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v_camp1,))
    assert r_camp1 is not None and r_camp1["status"] == "pending_approval"

    # Non-campaign video in the SAME `approval_mode='autopilot'` workspace -> auto-approves as usual (`by='autopilot'`)!
    v_non_camp = _seed_pending_video(
        paths.db_file, ws_id, camp_id=None, shot_id=shot_id, quality_score=9.0
    )
    assert try_autopilot_approve(paths, v_non_camp, now_dt=t_now) is True
    r_non_camp = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v_non_camp,))
    assert r_non_camp is not None
    assert r_non_camp["status"] == "scheduled"
    assert r_non_camp["approved_by"] == "autopilot"

    # 2. Level-2 campaign: switch workspace to `approval_mode='single'` to prove campaign level 2 still wins (D21)!
    update_workspace(paths.db_file, ws_id, approval_mode="single")

    # 2a. Video with `hard_gates` (`unverified_claims`) -> stays `pending_approval`
    v_hard_gate = _seed_pending_video(
        paths.db_file,
        ws_id,
        camp_id=camp_lvl2["id"],
        shot_id=shot_id,
        quality_score=9.1,
        unsupported_claims=["Cam kết khỏi 100%"],
    )
    assert try_autopilot_approve(paths, v_hard_gate, now_dt=t_now) is False
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_hard_gate,))["status"] == "pending_approval"  # type: ignore[index]

    # 2b. Video with `quality_score < 8.0` -> stays `pending_approval`
    v_low_score = _seed_pending_video(
        paths.db_file,
        ws_id,
        camp_id=camp_lvl2["id"],
        shot_id=shot_id,
        quality_score=7.5,
    )
    assert try_autopilot_approve(paths, v_low_score, now_dt=t_now) is False
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_low_score,))["status"] == "pending_approval"  # type: ignore[index]

    # 2c. Two clean videos (`quality_score >= 8.0`) -> both `scheduled` with `approved_by == 'campaign_autopilot'` (`daily_post_cap = 2`)
    v_ok_1 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_lvl2["id"], shot_id=shot_id, quality_score=8.5
    )
    v_ok_2 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_lvl2["id"], shot_id=shot_id, quality_score=8.8
    )
    assert try_autopilot_approve(paths, v_ok_1, now_dt=t_now) is True
    assert try_autopilot_approve(paths, v_ok_2, now_dt=t_now) is True

    for vid in (v_ok_1, v_ok_2):
        row = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (vid,))
        assert row is not None
        assert row["status"] == "scheduled"
        assert row["approved_by"] == "campaign_autopilot"

    # 2d. Third clean video on the SAME day -> held at `pending_approval` because `daily_post_cap == 2`!
    v_cap_held = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_lvl2["id"], shot_id=shot_id, quality_score=9.4
    )
    assert try_autopilot_approve(paths, v_cap_held, now_dt=t_now) is False
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_cap_held,))["status"] == "pending_approval"  # type: ignore[index]

    # Verify Telegram digest includes `"Tự duyệt hôm nay: 2/2"`
    digest = build_workspace_campaign_digest(paths, ws_id, now_dt=t_now)
    assert digest is not None
    digest_text, _ = digest
    assert "Tự duyệt hôm nay: 2/2" in digest_text


def test_concurrent_level_2_approvals_never_exceed_daily_post_cap(
    tmp_path: Path,
) -> None:
    import threading

    app = create_app(data_dir=tmp_path / "data_concurrent_cap", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Đua Luồng Tự Duyệt",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    update_channel_profile(
        paths.db_file, ws_id, {"daily_post_cap": 1}, actor="test"
    )
    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_conc_1",
        name="FB Concurrent",
        access_token="tok_conc",
        workspace_id=ws_id,
    )

    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_conc', 'footage/conc.mp4', 4.0, 360, 640, 'ready')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )

    camp = create_campaign(paths.db_file, ws_id, name="Campaign Mức 2 Trần 1")
    for _ in range(10):
        _seed_campaign_decided_video(paths.db_file, ws_id, camp["id"], status="posted")
    update_campaign(paths.db_file, camp["id"], {"autonomy_level": 2}, actor="test")

    for day_idx in range(5):
        round_dt = datetime(2026, 11, 20 + day_idx, 3, 0, tzinfo=timezone.utc)
        v1 = _seed_pending_video(
            paths.db_file, ws_id, camp_id=camp["id"], shot_id=shot_id, quality_score=8.9
        )
        v2 = _seed_pending_video(
            paths.db_file, ws_id, camp_id=camp["id"], shot_id=shot_id, quality_score=8.9
        )

        barrier = threading.Barrier(2)
        results: dict[int, bool] = {}
        errors: list[BaseException] = []

        def _worker(vid: int) -> None:
            try:
                barrier.wait(timeout=10.0)
                results[vid] = try_autopilot_approve(paths, vid, now_dt=round_dt)
            except BaseException as exc:
                errors.append(exc)

        t1 = threading.Thread(target=_worker, args=(v1,))
        t2 = threading.Thread(target=_worker, args=(v2,))
        t1.start()
        t2.start()
        t1.join(timeout=15.0)
        t2.join(timeout=15.0)

        assert errors == []
        assert sorted(results.values()) == [False, True]

        r1 = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v1,))
        r2 = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v2,))
        assert r1 is not None and r2 is not None
        rows = [r1, r2]
        approved_rows = [r for r in rows if r["approved_by"] == "campaign_autopilot"]
        waiting_rows = [r for r in rows if r["status"] == "pending_approval"]
        assert len(approved_rows) == 1
        assert approved_rows[0]["status"] == "scheduled"
        assert len(waiting_rows) == 1
        assert waiting_rows[0]["approved_by"] is None


def test_level_2_autopilot_holds_videos_while_campaign_is_paused_or_ended(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_pause", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Tạm Dừng Tự Duyệt",
        niche="Đồ bếp",
        content_policy="hybrid_remix",
    )
    update_workspace(paths.db_file, ws_id, approval_mode="autopilot")
    update_channel_profile(
        paths.db_file, ws_id, {"daily_post_cap": 5}, actor="test"
    )
    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_pause_1",
        name="FB Pause",
        access_token="tok_pause",
        workspace_id=ws_id,
    )

    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_pause', 'footage/pause.mp4', 4.0, 360, 640, 'ready')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )

    camp = create_campaign(paths.db_file, ws_id, name="Campaign Mức 2 Tạm Dừng")
    cid = int(camp["id"])
    for _ in range(10):
        _seed_campaign_decided_video(paths.db_file, ws_id, cid, status="posted")
    update_campaign(paths.db_file, cid, {"autonomy_level": 2}, actor="test")

    t_now = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)

    # 1. Paused campaign holds video at pending_approval even when workspace approval_mode='autopilot'
    pause_campaign(paths.db_file, cid)
    v1 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=cid, shot_id=shot_id, quality_score=9.0
    )
    assert try_autopilot_approve(paths, v1, now_dt=t_now) is False
    r1 = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v1,))
    assert r1 is not None
    assert r1["status"] == "pending_approval"
    assert r1["approved_by"] is None
    assert query_all(paths.db_file, "SELECT id FROM posts WHERE video_id = ?", (v1,)) == []

    # 2. Resuming campaign to active allows try_autopilot_approve to approve and schedule v1
    update_campaign(paths.db_file, cid, {"status": "active"})
    assert try_autopilot_approve(paths, v1, now_dt=t_now) is True
    r1_active = query_one(
        paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v1,)
    )
    assert r1_active is not None
    assert r1_active["status"] == "scheduled"
    assert r1_active["approved_by"] == "campaign_autopilot"
    assert len(query_all(paths.db_file, "SELECT id FROM posts WHERE video_id = ?", (v1,))) >= 1

    # 3. Ended campaign also holds video at pending_approval with 0 posts
    end_campaign(paths.db_file, cid)
    v2 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=cid, shot_id=shot_id, quality_score=9.0
    )
    assert try_autopilot_approve(paths, v2, now_dt=t_now) is False
    r2 = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v2,))
    assert r2 is not None
    assert r2["status"] == "pending_approval"
    assert r2["approved_by"] is None
    assert query_all(paths.db_file, "SELECT id FROM posts WHERE video_id = ?", (v2,)) == []


