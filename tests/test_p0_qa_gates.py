"""Real SQLite, FastAPI TestClient, Telegram callback, and planner prompt tests for WP-0.6 (no mocks)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.ai.base import RouteKind, T
from videocreator.app import create_app
from videocreator.approvals import (
    LEGACY_TG_NO_REASON,
    REJECT_REASON_CODES,
    recent_feedback_hint,
    try_autopilot_approve,
)
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_one
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    RemixPlansBatch,
    VideoPlanItem,
)
from videocreator.pipeline.planner import create_remix_plans
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.pipeline.quality_score import build_score_prompt
from videocreator.posting.accounts import upsert_account
from videocreator.products import create_product
from videocreator.tg.callbacks import route_callback
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

NOW_DT = datetime(2026, 11, 26, 9, 0, 0, tzinfo=timezone.utc)


def _insert_video(
    db_file: Path,
    *,
    workspace_id: int = 1,
    plan: dict[str, Any],
    product_ids: list[int] | None = None,
    unsupported_claims: list[str] | None = None,
    qc: dict[str, Any] | None = None,
    quality_score: float = 9.0,
) -> int:
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO videos (
                workspace_id, status, output_path, plan_json, product_ids_json,
                unsupported_claims_json, captions_json, preflight_json, qc_json, quality_score
            )
            VALUES (?, 'pending_approval', 'output/v.mp4', ?, ?, ?, '{}', '{}', ?, ?)
            """,
            (
                workspace_id,
                json.dumps(plan, ensure_ascii=False),
                json.dumps(product_ids or []),
                json.dumps(unsupported_claims or [], ensure_ascii=False),
                json.dumps(qc if qc is not None else {"passed": True}),
                quality_score,
            ),
        )
        return int(cur.lastrowid or 0)


def test_backdrop_only_gate_and_try_autopilot_approve_block(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    ws_auto = int(
        create_workspace(
            paths.db_file,
            name="Kênh Autopilot",
            niche="general",
            content_policy="full_ai",
            approval_mode="autopilot",
        )
    )
    upsert_account(
        paths,
        workspace_id=ws_auto,
        platform="youtube",
        external_id="yt_auto_1",
        name="YT Auto",
        access_token="tok_yt_auto_1",
        approval_mode="autopilot",
        autopilot_min_score=8.0,
    )
    (paths.media_dir / "output").mkdir(parents=True, exist_ok=True)
    (paths.media_dir / "output" / "v.mp4").write_bytes(b"mp4")

    with get_conn(paths.db_file) as conn:
        backdrop_asset = int(
            conn.execute(
                """
                INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)
                VALUES (?, 'broll', 'assets/bg.mp4', 5.6, '{"studio_backdrop": true}')
                """,
                (ws_auto,),
            ).lastrowid
            or 0
        )
        real_asset = int(
            conn.execute(
                """
                INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)
                VALUES (?, 'broll', 'assets/muse_scene.mp4', 5.0, '{"source": "muse"}')
                """,
                (ws_auto,),
            ).lastrowid
            or 0
        )
        shot_backdrop = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 5.4, 0)",
                (backdrop_asset,),
            ).lastrowid
            or 0
        )
        shot_muse = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 4.8, 0)",
                (real_asset,),
            ).lastrowid
            or 0
        )

    # Violation case: every shot in plan belongs to a studio_backdrop asset
    vid_bad = _insert_video(
        paths.db_file,
        workspace_id=ws_auto,
        plan={"title": "Backdrop Only", "shots": [{"shot_id": shot_backdrop, "start_s": 0.0, "duration_s": 4.0, "text": "Nền"}]},
    )
    assert try_autopilot_approve(paths, vid_bad, now_dt=NOW_DT) is False
    bad_row = query_one(paths.db_file, "SELECT status, qc_json FROM videos WHERE id = ?", (vid_bad,))
    assert bad_row is not None
    assert bad_row["status"] == "pending_approval"
    assert loads_or(bad_row["qc_json"], {})["hard_gates"] == ["backdrop_only"]

    # Pass case: plan includes a non-backdrop Muse shot -> hard_gates empty and autopilot schedules
    vid_ok = _insert_video(
        paths.db_file,
        workspace_id=ws_auto,
        plan={
            "title": "Real AI Scene",
            "shots": [
                {"shot_id": shot_muse, "start_s": 0.0, "duration_s": 3.0, "text": "Cảnh thật"},
                {"shot_id": shot_backdrop, "start_s": 0.0, "duration_s": 2.0, "text": "Kết"},
            ],
        },
    )
    assert evaluate_hard_gates(paths, vid_ok) == []
    assert try_autopilot_approve(paths, vid_ok, now_dt=NOW_DT) is True
    ok_row = query_one(paths.db_file, "SELECT status, qc_json FROM videos WHERE id = ?", (vid_ok,))
    assert ok_row is not None
    assert ok_row["status"] == "scheduled"
    assert loads_or(ok_row["qc_json"], {})["hard_gates"] == []


def test_product_late_unverified_claims_and_fidelity_failed_gates(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    pid = create_product(paths.db_file, name="Nhẫn Bạc", material="S925")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO footage (id, workspace_id, path, sha256, duration_s, status) VALUES (1, 1, 'footage/1.mp4', 'sha1', 10.0, 'analysed')"
        )
        shot_intro_no_prd = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, has_product) VALUES (1, 0, 0.0, 4.0, 0)"
            ).lastrowid
            or 0
        )
        shot_with_prd = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, has_product, product_ids_json) VALUES (1, 1, 4.0, 8.0, 1, ?)",
                (f"[{pid}]",),
            ).lastrowid
            or 0
        )

    # Rule 2 (`product_late`): violation when product shot starts at 2.5s (>= 2.0s), pass when starting at 1.5s (< 2.0s)
    vid_late = _insert_video(
        paths.db_file,
        product_ids=[pid],
        plan={
            "shots": [
                {"shot_id": shot_intro_no_prd, "start_s": 0.0, "duration_s": 2.5, "text": "Mở đầu chậm"},
                {"shot_id": shot_with_prd, "start_s": 4.0, "duration_s": 3.0, "text": "Nhẫn bạc"},
            ]
        },
    )
    assert evaluate_hard_gates(paths, vid_late) == ["product_late"]

    vid_early = _insert_video(
        paths.db_file,
        product_ids=[pid],
        plan={
            "shots": [
                {"shot_id": shot_intro_no_prd, "start_s": 0.0, "duration_s": 1.5, "text": "Mở đầu nhanh"},
                {"shot_id": shot_with_prd, "start_s": 4.0, "duration_s": 3.0, "text": "Nhẫn bạc ngay 1.5s"},
            ]
        },
    )
    assert evaluate_hard_gates(paths, vid_early) == []

    # Rule 3 (`unverified_claims`): violation when non-empty, pass when empty
    vid_claim_bad = _insert_video(
        paths.db_file,
        unsupported_claims=["Đính kim cương 2 carat"],
        plan={"shots": [{"shot_id": shot_intro_no_prd, "start_s": 0.0, "duration_s": 3.0, "text": "Claim"}]},
    )
    assert evaluate_hard_gates(paths, vid_claim_bad) == ["unverified_claims"]

    vid_claim_ok = _insert_video(
        paths.db_file,
        unsupported_claims=[],
        plan={"shots": [{"shot_id": shot_intro_no_prd, "start_s": 0.0, "duration_s": 3.0, "text": "Clean"}]},
    )
    assert evaluate_hard_gates(paths, vid_claim_ok) == []

    # Rule 4 (`fidelity_failed`): violation when plan references a shot whose asset_request is `rejected`, pass when `ready`
    with get_conn(paths.db_file) as conn:
        a_rej = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (1, 'broll', 'assets/r.mp4', 4.0, '{}')"
            ).lastrowid
            or 0
        )
        a_rdy = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (1, 'broll', 'assets/ok.mp4', 4.0, '{}')"
            ).lastrowid
            or 0
        )
        shot_rejected = int(
            conn.execute("INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 4.0, 1)", (a_rej,)).lastrowid
            or 0
        )
        shot_ready = int(
            conn.execute("INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 4.0, 1)", (a_rdy,)).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO asset_requests (workspace_id, suggestion_id, beat_idx, role, prompt, product_id, shot_id, status)
            VALUES
                (1, 100, 0, 'hook', 'ring closeup', ?, ?, 'rejected'),
                (1, 100, 1, 'payoff', 'ring showcase', ?, ?, 'ready')
            """,
            (pid, shot_rejected, pid, shot_ready),
        )

    vid_fid_bad = _insert_video(
        paths.db_file,
        plan={"shots": [{"shot_id": shot_rejected, "start_s": 0.0, "duration_s": 3.5, "text": "Lệch SP"}]},
    )
    assert evaluate_hard_gates(paths, vid_fid_bad) == ["fidelity_failed"]

    vid_fid_ok = _insert_video(
        paths.db_file,
        plan={"shots": [{"shot_id": shot_ready, "start_s": 0.0, "duration_s": 3.5, "text": "Đúng SP"}]},
    )
    assert evaluate_hard_gates(paths, vid_fid_ok) == []


class _CapturingPlannerProvider:
    """Deterministic in-process writer + checker recording the exact planner prompt."""

    name = "claude_cli"
    route_kind: RouteKind = "subscription"

    def __init__(self, shot_ids: list[int]) -> None:
        self.shot_ids = shot_ids
        self.planner_prompts: list[str] = []

    def describe_video(self, video: Path, prompt: str, schema: type[T], *, thumbnails=None) -> T:
        return self.generate_json(prompt, schema)

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        self.planner_prompts.append(prompt)
        caps = PlatformCaptions(
            facebook=PlatformCaption(text="Nhẫn bạc thủ công", hashtags=["bac", "s925", "nhan"]),
            instagram=PlatformCaption(text="Nhẫn bạc thủ công", hashtags=["bac", "s925", "nhan"]),
            threads=PlatformCaption(text="Nhẫn bạc thủ công", hashtags=["bac"]),
            tiktok=PlatformCaption(text="Nhẫn bạc thủ công", hashtags=["bac", "s925", "nhan"]),
        )
        return schema.model_validate(
            RemixPlansBatch(
                plans=[
                    VideoPlanItem(
                        formula="hook-first",
                        title="Mở Đầu Cận Cảnh Mới",
                        shots=[
                            PlannedShot(shot_id=self.shot_ids[0], start_s=0.0, duration_s=3.5, text="Cận cảnh mặt nhẫn bạc"),
                            PlannedShot(shot_id=self.shot_ids[1], start_s=4.0, duration_s=3.5, text="Ánh bạc hoàn thiện tỉ mỉ"),
                        ],
                        captions=caps,
                    )
                ]
            ).model_dump()
        )


def test_structured_reject_via_api_and_telegram_feeds_into_planner_and_scorer(
    tmp_path: Path,
) -> None:
    assert set(REJECT_REASON_CODES) == {
        "boring_hook",
        "wrong_product",
        "ugly_visual",
        "bad_voice",
        "wrong_text",
        "off_trend",
        "off_brand",
        "other",
    }

    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    cfg = load_settings(paths.config_file)
    cfg.telegram.allowed_chat_ids = [-100555]
    cfg.telegram.approver_user_ids = [777]
    save_settings(paths.config_file, cfg)

    v_api = _insert_video(paths.db_file, plan={"title": "V1"})
    v_tg = _insert_video(paths.db_file, plan={"title": "V2"})

    # 1. Reject via `/api/v1/approvals/{id}/reject` saves `code:ghi chú`
    with TestClient(app) as client:
        bad_code = client.post(
            f"/api/v1/approvals/{v_api}/reject",
            json={"reason_code": "invalid_code", "note": "x"},
        )
        assert bad_code.status_code == 400

        ok_api = client.post(
            f"/api/v1/approvals/{v_api}/reject",
            json={"reason_code": "boring_hook", "note": "3 giây đầu quá chậm"},
        )
        assert ok_api.status_code == 200
        assert ok_api.json()["reject_reason"] == "boring_hook:3 giây đầu quá chậm"

    row_api = query_one(paths.db_file, "SELECT status, reject_reason FROM videos WHERE id = ?", (v_api,))
    assert row_api == {"status": "rejected", "reject_reason": "boring_hook:3 giây đầu quá chậm"}

    # 2. Reject via Telegram `no_ask:<vid>` -> `no:<vid>:<code>` saves structured code
    allowed, _msg, _changed, kb = route_callback(
        paths,
        chat_id=-100555,
        user_id=777,
        user_name="Lan",
        data=f"no_ask:{v_tg}",
        now_dt=NOW_DT,
    )
    assert allowed is True and kb is not None
    cb_codes = [btn_cb for row in kb for _lbl, btn_cb in row]
    for code in REJECT_REASON_CODES:
        expected_cb = f"no:{v_tg}:{code}"
        assert expected_cb in cb_codes
        assert len(expected_cb.encode("utf-8")) <= 64

    allowed2, msg2, changed2, _kb2 = route_callback(
        paths,
        chat_id=-100555,
        user_id=777,
        user_name="Lan",
        data=f"no:{v_tg}:ugly_visual",
        now_dt=NOW_DT,
    )
    assert allowed2 is True and changed2 is True and "Đã loại" in msg2
    row_tg = query_one(paths.db_file, "SELECT status, reject_reason FROM videos WHERE id = ?", (v_tg,))
    assert row_tg == {"status": "rejected", "reject_reason": "ugly_visual"}

    # 3. `recent_feedback_hint` aggregates reasons and appears in planner + score prompts
    hint = recent_feedback_hint(paths.db_file, workspace_id=1, limit=10)
    assert "boring_hook" in hint
    assert "3 giây đầu quá chậm" in hint
    assert "ugly_visual" in hint

    pid = create_product(paths.db_file, name="Nhẫn Bạc Xoắn", material="Bạc S925")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO footage (id, workspace_id, path, sha256, duration_s, status) VALUES (10, 1, 'footage/10.mp4', 'sha10', 9.0, 'analysed')"
        )
        s1 = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json) VALUES (10, 0, 0.0, 4.0, 'Cận cảnh nhẫn', 1, ?)",
                (f"[{pid}]",),
            ).lastrowid
            or 0
        )
        s2 = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json) VALUES (10, 1, 4.0, 8.5, 'Đeo nhẫn trên tay', 1, ?)",
                (f"[{pid}]",),
            ).lastrowid
            or 0
        )

    prov = _CapturingPlannerProvider([s1, s2])
    created = create_remix_plans(
        paths,
        10,
        count=1,
        writer_provider=prov,
        checker_provider=prov,
        workspace_id=1,
    )
    assert len(created) == 1
    assert len(prov.planner_prompts) == 1
    planner_prompt = prov.planner_prompts[0]
    assert "NGƯỜI DÙNG HAY TỪ CHỐI" in planner_prompt
    assert "LẦN DỰNG TRƯỚC BỊ CHẤM THẤP" not in planner_prompt
    assert "boring_hook" in planner_prompt
    assert "3 giây đầu quá chậm" in planner_prompt
    assert "ugly_visual" in planner_prompt

    # 4. When both `fix_hint` and `feedback_hint` exist (e.g. redo with `replace_video_id`), both blocks appear in full
    prov2 = _CapturingPlannerProvider([s1, s2])
    created2 = create_remix_plans(
        paths,
        10,
        count=1,
        writer_provider=prov2,
        checker_provider=prov2,
        replace_video_id=created[0],
        fix_hint="Mở đầu 4/10: 0.3s-2.3s chưa thấy mặt nhẫn rõ",
        workspace_id=1,
    )
    assert len(created2) == 1
    both_prompt = prov2.planner_prompts[0]
    assert "LẦN DỰNG TRƯỚC BỊ CHẤM THẤP VÌ: Mở đầu 4/10: 0.3s-2.3s chưa thấy mặt nhẫn rõ" in both_prompt
    assert "NGƯỜI DÙNG HAY TỪ CHỐI VIDEO CỦA KÊNH NÀY VÌ:" in both_prompt
    assert "boring_hook" in both_prompt

    # 5. Telegram `no_skip` leaves `reject_reason IS NULL` and legacy `"Loại qua Telegram"` is ignored by `recent_feedback_hint`
    v_skip = _insert_video(paths.db_file, plan={"title": "V_skip"})
    allowed_s, _msg_s, changed_s, _kb_s = route_callback(
        paths,
        chat_id=-100555,
        user_id=777,
        user_name="Lan",
        data=f"no_skip:{v_skip}",
        now_dt=NOW_DT,
    )
    assert allowed_s is True and changed_s is True
    row_skip = query_one(paths.db_file, "SELECT status, reject_reason FROM videos WHERE id = ?", (v_skip,))
    assert row_skip == {"status": "rejected", "reject_reason": None}

    v_legacy = _insert_video(paths.db_file, plan={"title": "V_legacy"})
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET status = 'rejected', reject_reason = ? WHERE id = ?",
            (LEGACY_TG_NO_REASON, v_legacy),
        )
    hint_after = recent_feedback_hint(paths.db_file, workspace_id=1, limit=10)
    assert LEGACY_TG_NO_REASON not in hint_after
    assert "boring_hook" in hint_after

    score_prompt = build_score_prompt(
        {"shots": [{"duration_s": 3.5, "text": "Cận cảnh"}]},
        [0.3, 1.3, 2.3],
        feedback_hint=hint,
    )
    assert "boring_hook" in score_prompt
    assert "ugly_visual" in score_prompt


def test_text_card_only_video_triggers_backdrop_only_gate(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    with get_conn(paths.db_file) as conn:
        tc_asset = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (1, 'broll', 'assets/tc.mp4', 5.6, '{\"text_card\": true}')"
            ).lastrowid
            or 0
        )
        real_asset = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (1, 'broll', 'assets/muse.mp4', 5.0, '{\"source\": \"muse\"}')"
            ).lastrowid
            or 0
        )
        shot_tc = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 5.4, 0)",
                (tc_asset,),
            ).lastrowid
            or 0
        )
        shot_muse = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, has_product) VALUES (?, 0, 0.0, 5.0, 0)",
                (real_asset,),
            ).lastrowid
            or 0
        )

    vid_tc_only = _insert_video(
        paths.db_file,
        plan={
            "title": "Text card only",
            "shots": [{"shot_id": shot_tc, "start_s": 0.0, "duration_s": 5.4, "text": "Thẻ chữ"}],
        },
    )
    assert evaluate_hard_gates(paths, vid_tc_only) == ["backdrop_only"]

    vid_mixed = _insert_video(
        paths.db_file,
        plan={
            "title": "Muse + Text card",
            "shots": [
                {"shot_id": shot_muse, "start_s": 0.0, "duration_s": 4.0, "text": "Cảnh AI"},
                {"shot_id": shot_tc, "start_s": 0.0, "duration_s": 3.0, "text": "CTA"},
            ],
        },
    )
    assert evaluate_hard_gates(paths, vid_mixed) == []
