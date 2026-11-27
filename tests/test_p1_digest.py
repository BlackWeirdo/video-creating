"""Real SQLite tests for WP-1.10 Telegram campaign digest & `dg_ok:<campaign_id>` callback (no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from videocreator.campaigns.crud import create_campaign
from videocreator.campaigns.digest import build_workspace_campaign_digest, send_campaign_digest
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.paths import AppPaths, get_paths
from videocreator.tg.callbacks import route_callback
from videocreator.tg.messages import KeyboardRows
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _make_tg_paths(tmp_path: Path) -> AppPaths:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.telegram.allowed_chat_ids = [-100999888]
    cfg.telegram.approver_user_ids = [101]
    save_settings(paths.config_file, cfg)
    return paths


def _seed_real_shot(paths: AppPaths, workspace_id: int) -> int:
    rel_path = f"footage/dg_real_ws{workspace_id}.mp4"
    (paths.media_dir / rel_path).parent.mkdir(parents=True, exist_ok=True)
    (paths.media_dir / rel_path).write_bytes(b"\x00" * 128)
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, path, sha256, status) VALUES (?, ?, ?, 'analysed')",
                (workspace_id, rel_path, f"sha_dg_{workspace_id}"),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality)
                VALUES (?, 0, 0.0, 4.0, 'Cảnh sản phẩm thật', 1, 8)
                """,
                (fid,),
            ).lastrowid
            or 0
        )


def test_digest_lists_campaign_videos_and_dg_ok_approves_only_clean_hard_gates_once(
    tmp_path: Path,
) -> None:
    paths = _make_tg_paths(tmp_path)
    ws_1 = create_workspace(
        paths.db_file, name="Kênh Trà Xanh", niche="Trà", content_policy="hybrid_remix"
    )
    ws_2 = create_workspace(
        paths.db_file, name="Kênh Khác", niche="Khác", content_policy="hybrid_remix"
    )

    shot_1 = _seed_real_shot(paths, ws_1)
    shot_2 = _seed_real_shot(paths, ws_2)

    camp_1 = create_campaign(paths.db_file, ws_1, name="Chiến dịch Trà Xanh", daily_target=3)
    camp_2 = create_campaign(paths.db_file, ws_2, name="Chiến dịch Kênh Khác", daily_target=1)

    now_dt = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc)  # 20:00 Asia/Ho_Chi_Minh
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    clean_plan = json.dumps(
        {
            "title": "Bí quyết pha trà xanh",
            "formula": "hook-first",
            "shots": [{"shot_id": shot_1, "start_s": 0.0, "duration_s": 3.0, "text": "Mở đầu"}],
        },
        ensure_ascii=False,
    )
    other_plan = json.dumps(
        {
            "title": "Video của chiến dịch khác",
            "formula": "hook-first",
            "shots": [{"shot_id": shot_2, "start_s": 0.0, "duration_s": 3.0, "text": "Khác"}],
        },
        ensure_ascii=False,
    )

    with get_conn(paths.db_file) as conn:
        # Video 1 (camp_1): clean `hard_gates == []`
        v_clean = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, plan_json, captions_json, unsupported_claims_json, quality_score)
                VALUES (?, 'pending_approval', ?, '{}', '[]', 8.8)
                """,
                (ws_1, clean_plan),
            ).lastrowid
            or 0
        )
        # Video 2 (camp_1): stale `qc_json` claims `hard_gates: []`, BUT `unsupported_claims_json` is non-empty!
        # Re-running `evaluate_hard_gates` must catch `unverified_claims` and skip it!
        v_bad_gates = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, plan_json, captions_json, unsupported_claims_json, qc_json)
                VALUES (?, 'pending_approval', ?, '{}', '["Chữa bách bệnh 100%"]', '{"hard_gates": []}')
                """,
                (ws_1, json.dumps({**json.loads(clean_plan), "title": "Video vi phạm tuyên bố"}, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        # Video 3 (camp_2 in ws_2): clean, must NOT appear in ws_1's digest and must NOT be approved by `dg_ok:<camp_1>`!
        v_other_camp = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, status, plan_json, captions_json, unsupported_claims_json)
                VALUES (?, 'pending_approval', ?, '{}', '[]')
                """,
                (ws_2, other_plan),
            ).lastrowid
            or 0
        )

        conn.execute(
            """
            INSERT INTO content_items (campaign_id, workspace_id, kind, stage, video_id, created_at, updated_at)
            VALUES
                (?, ?, 'growth', 'ready', ?, ?, ?),
                (?, ?, 'growth', 'ready', ?, ?, ?),
                (?, ?, 'growth', 'rendering', NULL, ?, ?),
                (?, ?, 'growth', 'ready', ?, ?, ?)
            """,
            (
                camp_1["id"], ws_1, v_clean, now_iso, now_iso,
                camp_1["id"], ws_1, v_bad_gates, now_iso, now_iso,
                camp_1["id"], ws_1, now_iso, now_iso,
                camp_2["id"], ws_2, v_other_camp, now_iso, now_iso,
            ),
        )

    built = build_workspace_campaign_digest(paths, ws_1, now_dt=now_dt)
    assert built is not None
    digest_text, digest_kb = built
    assert "Chiến dịch Trà Xanh" in digest_text
    assert f"#{v_clean} Bí quyết pha trà xanh" in digest_text
    assert "✅ Đạt luật cứng" in digest_text
    assert f"#{v_bad_gates} Video vi phạm tuyên bố" in digest_text
    assert "unverified_claims" in digest_text
    assert "Video của chiến dịch khác" not in digest_text
    assert digest_kb == [
        [
            ("✅ Duyệt tất cả đạt luật cứng", f"dg_ok:{camp_1['id']}"),
            ("Xem từng video", "cmd:pending"),
        ]
    ]

    captured: list[tuple[str, KeyboardRows]] = []
    sent_ws = send_campaign_digest(
        paths,
        now_dt=now_dt,
        sender_fn=lambda _p, t, kb: (captured.append((t, kb)) or [1]),
    )
    assert sent_ws == 2
    assert len(captured) == 2

    # Non-approver blocked by 2-layer allowlist
    ok_unauth, _, changed_unauth, _ = route_callback(
        paths,
        chat_id=-100999888,
        user_id=999,
        user_name="Guest",
        data=f"dg_ok:{camp_1['id']}",
        now_dt=now_dt,
    )
    assert ok_unauth is False
    assert changed_unauth is False

    # First press of `dg_ok:<camp_1>` approves ONLY `v_clean` (skips `v_bad_gates`, ignores `v_other_camp`)
    ok_1, msg_1, changed_1, _ = route_callback(
        paths,
        chat_id=-100999888,
        user_id=101,
        user_name="Minh",
        data=f"dg_ok:{camp_1['id']}",
        now_dt=now_dt,
    )
    assert ok_1 is True
    assert changed_1 is True
    assert "Đã duyệt 1 video" in msg_1
    assert "bỏ qua 1 video" in msg_1

    st_clean = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_clean,))
    st_bad = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_bad_gates,))
    st_other = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (v_other_camp,))
    assert st_clean is not None and st_clean["status"] in ("approved", "scheduled")
    assert st_bad is not None and st_bad["status"] == "pending_approval"
    assert st_other is not None and st_other["status"] == "pending_approval"

    # Second press of `dg_ok:<camp_1>` does NOT approve duplicates (`changed_2 is False`)
    ok_2, msg_2, changed_2, _ = route_callback(
        paths,
        chat_id=-100999888,
        user_id=101,
        user_name="Minh",
        data=f"dg_ok:{camp_1['id']}",
        now_dt=now_dt,
    )
    assert ok_2 is True
    assert changed_2 is False
    assert "Đã duyệt 0 video" in msg_2
