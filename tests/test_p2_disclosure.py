"""Real SQLite tests for WP-2.7 public ad/affiliate & AI-generated disclosure labels (D24, D25, D7, no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.offers import create_offer
from videocreator.posting.captions import build_publish_caption, format_platform_caption
from videocreator.tracking import disclosure_for_video, video_uses_ai_visuals
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_footage_shot(db_file: Path, ws_id: int, tag_list: list[str] | None = None) -> int:
    with get_conn(db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, 'footage/real.mp4', 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_ft_{ws_id}_{len(tag_list or [])}"),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Cảnh quay thật', ?, 1, 9)",
                (fid, json.dumps(tag_list or ["closeup"])),
            ).lastrowid
            or 0
        )


def _seed_asset_shot(
    db_file: Path,
    ws_id: int,
    *,
    meta: dict,
    tags: list[str] | None = None,
    suffix: str,
) -> int:
    with get_conn(db_file) as conn:
        aid = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (?, 'broll', ?, 4.0, ?)",
                (ws_id, f"assets/{suffix}.mp4", json.dumps(meta, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Cảnh asset', ?, 0, 8)",
                (aid, json.dumps(tags or [])),
            ).lastrowid
            or 0
        )


def _seed_video(
    db_file: Path,
    ws_id: int,
    *,
    shot_ids: list[int],
    content_kind: str = "growth",
    offer_id: int | None = None,
    captions: dict | None = None,
    ai_generated_product: bool = False,
) -> dict:
    plan: dict = {
        "title": "Video Kiểm Nhãn",
        "shots": [{"shot_id": sid, "start_s": 0.0, "end_s": 3.0} for sid in shot_ids],
        "captions": captions
        or {
            "facebook": {"text": "Đánh giá chi tiết sau 2 tuần dùng thử.", "hashtags": ["#review"]},
            "threads": {"text": "Tóm tắt trải nghiệm thực tế sau 2 tuần.", "hashtags": ["#review"]},
        },
    }
    if ai_generated_product:
        plan["ai_generated_product"] = True

    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, 'Đề xuất test nhãn', '{}', 'accepted', ?, ?)",
                (ws_id, content_kind, offer_id),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'scheduled', ?)",
                (ws_id, sid, json.dumps(plan, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
    row = query_one(db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert row is not None
    return row


def test_promo_affiliate_with_muse_adds_3_hashtags_on_facebook_and_text_label_on_threads(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_disc_promo", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Affiliate AI", niche="Công nghệ")

    offer_aff = create_offer(
        paths.db_file,
        ws_id,
        name="Bàn Phím Cơ Không Dây",
        kind="affiliate",
        affiliate_url="https://shope.ee/keyb?sub={sub_id}",
    )
    muse_shot = _seed_asset_shot(
        paths.db_file, ws_id, meta={"source": "muse", "task_id": 11}, suffix="muse1"
    )
    v_row = _seed_video(
        paths.db_file,
        ws_id,
        shot_ids=[muse_shot],
        content_kind="promo",
        offer_id=offer_aff["id"],
    )

    assert video_uses_ai_visuals(paths.db_file, int(v_row["id"])) is True
    assert disclosure_for_video(paths, v_row) == {
        "is_ad": True,
        "is_affiliate": True,
        "uses_ai": True,
    }

    tracked = {"tracked_url": "https://shope.ee/keyb?sub=vc2p1", "sub_id": "vc2p1"}

    # Facebook: has all 3 disclosure hashtags (`#quangcao`, `#affiliate`, `#AIgenerated`)
    fb_cap = build_publish_caption(paths, v_row, "facebook", tracked_link=tracked)
    assert "🔗 https://shope.ee/keyb?sub=vc2p1" in fb_cap
    assert "#quangcao" in fb_cap
    assert "#affiliate" in fb_cap
    assert "#AIgenerated" in fb_cap
    assert "Quảng cáo · Có nội dung AI" not in fb_cap

    # Threads: has text line `"Quảng cáo · Có nội dung AI"` between link and hashtag, NO disclosure hashtags!
    th_cap = build_publish_caption(paths, v_row, "threads", tracked_link=tracked)
    assert "🔗 https://shope.ee/keyb?sub=vc2p1\n\nQuảng cáo · Có nội dung AI\n\n#review" in th_cap
    assert "#quangcao" not in th_cap
    assert "#affiliate" not in th_cap
    assert "#AIgenerated" not in th_cap

    # `format_platform_caption` (used by Telegram & manual bundle) remains untouched (Trap #1)
    manual_fb = format_platform_caption(v_row, "facebook")
    assert "#quangcao" not in manual_fb
    assert "#AIgenerated" not in manual_fb


def test_growth_footage_vs_ai_broll_vs_backdrop_and_text_card(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_disc_visuals", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Kiểm Cảnh AI", niche="Đời sống")

    real_shot = _seed_footage_shot(paths.db_file, ws_id, ["closeup", "broll"])
    ai_broll_shot = _seed_asset_shot(
        paths.db_file,
        ws_id,
        meta={"kind": "veo"},
        tags=["ai_broll", "ambient"],
        suffix="aibroll",
    )
    backdrop_shot = _seed_asset_shot(
        paths.db_file,
        ws_id,
        meta={"studio_backdrop": True, "source": "muse"},
        tags=["ai_broll"],
        suffix="backdrop",
    )
    text_card_shot = _seed_asset_shot(
        paths.db_file,
        ws_id,
        meta={"text_card": True},
        suffix="textcard",
    )

    # 1. Growth 100% footage -> adds nothing
    v_footage = _seed_video(paths.db_file, ws_id, shot_ids=[real_shot], content_kind="growth")
    assert video_uses_ai_visuals(paths.db_file, int(v_footage["id"])) is False
    fb_footage = build_publish_caption(paths, v_footage, "facebook")
    th_footage = build_publish_caption(paths, v_footage, "threads")
    assert fb_footage == "Đánh giá chi tiết sau 2 tuần dùng thử.\n\n#review"
    assert th_footage == "Tóm tắt trải nghiệm thực tế sau 2 tuần.\n\n#review"

    # 2. Growth with `ai_broll` shot -> only AI hashtag on Facebook, `"Có nội dung AI"` on Threads
    v_ai_broll = _seed_video(
        paths.db_file, ws_id, shot_ids=[real_shot, ai_broll_shot], content_kind="growth"
    )
    assert video_uses_ai_visuals(paths.db_file, int(v_ai_broll["id"])) is True
    fb_ai = build_publish_caption(paths, v_ai_broll, "facebook")
    assert "#AIgenerated" in fb_ai
    assert "#quangcao" not in fb_ai
    assert "#affiliate" not in fb_ai
    th_ai = build_publish_caption(paths, v_ai_broll, "threads")
    assert "Có nội dung AI" in th_ai
    assert "Quảng cáo" not in th_ai

    # 3. Video with ONLY `studio_backdrop` and `text_card` -> NO AI label!
    v_local_canvas = _seed_video(
        paths.db_file,
        ws_id,
        shot_ids=[backdrop_shot, text_card_shot],
        content_kind="growth",
    )
    assert video_uses_ai_visuals(paths.db_file, int(v_local_canvas["id"])) is False
    fb_canvas = build_publish_caption(paths, v_local_canvas, "facebook")
    assert "#AIgenerated" not in fb_canvas


def test_case_insensitive_hashtag_dedupe_and_threads_500_char_truncation_keeps_link_and_label(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_disc_dedupe_trim", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Cắt Caption", niche="Mỹ phẩm")

    offer_own = create_offer(
        paths.db_file,
        ws_id,
        name="Kem Dưỡng Ẩm B5",
        kind="own",
        source_url="https://mypham.vn/kem-b5",
    )
    muse_shot = _seed_asset_shot(
        paths.db_file, ws_id, meta={"source": "muse"}, suffix="muse_trim"
    )
    long_body = "Trải nghiệm thực tế chất kem thấm nhanh không nhờn rít suốt cả ngày dài. " * 10
    v_row = _seed_video(
        paths.db_file,
        ws_id,
        shot_ids=[muse_shot],
        content_kind="promo",
        offer_id=offer_own["id"],
        captions={
            "facebook": {
                "text": " Kem dưỡng phục hồi da.",
                "hashtags": ["#Skincare", "#QuangCao", "#aigenerated"],
            },
            "threads": {
                "text": long_body,
                "hashtags": ["#skincare"],
            },
        },
    )

    # 1. Existing `#QuangCao` and `#aigenerated` are NOT duplicated with `#quangcao` / `#AIgenerated`
    fb_cap = build_publish_caption(paths, v_row, "facebook")
    tag_line = fb_cap.splitlines()[-1]
    tokens = tag_line.split()
    assert sum(1 for t in tokens if t.lower() == "#quangcao") == 1
    assert "#QuangCao" in tokens
    assert sum(1 for t in tokens if t.lower() == "#aigenerated") == 1
    assert "#affiliate" not in fb_cap  # `own` offer has no `#affiliate`

    # 2. Threads caption <= 500 chars while preserving full tracked link AND `"Quảng cáo · Có nội dung AI"`
    tracked = {
        "tracked_url": "https://mypham.vn/kem-b5?utm_source=threads&utm_medium=social&utm_campaign=offer1&utm_content=vc2p9",
        "sub_id": "vc2p9",
    }
    th_cap = build_publish_caption(paths, v_row, "threads", tracked_link=tracked)
    assert len(th_cap) <= 500
    assert f"🔗 {tracked['tracked_url']}" in th_cap
    assert "Quảng cáo · Có nội dung AI" in th_cap
    assert th_cap.endswith("#skincare")
    assert "…" in th_cap
