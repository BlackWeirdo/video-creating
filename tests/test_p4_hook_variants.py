"""Real SQLite + FastAPI TestClient tests for WP-4.2 Promo Hook Variants (D5–D7, no mocks, no FFmpeg)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.approvals import approval_notify_hold_reason, try_autopilot_approve
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign, update_campaign
from videocreator.campaigns.variants import follow_chosen_video, variant_group, variant_group_pending
from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer
from videocreator.posting.accounts import upsert_account
from videocreator.redo import redo_video
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_workspace_footage(paths, ws_id: int, suffix: str) -> int:
    rel_path = f"footage/hv_{suffix}.mp4"
    full_path = paths.media_dir / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(b"fake-mp4-header")
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, ?, 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_hv_{suffix}", rel_path),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Cảnh quay thật', 0, 9)",
                (fid,),
            ).lastrowid
            or 0
        )


def _seed_idea_item(
    db_file: Path,
    *,
    camp_id: int,
    ws_id: int,
    kind: str,
    offer_id: int | None = None,
) -> tuple[int, int]:
    formula = {"formula": "hook-demo", "angle": "review"}
    if offer_id is not None:
        formula["offer_id"] = offer_id
    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, ?, ?, 'new', ?, ?)",
                (
                    ws_id,
                    f"Ý tưởng {kind}",
                    json.dumps(formula, ensure_ascii=False),
                    kind,
                    offer_id,
                ),
            ).lastrowid
            or 0
        )
        iid = int(
            conn.execute(
                "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id) VALUES (?, ?, ?, 'idea', ?)",
                (camp_id, ws_id, kind, sid),
            ).lastrowid
            or 0
        )
        return iid, sid


def _seed_variant_video(
    db_file: Path,
    *,
    ws_id: int,
    sid: int,
    shot_id: int,
    status: str,
    quality_score: float | None = None,
    qc_passed: bool = True,
    unsupported_claims: list[str] | None = None,
    created_at: str = "2026-11-28T01:00:00Z",
) -> int:
    plan_payload = json.dumps(
        {
            "title": f"Biến thể {sid}",
            "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}],
        },
        ensure_ascii=False,
    )
    qc_json = json.dumps({"passed": qc_passed})
    claims_json = json.dumps(unsupported_claims or [], ensure_ascii=False)
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, suggestion_id, status, plan_json,
                    qc_json, preflight_json, quality_score, unsupported_claims_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, '{}', ?, ?, ?)
                """,
                (ws_id, sid, status, plan_payload, qc_json, quality_score, claims_json, created_at),
            ).lastrowid
            or 0
        )


def test_hook_variants_validation_and_conductor_accept_count_guards(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_hv_accept", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Biến Thể",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    _seed_workspace_footage(paths, ws_id, "accept")
    offer = create_offer(paths.db_file, ws_id, name="Bàn chải điện", kind="own")
    camp_l2 = create_campaign(
        paths.db_file,
        ws_id,
        name="Campaign Mức 2",
        offer_id=offer["id"],
        daily_target=3,
        budgets={"renders_per_day": 2},
    )
    camp_l1 = create_campaign(
        paths.db_file,
        ws_id,
        name="Campaign Mức 1",
        offer_id=offer["id"],
        daily_target=1,
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE campaigns SET autonomy_level = 2 WHERE id = ?", (camp_l2["id"],))

    with TestClient(app) as client:
        for bad in (0, 4, True):
            r_bad = client.patch(
                f"/api/v1/campaigns/{camp_l2['id']}",
                json={"hook_variants": bad},
            )
            assert r_bad.status_code == 400

        r_ok = client.patch(
            f"/api/v1/campaigns/{camp_l2['id']}",
            json={"hook_variants": 3},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["campaign"]["hook_variants"] == 3

        r_l1 = client.patch(
            f"/api/v1/campaigns/{camp_l1['id']}",
            json={"hook_variants": 3},
        )
        assert r_l1.status_code == 200

    t_now = datetime(2026, 11, 28, 4, 0, tzinfo=timezone.utc)

    # 1. Level 2 + hook_variants=3 + promo + renders_per_day=2 -> held by budget!
    iid_promo, sid_promo = _seed_idea_item(
        paths.db_file,
        camp_id=camp_l2["id"],
        ws_id=ws_id,
        kind="promo",
        offer_id=offer["id"],
    )
    tick_held = run_conductor_tick(paths, campaign_id=camp_l2["id"], now_dt=t_now)
    assert tick_held["held_by_budget"] == 1
    assert tick_held["advanced"] == 0
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid_promo,))["stage"] == "idea"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM suggestions WHERE id = ?", (sid_promo,))["status"] == "new"  # type: ignore[index]

    # 2. Raise renders_per_day to 3 -> promo item accepted with count=3
    update_campaign(paths.db_file, camp_l2["id"], {"budgets": {"renders_per_day": 3}}, actor="test")
    tick_go = run_conductor_tick(paths, campaign_id=camp_l2["id"], now_dt=t_now)
    assert tick_go["advanced"] == 1
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid_promo,))["stage"] == "accepted"  # type: ignore[index]
    req_promo = json.loads((paths.work_dir / f"plan_req_{-sid_promo}.json").read_text(encoding="utf-8"))
    assert req_promo[-1]["count"] == 3
    audit_promo = query_one(
        paths.db_file,
        "SELECT detail FROM audit_log WHERE action = 'suggestion.accepted' AND object_id = ? ORDER BY id DESC LIMIT 1",
        (sid_promo,),
    )
    assert audit_promo is not None and "count=3," in str(audit_promo["detail"])

    # 3. Level 2 + hook_variants=3 + growth item -> count=1 (D5)
    update_campaign(paths.db_file, camp_l2["id"], {"budgets": {"renders_per_day": 10}}, actor="test")
    iid_growth, sid_growth = _seed_idea_item(
        paths.db_file,
        camp_id=camp_l2["id"],
        ws_id=ws_id,
        kind="growth",
    )
    run_conductor_tick(paths, campaign_id=camp_l2["id"], now_dt=t_now)
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid_growth,))["stage"] in ("accepted", "rendering")  # type: ignore[index]
    audit_growth = query_one(
        paths.db_file,
        "SELECT detail FROM audit_log WHERE action = 'suggestion.accepted' AND object_id = ? ORDER BY id DESC LIMIT 1",
        (sid_growth,),
    )
    assert audit_growth is not None and "count=1," in str(audit_growth["detail"])

    # 4. Level 1 + hook_variants=3 + promo item -> count=1 (D5)
    iid_l1, sid_l1_promo = _seed_idea_item(
        paths.db_file,
        camp_id=camp_l1["id"],
        ws_id=ws_id,
        kind="promo",
        offer_id=offer["id"],
    )
    run_conductor_tick(paths, campaign_id=camp_l1["id"], now_dt=t_now)
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid_l1,))["stage"] in ("accepted", "rendering")  # type: ignore[index]
    audit_l1 = query_one(
        paths.db_file,
        "SELECT detail FROM audit_log WHERE action = 'suggestion.accepted' AND object_id = ? ORDER BY id DESC LIMIT 1",
        (sid_l1_promo,),
    )
    assert audit_l1 is not None and "count=1," in str(audit_l1["detail"])


def test_variant_group_hold_and_winner_selection_with_autopilot(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_hv_win", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Chọn Biến Thể",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    update_channel_profile(paths.db_file, ws_id, {"daily_post_cap": 5}, actor="test")
    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_hv_1",
        name="FB HV",
        access_token="tok_hv",
        workspace_id=ws_id,
    )
    shot_id = _seed_workspace_footage(paths, ws_id, "win")
    offer = create_offer(paths.db_file, ws_id, name="Máy xay", kind="own")
    camp = create_campaign(paths.db_file, ws_id, name="Camp HV Win", offer_id=offer["id"], daily_target=1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET autonomy_level = 2, hook_variants = 3 WHERE id = ?",
            (camp["id"],),
        )

    iid, sid = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid,))
        conn.execute("UPDATE content_items SET stage = 'rendering' WHERE id = ?", (iid,))

    v1 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid, shot_id=shot_id, status="pending_approval", quality_score=8.3)
    v2 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid, shot_id=shot_id, status="pending_approval", quality_score=9.1)
    v3 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid, shot_id=shot_id, status="rendering", quality_score=None)

    t_now = datetime(2026, 11, 28, 5, 0, tzinfo=timezone.utc)

    # While v3 is rendering: group is held (no autopilot, hold reason = variant_pending)
    assert variant_group_pending(paths.db_file, v1) is True
    assert try_autopilot_approve(paths, v1, now_dt=t_now) is False
    assert try_autopilot_approve(paths, v2, now_dt=t_now) is False
    assert approval_notify_hold_reason(paths.db_file, v1) == "variant_pending"
    assert approval_notify_hold_reason(paths.db_file, v2) == "variant_pending"

    tick1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick1["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT stage, chosen_video_id FROM content_items WHERE id = ?", (iid,)) == {
        "stage": "rendering",
        "chosen_video_id": None,
    }

    # v3 finishes with highest passing score (9.4) -> v3 chosen, v1 & v2 superseded, v3 scheduled!
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET status = 'pending_approval', quality_score = 9.4 WHERE id = ?",
            (v3,),
        )
    tick2 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick2["variants_resolved"] == 1

    ci_after = query_one(paths.db_file, "SELECT stage, video_id, chosen_video_id FROM content_items WHERE id = ?", (iid,))
    assert ci_after == {"stage": "scheduled", "video_id": v3, "chosen_video_id": v3}

    v3_row = query_one(paths.db_file, "SELECT status, approved_by FROM videos WHERE id = ?", (v3,))
    assert v3_row == {"status": "scheduled", "approved_by": "campaign_autopilot"}
    for loser_id in (v1, v2):
        assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (loser_id,))["status"] == "superseded"  # type: ignore[index]
    sup_audits = query_all(
        paths.db_file,
        "SELECT object_id FROM audit_log WHERE action = 'video.variant_superseded' ORDER BY object_id ASC",
    )
    assert [int(r["object_id"]) for r in sup_audits] == [v1, v2]
    assert len(variant_group(paths.db_file, sid)) == 1


def test_variant_gate_fallback_and_failed_sibling_rules(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_hv_edge", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Biên Biến Thể",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    update_channel_profile(paths.db_file, ws_id, {"daily_post_cap": 5}, actor="test")
    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_hv_2",
        name="FB HV 2",
        access_token="tok_hv2",
        workspace_id=ws_id,
    )
    shot_id = _seed_workspace_footage(paths, ws_id, "edge")
    offer = create_offer(paths.db_file, ws_id, name="Nồi chiên", kind="own")
    camp = create_campaign(paths.db_file, ws_id, name="Camp HV Edge", offer_id=offer["id"], daily_target=1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET autonomy_level = 2, hook_variants = 3 WHERE id = ?",
            (camp["id"],),
        )

    t_now = datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc)

    # Case A: Highest score (9.5) has hard gate -> picks 2nd-highest passing (8.7)
    iid_a, sid_a = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_a,))
        conn.execute("UPDATE content_items SET stage = 'qa' WHERE id = ?", (iid_a,))
    va1 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_a, shot_id=shot_id, status="pending_approval",
        quality_score=9.5, unsupported_claims=["Cam kết 100%"],
    )
    va2 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_a, shot_id=shot_id, status="pending_approval",
        quality_score=8.7,
    )
    va3 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_a, shot_id=shot_id, status="pending_approval",
        quality_score=8.4,
    )
    run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    ci_a = query_one(paths.db_file, "SELECT stage, chosen_video_id FROM content_items WHERE id = ?", (iid_a,))
    assert ci_a == {"stage": "scheduled", "chosen_video_id": va2}
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (va1,))["status"] == "superseded"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (va3,))["status"] == "superseded"  # type: ignore[index]

    # Case B: NO video passes gates -> keeps highest score at pending_approval, supersedes others
    iid_b, sid_b = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_b,))
        conn.execute("UPDATE content_items SET stage = 'qa' WHERE id = ?", (iid_b,))
    vb1 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_b, shot_id=shot_id, status="pending_approval",
        quality_score=8.2, qc_passed=False,
    )
    vb2 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_b, shot_id=shot_id, status="pending_approval",
        quality_score=9.0, unsupported_claims=["Không kiểm chứng"],
    )
    vb3 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_b, shot_id=shot_id, status="pending_approval",
        quality_score=7.5, qc_passed=False,
    )
    run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    ci_b = query_one(paths.db_file, "SELECT stage, chosen_video_id FROM content_items WHERE id = ?", (iid_b,))
    assert ci_b == {"stage": "ready", "chosen_video_id": vb2}
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vb2,))["status"] == "pending_approval"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vb1,))["status"] == "superseded"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vb3,))["status"] == "superseded"  # type: ignore[index]

    # Case C (D7): 1 failed + 2 pending_approval -> no render job for failed video; picks among 2 pending
    iid_c, sid_c = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_c,))
        conn.execute("UPDATE content_items SET stage = 'rendering' WHERE id = ?", (iid_c,))
    vc_fail = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_c, shot_id=shot_id, status="failed", quality_score=None
    )
    vc_ok1 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_c, shot_id=shot_id, status="pending_approval", quality_score=8.5
    )
    vc_ok2 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_c, shot_id=shot_id, status="pending_approval", quality_score=8.9
    )
    run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert query_one(paths.db_file, "SELECT id FROM jobs WHERE kind = 'render' AND ref_id = ?", (vc_fail,)) is None
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid_c,)) == {
        "chosen_video_id": vc_ok2,
        "stage": "scheduled",
    }
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vc_ok1,))["status"] == "superseded"  # type: ignore[index]

    # Case D (D7): All 3 failed -> P1-D12 retries newest video
    iid_d, sid_d = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_d,))
        conn.execute("UPDATE content_items SET stage = 'rendering' WHERE id = ?", (iid_d,))
    vd1 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid_d, shot_id=shot_id, status="failed")
    vd2 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid_d, shot_id=shot_id, status="failed")
    vd3 = _seed_variant_video(paths.db_file, ws_id=ws_id, sid=sid_d, shot_id=shot_id, status="failed")
    run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert query_one(paths.db_file, "SELECT id FROM jobs WHERE kind = 'render' AND ref_id = ?", (vd3,)) is not None
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vd3,))["status"] == "rendering"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT id FROM jobs WHERE kind = 'render' AND ref_id IN (?, ?)", (vd1, vd2)) is None


def test_redo_chosen_video_follows_successor_and_midflight_hook_variants_hold(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_hv_a2", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Làm Lại Biến Thể",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    shot_id = _seed_workspace_footage(paths, ws_id, "a2")
    offer = create_offer(paths.db_file, ws_id, name="Bình giữ nhiệt", kind="own")
    camp = create_campaign(
        paths.db_file, ws_id, name="Camp A2", offer_id=offer["id"], daily_target=1
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE campaigns SET autonomy_level = 2, hook_variants = 3 WHERE id = ?",
            (camp["id"],),
        )

    t_now = datetime(2026, 11, 28, 7, 0, tzinfo=timezone.utc)

    # A2-1: Chosen video stays pending_approval (did not pass gates), user clicks redo -> Conductor follows successor
    iid_r, sid_r = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_r,))
        conn.execute("UPDATE content_items SET stage = 'qa' WHERE id = ?", (iid_r,))
    vr1 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_r, shot_id=shot_id,
        status="pending_approval", quality_score=7.5, qc_passed=False,
    )
    vr2 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_r, shot_id=shot_id,
        status="pending_approval", quality_score=9.1, qc_passed=False,
    )
    vr3 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_r, shot_id=shot_id,
        status="pending_approval", quality_score=8.0, qc_passed=False,
    )
    tick_res = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick_res["variants_resolved"] == 1
    assert query_one(paths.db_file, "SELECT chosen_video_id, stage FROM content_items WHERE id = ?", (iid_r,)) == {
        "chosen_video_id": vr2,
        "stage": "ready",
    }

    new_vid = redo_video(paths.db_file, vr2, by="ui")
    assert new_vid is not None and new_vid != vr2

    tick_after_redo = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick_after_redo["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT chosen_video_id, video_id, stage FROM content_items WHERE id = ?", (iid_r,)) == {
        "chosen_video_id": new_vid,
        "video_id": new_vid,
        "stage": "rendering",
    }

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET status = 'pending_approval', qc_json = '{\"passed\": true}', quality_score = 9.3 WHERE id = ?",
            (new_vid,),
        )
    tick_ready = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_now)
    assert tick_ready["variants_resolved"] == 0
    assert query_one(paths.db_file, "SELECT stage FROM content_items WHERE id = ?", (iid_r,))["stage"] == "ready"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vr1,))["status"] == "superseded"  # type: ignore[index]
    assert query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vr3,))["status"] == "superseded"  # type: ignore[index]

    # A2-2: Lowering hook_variants from 3 to 1 mid-flight still holds unresolved multi-variant group
    iid_m, sid_m = _seed_idea_item(
        paths.db_file, camp_id=camp["id"], ws_id=ws_id, kind="promo", offer_id=offer["id"]
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = ?", (sid_m,))
        conn.execute("UPDATE content_items SET stage = 'rendering' WHERE id = ?", (iid_m,))
    vm1 = _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_m, shot_id=shot_id,
        status="pending_approval", quality_score=9.2,
    )
    _seed_variant_video(
        paths.db_file, ws_id=ws_id, sid=sid_m, shot_id=shot_id,
        status="rendering", quality_score=None,
    )
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE campaigns SET hook_variants = 1 WHERE id = ?", (camp["id"],))
    assert variant_group_pending(paths.db_file, vm1) is True
    assert try_autopilot_approve(paths, vm1, now_dt=t_now) is False


def test_follow_chosen_video_walks_backward_on_dead_end(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_follow_back", start_worker=False)
    db_file = app.state.paths.db_file
    ws_id = create_workspace(db_file, name="Kênh Follow Chosen", niche="Gia dụng")

    with get_conn(db_file) as conn:
        vid_a = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, plan_json, qc_json, preflight_json) VALUES (?, 'pending_approval', '{}', '{}', '{}')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        vid_b = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, supersedes_id, plan_json, qc_json, preflight_json) VALUES (?, 'superseded', ?, '{}', '{}', '{}')",
                (ws_id, vid_a),
            ).lastrowid
            or 0
        )

    followed = follow_chosen_video(db_file, vid_b)
    assert followed is not None
    assert int(followed["id"]) == vid_a
    assert followed["status"] == "pending_approval"

    with get_conn(db_file) as conn:
        conn.execute("UPDATE videos SET status = 'superseded' WHERE id = ?", (vid_a,))
    assert follow_chosen_video(db_file, vid_b) is None

