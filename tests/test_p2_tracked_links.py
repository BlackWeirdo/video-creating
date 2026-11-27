"""Real SQLite + in-process poster tests for WP-2.1 per-post tracked links and publish captions (no mocks)."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.campaigns.crud import create_campaign
from videocreator.config import AffiliateNetworkConfig, Settings, load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer
from videocreator.posting.accounts import upsert_account
from videocreator.posting.base import PostResult
from videocreator.posting.captions import build_manual_bundle_zip, format_platform_caption
from videocreator.posting.publish import publish_due_posts
from videocreator.posting.service import schedule_approved_video
from videocreator.tracking.links import build_tracked_url, ensure_tracked_link
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
CLIP_PORTRAIT = SAMPLES_DIR / "clip1_6s.mp4"


class InProcessRecordingPoster:
    def __init__(self, platform: str) -> None:
        self.platform = platform
        self.published: list[tuple[str, str]] = []

    def publish(
        self,
        account: dict[str, Any],
        video_url: str,
        video_path: Path,
        caption: str,
        post: dict[str, Any],
    ) -> PostResult:
        self.published.append((str(account["external_id"]), caption))
        return PostResult(
            status="posted",
            external_post_id=f"{self.platform}_{post['id']}",
            permalink=f"https://example.com/{self.platform}/{post['id']}",
        )


def test_build_tracked_url_utm_override_placeholder_and_network_param() -> None:
    settings = Settings()
    settings.affiliate.networks["shopee"] = AffiliateNetworkConfig(sub_id_param="sub_id1")

    # 1. Own offer: preserves existing query params, overwrites colliding utm_* params, keeps fragment
    own_offer = {
        "kind": "own",
        "source_url": "https://shop.example.com/sp?color=silver&utm_source=old&utm_content=stale#buy",
        "affiliate_url": "",
        "network": "",
    }
    kind, tracked_own, attr_own = build_tracked_url(
        own_offer,
        sub_id="vc2p15",
        platform="facebook",
        campaign_slug="c3-chien-dich-he",
        settings=settings,
    )
    assert kind == "utm"
    assert attr_own is True
    assert "color=silver" in tracked_own
    assert "utm_source=old" not in tracked_own
    assert "utm_content=stale" not in tracked_own
    assert "utm_source=facebook" in tracked_own
    assert "utm_medium=social" in tracked_own
    assert "utm_campaign=c3-chien-dich-he" in tracked_own
    assert "utm_content=vc2p15" in tracked_own
    assert tracked_own.endswith("#buy")

    # 2. Affiliate offer with literal `{sub_id}` and URL-encoded `%7Bsub_id%7D`
    aff_literal = {
        "kind": "affiliate",
        "source_url": "",
        "affiliate_url": "https://shope.ee/abc?sub={sub_id}&tag=1",
        "network": "other",
    }
    k_lit, u_lit, a_lit = build_tracked_url(
        aff_literal,
        sub_id="vc1p9",
        platform="threads",
        campaign_slug="offer4",
        settings=settings,
    )
    assert (k_lit, u_lit, a_lit) == (
        "affiliate",
        "https://shope.ee/abc?sub=vc1p9&tag=1",
        True,
    )

    aff_encoded = {
        "kind": "affiliate",
        "source_url": "",
        "affiliate_url": "https://shope.ee/xyz?s=%7Bsub_id%7D",
        "network": "other",
    }
    _, u_enc, a_enc = build_tracked_url(
        aff_encoded,
        sub_id="vc1p10",
        platform="facebook",
        campaign_slug="offer4",
        settings=settings,
    )
    assert u_enc == "https://shope.ee/xyz?s=vc1p10"
    assert a_enc is True

    # 3. Affiliate offer without placeholder, matching configured network `sub_id_param` (case-insensitive)
    aff_net = {
        "kind": "affiliate",
        "source_url": "",
        "affiliate_url": "https://s.shopee.vn/item123?aff_sid=me",
        "network": "  Shopee ",
    }
    _, u_net, a_net = build_tracked_url(
        aff_net,
        sub_id="vc3p22",
        platform="facebook",
        campaign_slug="offer7",
        settings=settings,
    )
    assert a_net is True
    assert "aff_sid=me" in u_net
    assert "sub_id1=vc3p22" in u_net

    # 4. Affiliate offer with neither placeholder nor configured `sub_id_param` -> attributable=False, URL unchanged
    aff_plain = {
        "kind": "affiliate",
        "source_url": "",
        "affiliate_url": "https://lazada.vn/aff/plain-link",
        "network": "lazada",
    }
    _, u_plain, a_plain = build_tracked_url(
        aff_plain,
        sub_id="vc3p23",
        platform="facebook",
        campaign_slug="offer8",
        settings=settings,
    )
    assert a_plain is False
    assert u_plain == "https://lazada.vn/aff/plain-link"


def test_ensure_tracked_link_per_post_distinct_sub_ids_and_idempotent_retry(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_distinct", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng")

    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Nồi Chiên Hơi Nước",
        kind="own",
        source_url="https://giadung.example.com/noi-chien",
    )
    camp = create_campaign(
        paths.db_file,
        ws_id,
        name="Chiến dịch Nồi Chiên Mùa Thu",
        offer_id=offer["id"],
    )

    acc_fb_1 = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_page_1",
        name="FB Page 1",
        access_token="tok_1",
        workspace_id=ws_id,
    )
    acc_fb_2 = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_page_2",
        name="FB Page 2",
        access_token="tok_2",
        workspace_id=ws_id,
    )

    with get_conn(paths.db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo nồi chiên', 'accepted', 'promo', ?)",
                (ws_id, offer["id"]),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/v_fb.mp4', '{}')",
                (ws_id, sid),
            ).lastrowid
            or 0
        )
        conn.execute(
            "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id, video_id) VALUES (?, ?, 'promo', 'scheduled', ?, ?)",
            (camp["id"], ws_id, sid, vid),
        )

    post_ids = schedule_approved_video(
        paths.db_file,
        vid,
        account_ids=[acc_fb_1, acc_fb_2],
        scheduled_at_iso="2026-11-27T08:00:00Z",
    )
    assert len(post_ids) == 2

    video_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert video_row is not None
    p1 = query_one(
        paths.db_file,
        "SELECT p.*, a.platform FROM posts p JOIN accounts a ON p.account_id = a.id WHERE p.id = ?",
        (post_ids[0],),
    )
    p2 = query_one(
        paths.db_file,
        "SELECT p.*, a.platform FROM posts p JOIN accounts a ON p.account_id = a.id WHERE p.id = ?",
        (post_ids[1],),
    )
    assert p1 is not None and p2 is not None

    link_1 = ensure_tracked_link(paths, p1, video_row)
    link_2 = ensure_tracked_link(paths, p2, video_row)
    assert link_1 is not None and link_2 is not None
    assert link_1["sub_id"] == f"vc{ws_id}p{post_ids[0]}"
    assert link_2["sub_id"] == f"vc{ws_id}p{post_ids[1]}"
    assert link_1["sub_id"] != link_2["sub_id"]
    assert f"utm_campaign=c{camp['id']}-chien-dich-noi-chien-mua-thu" in link_1["tracked_url"]

    # Calling a second time on retry returns the exact same row without creating duplicates
    link_1_again = ensure_tracked_link(paths, p1, video_row)
    assert link_1_again == link_1
    assert len(query_all(paths.db_file, "SELECT id FROM tracked_links")) == 2


def test_publish_due_posts_platform_captions_threads_truncation_bio_code_and_growth_skip(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_pub", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Thời Trang", niche="Thời trang")

    offer_aff = create_offer(
        paths.db_file,
        ws_id,
        name="Áo Khoác Gió Chống Tia UV",
        kind="affiliate",
        affiliate_url="https://shope.ee/ao-khoac?sub={sub_id}",
        network="shopee",
    )
    offer_unattr = create_offer(
        paths.db_file,
        ws_id,
        name="Túi Vải Canvas Không Placeholder",
        kind="affiliate",
        affiliate_url="https://shope.ee/tui-canvas-plain",
        network="shopee",
    )

    # Verify /api/v1/offers exposes `attributable: bool` accurately
    with TestClient(app) as client:
        res_offers = client.get(f"/api/v1/offers?workspace_id={ws_id}").json()["offers"]
        by_id = {o["id"]: o for o in res_offers}
        assert by_id[offer_aff["id"]]["attributable"] is True
        assert by_id[offer_unattr["id"]]["attributable"] is False

        cfg = load_settings(paths.config_file)
        cfg.affiliate.networks["shopee"] = AffiliateNetworkConfig(sub_id_param="sub_id1")
        save_settings(paths.config_file, cfg)

        res_offers_after = client.get(f"/api/v1/offers?workspace_id={ws_id}").json()["offers"]
        assert {o["id"]: o for o in res_offers_after}[offer_unattr["id"]]["attributable"] is True

    acc_fb = upsert_account(
        paths, platform="facebook", external_id="fb_1", name="FB", access_token="t1", workspace_id=ws_id
    )
    acc_tt = upsert_account(
        paths, platform="tiktok", external_id="tt_1", name="TT", access_token="t2", workspace_id=ws_id
    )
    acc_th = upsert_account(
        paths, platform="threads", external_id="th_1", name="TH", access_token="t3", workspace_id=ws_id
    )

    for idx in (1, 2, 3):
        dest = paths.media_dir / "output" / f"vid_{idx}.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)

    long_threads_text = "Áo khoác chống nắng siêu nhẹ thoáng khí " * 20  # > 750 chars
    promo_captions = {
        "facebook": {"text": "Săn ngay áo khoác chống UV siêu mát!", "hashtags": ["#thoitrang", "#uv"]},
        "tiktok": {"text": "Mặc đi nắng cực mát luôn mọi người ơi!", "hashtags": ["#tiktokfashion"]},
        "threads": {"text": long_threads_text, "hashtags": ["#uvcoat"]},
    }
    growth_captions = {
        "facebook": {"text": "3 mẹo phối màu quần áo tôn dáng", "hashtags": ["#meophoimau"]},
        "tiktok": {"text": "3 mẹo phối đồ cực nhanh", "hashtags": ["#tips"]},
    }

    with get_conn(paths.db_file) as conn:
        sug_promo_1 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo 1', 'accepted', 'promo', ?)",
                (ws_id, offer_aff["id"]),
            ).lastrowid
            or 0
        )
        sug_promo_2 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo 2 có bio', 'accepted', 'promo', ?)",
                (ws_id, offer_aff["id"]),
            ).lastrowid
            or 0
        )
        sug_growth = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Growth thuần', 'accepted', 'growth', NULL)",
                (ws_id,),
            ).lastrowid
            or 0
        )
        vid_promo_no_bio = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/vid_1.mp4', ?)",
                (ws_id, sug_promo_1, json.dumps(promo_captions, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        vid_promo_with_bio = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/vid_2.mp4', ?)",
                (ws_id, sug_promo_2, json.dumps(promo_captions, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        vid_growth = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/vid_3.mp4', ?)",
                (ws_id, sug_growth, json.dumps(growth_captions, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    base_dt = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
    sched_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Batch 1: `bio_url` is empty -> FB & Threads get clickable URL, TikTok gets NO link/bio line, Growth gets NO tracked_links
    pids_b1 = schedule_approved_video(
        paths.db_file,
        vid_promo_no_bio,
        account_ids=[acc_fb, acc_tt, acc_th],
        scheduled_at_iso=sched_iso,
    )
    pids_growth = schedule_approved_video(
        paths.db_file,
        vid_growth,
        account_ids=[acc_fb, acc_tt],
        scheduled_at_iso=sched_iso,
    )

    fb_poster = InProcessRecordingPoster("facebook")
    tt_poster = InProcessRecordingPoster("tiktok")
    th_poster = InProcessRecordingPoster("threads")

    processed_1 = publish_due_posts(
        paths,
        poster_overrides={"facebook": fb_poster, "tiktok": tt_poster, "threads": th_poster},
        r2_uploader=lambda _p: ("videos/k.mp4", "https://cdn.example.com/videos/k.mp4"),
        now_dt=base_dt + timedelta(seconds=10),
    )
    assert processed_1 == 5

    # Facebook promo post contains tracked URL
    fb_promo_cap = fb_poster.published[0][1]
    assert f"🔗 https://shope.ee/ao-khoac?sub=vc{ws_id}p{pids_b1[0]}" in fb_promo_cap
    assert "#thoitrang #uv" in fb_promo_cap

    # TikTok promo post when bio_url is empty contains NO http URL and NO bio reference
    tt_no_bio_cap = tt_poster.published[0][1]
    assert "http" not in tt_no_bio_cap
    assert "Link ở bio" not in tt_no_bio_cap
    assert tt_no_bio_cap == "Mặc đi nắng cực mát luôn mọi người ơi!\n\n#tiktokfashion #quangcao #affiliate"

    # Threads promo post <= 500 chars, truncated body with `…`, tracked link and hashtag intact!
    th_cap = th_poster.published[0][1]
    assert len(th_cap) <= 500
    assert "…" in th_cap
    assert f"🔗 https://shope.ee/ao-khoac?sub=vc{ws_id}p{pids_b1[2]}" in th_cap
    assert th_cap.endswith("#uvcoat")

    # Growth video produced zero `tracked_links` rows
    growth_links = query_all(
        paths.db_file,
        "SELECT * FROM tracked_links WHERE video_id = ?",
        (vid_growth,),
    )
    assert growth_links == []
    assert len(pids_growth) == 2

    # Manual bundle and `format_platform_caption` remain untouched (no tracked link injected)
    v_promo_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_promo_no_bio,))
    assert v_promo_row is not None
    assert "shope.ee" not in format_platform_caption(v_promo_row, "facebook")
    bundle_zip = build_manual_bundle_zip(paths, vid_promo_no_bio)
    assert bundle_zip.exists()

    # Batch 2: Channel has `bio_url` -> TikTok promo post includes `"🔗 Link ở bio — mã <sub_id>"` and NO http URL!
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO channel_profiles (workspace_id, bio_url) VALUES (?, 'https://cdn.example.com/bio/thoi-trang.html')",
            (ws_id,),
        )

    tt_poster.published.clear()
    pids_b2 = schedule_approved_video(
        paths.db_file,
        vid_promo_with_bio,
        account_ids=[acc_tt],
        scheduled_at_iso=sched_iso,
    )
    processed_2 = publish_due_posts(
        paths,
        poster_overrides={"facebook": fb_poster, "tiktok": tt_poster, "threads": th_poster},
        r2_uploader=lambda _p: ("videos/k2.mp4", "https://cdn.example.com/videos/k2.mp4"),
        now_dt=base_dt + timedelta(seconds=20),
    )
    assert processed_2 == 1
    tt_with_bio_cap = tt_poster.published[0][1]
    assert "http" not in tt_with_bio_cap
    assert f"🔗 Link ở bio — mã vc{ws_id}p{pids_b2[0]}" in tt_with_bio_cap
    assert tt_with_bio_cap.endswith("#tiktokfashion #quangcao #affiliate")
