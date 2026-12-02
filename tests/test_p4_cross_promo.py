"""Real SQLite + FastAPI TestClient tests for WP-4.3 Cross-Promotion & account profile_url (D8–D10, no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign
from videocreator.db import get_conn, query_all, query_one
from videocreator.posting.accounts import upsert_account
from videocreator.posting.captions import build_publish_caption, format_platform_caption
from videocreator.trends.suggest import SuggestionsBatchSchema
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


class _RecordingCrossPromoWriter:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate_json(self, prompt: str, schema: type) -> SuggestionsBatchSchema:
        import re as _re

        self.prompts.append(prompt)
        m = _re.search(r'"trend_item_id":\s*(\d+)', prompt)
        tid = int(m.group(1)) if m else 1
        return schema.model_validate(
            {
                "suggestions": [
                    {
                        "trend_item_id": tid,
                        "text": "Video tăng trưởng giới thiệu kênh anh em",
                        "formula_name": "cross-promo-hook",
                        "angle": "",
                        "recommended_shot_ids": [],
                        "beat_shot_map": [],
                        "beats": [],
                        "missing_shots": "",
                    }
                ]
            }
        )


def _seed_analysed_trend(db_file: Path, ws_id: int, ext_id: str) -> int:
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO trend_items (
                    workspace_id, source, external_id, caption, author, url, published_at, score, analysis_json
                )
                VALUES (?, 'youtube', ?, 'Trend hay', 'Creator', 'https://youtube.com/shorts/cp1', '2026-11-22T00:00:00Z', 90.0, ?)
                """,
                (
                    ws_id,
                    ext_id,
                    json.dumps({"hook_layout": "big_center_title", "reference_duration_s": 12.0}),
                ),
            ).lastrowid
            or 0
        )


def test_cross_promo_api_validation_profile_url_and_weekly_cadence(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_cp_api", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(
        paths.db_file,
        name="Kênh Nguồn A",
        niche="Gia dụng",
        content_policy="hybrid_remix",
    )
    ws_tgt = create_workspace(
        paths.db_file,
        name="Kênh Đích B",
        niche="Làm đẹp",
        content_policy="hybrid_remix",
    )
    acc_fb = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_tgt_1",
        name="FB Đích B",
        access_token="tok_fb",
        workspace_id=ws_tgt,
    )

    with TestClient(app) as client:
        # Same source and target -> 400
        r_same = client.post(
            "/api/v1/cross-promotions",
            json={"source_workspace_id": ws_src, "target_workspace_id": ws_src},
        )
        assert r_same.status_code == 400

        # Valid pair -> 201; duplicate pair -> 400
        r_ok = client.post(
            "/api/v1/cross-promotions",
            json={"source_workspace_id": ws_src, "target_workspace_id": ws_tgt},
        )
        assert r_ok.status_code == 201
        cp_id = r_ok.json()["cross_promotion"]["id"]

        r_dup = client.post(
            "/api/v1/cross-promotions",
            json={"source_workspace_id": ws_src, "target_workspace_id": ws_tgt},
        )
        assert r_dup.status_code == 400

        r_list = client.get("/api/v1/cross-promotions")
        assert r_list.status_code == 200
        assert len(r_list.json()["cross_promotions"]) == 1

        # Invalid profile_url (javascript:) -> 400; valid -> 200; empty -> clears
        r_js = client.patch(
            f"/api/v1/accounts/{acc_fb}",
            json={"profile_url": "javascript:alert(1)"},
        )
        assert r_js.status_code == 400

        r_url = client.patch(
            f"/api/v1/accounts/{acc_fb}",
            json={"profile_url": "https://facebook.com/kenhdichb"},
        )
        assert r_url.status_code == 200
        assert r_url.json()["account"]["profile_url"] == "https://facebook.com/kenhdichb"

        r_clr = client.patch(f"/api/v1/accounts/{acc_fb}", json={"profile_url": ""})
        assert r_clr.status_code == 200
        assert r_clr.json()["account"]["profile_url"] == ""

    # Weekly ISO cadence in Conductor: 2 ticks in same week -> 1 item; next week -> 2nd item
    camp = create_campaign(paths.db_file, ws_src, name="Camp Nguồn", daily_target=3)
    writer = _RecordingCrossPromoWriter()

    _seed_analysed_trend(paths.db_file, ws_src, "cp_w1_1")
    t_mon = datetime(2026, 11, 23, 3, 0, tzinfo=timezone.utc)  # Mon W48
    res1 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_mon, writer_provider=writer)
    assert res1["cross_promo"] == 1
    assert any("Kênh Đích B" in p and "Làm đẹp" in p for p in writer.prompts)

    _seed_analysed_trend(paths.db_file, ws_src, "cp_w1_2")
    t_thu = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)  # Thu W48 (same ISO week)
    res2 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_thu, writer_provider=writer)
    assert res2["cross_promo"] == 0

    _seed_analysed_trend(paths.db_file, ws_src, "cp_w2_1")
    t_next_mon = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)  # Mon W49 (next ISO week)
    res3 = run_conductor_tick(paths, campaign_id=camp["id"], now_dt=t_next_mon, writer_provider=writer)
    assert res3["cross_promo"] == 1

    cp_items = query_all(
        paths.db_file,
        "SELECT id, kind, suggestion_id FROM content_items WHERE cross_promotion_id = ? ORDER BY id ASC",
        (cp_id,),
    )
    assert len(cp_items) == 2
    assert all(r["kind"] == "growth" for r in cp_items)
    sug_row = query_one(
        paths.db_file,
        "SELECT formula_json FROM suggestions WHERE id = ?",
        (cp_items[0]["suggestion_id"],),
    )
    assert sug_row is not None
    formula = json.loads(str(sug_row["formula_json"]))
    assert formula["cross_promo"]["target_workspace_id"] == ws_tgt
    assert formula["cross_promo"]["target_name"] == "Kênh Đích B"


def test_cross_promo_caption_lines_per_platform_and_trimming(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_cp_cap", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(paths.db_file, name="Kênh Nguồn C", niche="Ẩm thực")
    ws_tgt = create_workspace(paths.db_file, name="Bếp Nhà Xinh", niche="Nấu ăn")

    upsert_account(
        paths,
        platform="facebook",
        external_id="fb_tgt_c",
        name="FB Bếp",
        access_token="tok_fb",
        workspace_id=ws_tgt,
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE accounts SET profile_url = 'https://facebook.com/bepnhaxinh' WHERE workspace_id = ? AND platform = 'facebook'",
            (ws_tgt,),
        )
    upsert_account(
        paths,
        platform="tiktok",
        external_id="tt_tgt_c",
        name="TT Bếp",
        access_token="tok_tt",
        workspace_id=ws_tgt,
    )

    long_text = "Mẹo nấu ăn cực nhanh mỗi sáng cho gia đình bận rộn " * 15
    captions = {
        "facebook": {"text": "Xem mẹo bếp mỗi ngày!", "hashtags": ["#nauan"]},
        "tiktok": {"text": "Mẹo hay hôm nay", "hashtags": ["#bep"]},
        "threads": {"text": long_text, "hashtags": ["#amthuc"]},
    }
    formula = {
        "formula": "cross-promo",
        "cross_promo": {
            "id": 1,
            "target_workspace_id": ws_tgt,
            "target_name": "Bếp Nhà Xinh",
        },
    }
    with get_conn(paths.db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Cross promo', ?, 'accepted', 'growth')",
                (ws_src, json.dumps(formula, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, captions_json) VALUES (?, ?, 'scheduled', '{}', ?)",
                (ws_src, sid, json.dumps(captions, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
    v_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert v_row is not None

    # 1. Facebook (clickable + profile_url) -> full link line
    fb_cap = build_publish_caption(paths, v_row, "facebook")
    assert "👉 Theo dõi Bếp Nhà Xinh: https://facebook.com/bepnhaxinh" in fb_cap

    # 2. TikTok (non-clickable) -> search prompt on TikTok
    tt_cap = build_publish_caption(paths, v_row, "tiktok")
    assert "👉 Tìm kênh Bếp Nhà Xinh trên TikTok" in tt_cap

    # 3. Threads without target Threads account -> NO cross-promo line
    th_no_acc = build_publish_caption(paths, v_row, "threads")
    assert "Bếp Nhà Xinh" not in th_no_acc

    # 4. Add Threads account on target -> <= 500 chars and preserves cross-promo line even with long body
    upsert_account(
        paths,
        platform="threads",
        external_id="th_tgt_c",
        name="TH Bếp",
        access_token="tok_th",
        workspace_id=ws_tgt,
    )
    th_with_acc = build_publish_caption(paths, v_row, "threads")
    assert len(th_with_acc) <= 500
    assert "👉 Theo dõi Bếp Nhà Xinh:" in th_with_acc or "👉 Tìm kênh Bếp Nhà Xinh trên Threads" in th_with_acc

    # 5. format_platform_caption remains unchanged (P4 pitfall 8)
    raw_fb = format_platform_caption(v_row, "facebook")
    assert "👉" not in raw_fb
