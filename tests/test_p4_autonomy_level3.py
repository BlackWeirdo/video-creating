"""Real SQLite + FastAPI TestClient tests for WP-4.1 Campaign Autonomy Level 3 (D1–D4, no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.approvals import (
    approval_notify_hold_reason,
    split_held_videos,
    try_autopilot_approve,
)
from videocreator.campaigns.crud import (
    autonomy_level3_eligibility,
    create_campaign,
    update_campaign,
)
from videocreator.campaigns.digest import build_workspace_campaign_digest
from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, query_one
from videocreator.posting.accounts import upsert_account
from videocreator.posting.publish_outcomes import should_send_posted_alert
from videocreator.tg.bot_handlers import held_pending_text
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_decided_video(
    db_file: Path,
    ws_id: int,
    camp_id: int,
    *,
    status: str = "posted",
    approved_by: str | None = None,
    approved_at: str | None = None,
) -> int:
    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Ý tưởng kiểm mức 3', '{}', 'accepted', 'growth')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, approved_by, approved_at) VALUES (?, ?, ?, '{}', ?, ?)",
                (ws_id, sid, status, approved_by, approved_at),
            ).lastrowid
            or 0
        )
        conn.execute(
            "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id, video_id) VALUES (?, ?, 'growth', 'posted', ?, ?)",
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
            "title": "Video Mức 3",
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
                    "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Ý tưởng mức 3', '{}', 'accepted', 'growth')",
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


def test_level3_eligibility_upgrade_guards_and_downgrade(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_l3_elig", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Mức 3", niche="Gia dụng")
    camp = create_campaign(paths.db_file, ws_id, name="Chiến dịch L3")
    cid = camp["id"]

    with TestClient(app) as client:
        # 1. Cannot jump directly from level 1 to level 3
        r_jump = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_jump.status_code == 400
        assert r_jump.json()["detail"] == "Chỉ nâng lên mức 3 từ mức 2."

        # Seed 10 clean decided videos so level 2 can be enabled
        for _ in range(10):
            _seed_decided_video(paths.db_file, ws_id, cid, status="posted")

        t_l2 = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)
        update_campaign(paths.db_file, cid, {"autonomy_level": 2}, actor="test", now_dt=t_l2)
        c_l2 = query_one(paths.db_file, "SELECT autonomy_changed_at FROM campaigns WHERE id = ?", (cid,))
        assert c_l2 is not None
        assert c_l2["autonomy_changed_at"] == "2026-11-01T08:00:00Z"

        # 2. Only 13 days at level 2 (even with 10 auto-approved videos) -> blocked
        approved_iso = "2026-11-10T08:00:00Z"
        auto_vids: list[int] = []
        for _ in range(10):
            auto_vids.append(
                _seed_decided_video(
                    paths.db_file,
                    ws_id,
                    cid,
                    status="posted",
                    approved_by="campaign_autopilot",
                    approved_at=approved_iso,
                )
            )
        elig_13d = autonomy_level3_eligibility(
            paths.db_file, cid, now_dt=t_l2 + timedelta(days=13)
        )
        assert elig_13d["eligible"] is False
        assert elig_13d["days_at_level2"] == 13
        assert "13/14 ngày" in elig_13d["reason"]

        with pytest.raises(ValueError, match="13/14 ngày"):
            update_campaign(
                paths.db_file,
                cid,
                {"autonomy_level": 3},
                actor="test",
                now_dt=t_l2 + timedelta(days=13),
            )

        # Also test HTTP 400 when < 14 days (current time in app is real now, but we can set autonomy_changed_at = 13 days ago)
        thirteen_days_ago = (datetime.now(timezone.utc) - timedelta(days=13)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE campaigns SET autonomy_changed_at = ? WHERE id = ?",
                (thirteen_days_ago, cid),
            )
        r_13d = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_13d.status_code == 400
        assert "14 ngày" in r_13d.json()["detail"]

        # 3. 14+ days, but one auto-approved video has `posts.status = 'failed'` -> 400
        fourteen_days_ago = (datetime.now(timezone.utc) - timedelta(days=15)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        recent_ok_iso = (datetime.now(timezone.utc) - timedelta(days=5)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        acc_id = upsert_account(
            paths,
            platform="facebook",
            external_id="fb_l3_fail",
            name="FB L3",
            access_token="tok_l3_fail",
            workspace_id=ws_id,
        )
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE campaigns SET autonomy_changed_at = ? WHERE id = ?",
                (fourteen_days_ago, cid),
            )
            conn.execute(
                "UPDATE videos SET approved_at = ? WHERE approved_by = 'campaign_autopilot'",
                (recent_ok_iso,),
            )
            failed_post_id = int(
                conn.execute(
                    "INSERT INTO posts (video_id, account_id, scheduled_at, status) VALUES (?, ?, ?, 'failed')",
                    (auto_vids[0], acc_id, recent_ok_iso),
                ).lastrowid
                or 0
            )

        r_fail_post = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_fail_post.status_code == 400
        assert "lỗi đăng bài" in r_fail_post.json()["detail"]

        # Remove failed post, remove 1 auto-approved video so only 9 remain -> 400
        with get_conn(paths.db_file) as conn:
            conn.execute("DELETE FROM posts WHERE id = ?", (failed_post_id,))
            conn.execute(
                "UPDATE videos SET approved_by = 'ui' WHERE id = ?",
                (auto_vids[-1],),
            )
        r_9 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_9.status_code == 400
        assert "9/10" in r_9.json()["detail"]

        # Restore 10th auto-approved video -> PATCH autonomy_level=3 succeeds (200) and updates autonomy_changed_at
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE videos SET approved_by = 'campaign_autopilot' WHERE id = ?",
                (auto_vids[-1],),
            )
        r_ok = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 3})
        assert r_ok.status_code == 200
        camp_l3 = r_ok.json()["campaign"]
        assert camp_l3["autonomy_level"] == 3
        assert camp_l3["autonomy_changed_at"] != fourteen_days_ago
        assert camp_l3["hook_variants"] == 1

        # 4. Downgrade 3 -> 2 and 2 -> 1 always succeed
        r_down2 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 2})
        assert r_down2.status_code == 200
        assert r_down2.json()["campaign"]["autonomy_level"] == 2

        r_down1 = client.patch(f"/api/v1/campaigns/{cid}", json={"autonomy_level": 1})
        assert r_down1.status_code == 200
        assert r_down1.json()["campaign"]["autonomy_level"] == 1


def test_level3_autopilot_quiet_mode_and_digest(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_l3_run", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Tự Động Mức 3",
        niche="Công nghệ",
        content_policy="hybrid_remix",
    )
    update_channel_profile(paths.db_file, ws_id, {"daily_post_cap": 1}, actor="test")
    acc_id = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_l3_run",
        name="FB L3 Run",
        access_token="tok_l3",
        workspace_id=ws_id,
    )

    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_l3', 'footage/l3.mp4', 4.0, 360, 640, 'ready')",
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

    camp_l2 = create_campaign(paths.db_file, ws_id, name="Campaign Mức 2")
    camp_l3 = create_campaign(paths.db_file, ws_id, name="Campaign Mức 3")
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE campaigns SET autonomy_level = 2 WHERE id = ?", (camp_l2["id"],))
        conn.execute("UPDATE campaigns SET autonomy_level = 3 WHERE id = ?", (camp_l3["id"],))

    t_now = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)

    # Video with hard gate -> stays pending_approval (D2: never auto-rejected)
    v_gate = _seed_pending_video(
        paths.db_file,
        ws_id,
        camp_id=camp_l3["id"],
        shot_id=shot_id,
        quality_score=9.2,
        unsupported_claims=["Cam kết 100%"],
    )
    assert try_autopilot_approve(paths, v_gate, now_dt=t_now) is False
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_gate,))["status"] == "pending_approval"  # type: ignore[index]

    # Clean video -> auto-approved with daily_post_cap = 1
    v_ok = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_l3["id"], shot_id=shot_id, quality_score=8.7
    )
    assert try_autopilot_approve(paths, v_ok, now_dt=t_now) is True
    row_ok = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v_ok,))
    assert row_ok is not None
    assert row_ok["status"] == "scheduled"
    assert row_ok["approved_by"] == "campaign_autopilot"

    # Second clean video hits daily_post_cap = 1 -> stays pending_approval
    v_cap = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_l3["id"], shot_id=shot_id, quality_score=9.0
    )
    assert try_autopilot_approve(paths, v_cap, now_dt=t_now) is False
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_cap,))["status"] == "pending_approval"  # type: ignore[index]

    # Quiet mode notification checks (without invoking _prepare_approval_payload/FFmpeg)
    v_l2 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_l2["id"], shot_id=shot_id, quality_score=8.5
    )
    v_non = _seed_pending_video(
        paths.db_file, ws_id, camp_id=None, shot_id=shot_id, quality_score=8.5
    )
    assert approval_notify_hold_reason(paths.db_file, v_gate) == "level3_quiet"
    assert approval_notify_hold_reason(paths.db_file, v_l2) is None
    assert approval_notify_hold_reason(paths.db_file, v_non) is None

    assert should_send_posted_alert(paths.db_file, v_ok, "posted") is False
    assert should_send_posted_alert(paths.db_file, v_ok, "needs_user_action") is True
    assert should_send_posted_alert(paths.db_file, v_l2, "posted") is True
    assert should_send_posted_alert(paths.db_file, v_non, "posted") is True

    # Mark one post of v_ok as posted today and verify digest includes all 3 level-3 lines
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE posts SET status = 'posted', posted_at = ? WHERE video_id = ? AND account_id = ?",
            ("2026-11-28T02:00:00Z", v_ok, acc_id),
        )
    digest = build_workspace_campaign_digest(paths, ws_id, now_dt=t_now)
    assert digest is not None
    digest_text, _ = digest
    assert "Tự duyệt hôm nay: 1/1" in digest_text
    assert "Đã đăng hôm nay: 1" in digest_text
    assert "Không đạt cổng, chờ bạn xem: 2" in digest_text


def test_split_held_videos_and_held_pending_text(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_split_held", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Tách Held",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_held', 'footage/h.mp4', 4.0, 360, 640, 'ready')",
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

    camp_l3 = create_campaign(paths.db_file, ws_id, name="Campaign L3 Held")
    camp_l2 = create_campaign(paths.db_file, ws_id, name="Campaign L2 Sendable")
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE campaigns SET autonomy_level = 3 WHERE id = ?", (camp_l3["id"],))
        conn.execute("UPDATE campaigns SET autonomy_level = 2 WHERE id = ?", (camp_l2["id"],))

    held_l3_ids = [
        _seed_pending_video(paths.db_file, ws_id, camp_id=camp_l3["id"], shot_id=shot_id)
        for _ in range(11)
    ]
    v_non_camp = _seed_pending_video(
        paths.db_file, ws_id, camp_id=None, shot_id=shot_id
    )
    v_l2 = _seed_pending_video(
        paths.db_file, ws_id, camp_id=camp_l2["id"], shot_id=shot_id
    )

    all_ids = [*held_l3_ids, v_non_camp, v_l2]
    sendable, held = split_held_videos(paths.db_file, all_ids)
    assert sendable == [v_non_camp, v_l2]
    assert held == held_l3_ids

    msg = held_pending_text(3)
    assert "3 video" in msg

