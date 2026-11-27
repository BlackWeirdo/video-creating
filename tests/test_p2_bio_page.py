"""Real SQLite + in-process R2 uploader + FastAPI TestClient tests for WP-2.4 static bio pages (no mocks)."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.offers import create_offer
from videocreator.posting.accounts import upsert_account
from videocreator.posting.base import PostResult
from videocreator.posting.publish import publish_due_posts
from videocreator.posting.service import schedule_approved_video
from videocreator.scheduler import AppScheduler
from videocreator.tracking.bio_page import publish_bio_page, render_bio_html
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
CLIP_PORTRAIT = SAMPLES_DIR / "clip1_6s.mp4"


class InProcessBioUploader:
    """In-process R2 object uploader recording `(key, data, content_type)`."""

    def __init__(self, public_base: str = "https://cdn.example.com") -> None:
        self.public_base = public_base.rstrip("/")
        self.uploads: list[tuple[str, bytes, str]] = []

    def __call__(self, key: str, data: bytes, content_type: str) -> str:
        self.uploads.append((key, data, content_type))
        return f"{self.public_base}/{key}"


class InProcessSocialPoster:
    def __init__(self, platform: str) -> None:
        self.platform = platform
        self.published: list[tuple[int, str]] = []

    def publish(
        self,
        account: dict[str, Any],
        video_url: str,
        video_path: Path,
        caption: str,
        post: dict[str, Any],
    ) -> PostResult:
        self.published.append((int(post["id"]), caption))
        return PostResult(
            status="posted",
            external_post_id=f"{self.platform}_{post['id']}",
            permalink=f"https://example.com/{self.platform}/{post['id']}",
        )


def test_render_bio_html_escapes_xss_drops_javascript_urls_and_excludes_clickable_platforms(
    tmp_path: Path,
) -> None:
    ws = {
        "name": 'Kênh <script>alert("xss")</script>',
        "niche": 'Mỹ phẩm <img src=x onerror=alert(1)>',
    }
    links = [
        {
            "sub_id": "vc1p2",
            "platform": "tiktok",
            "title": 'Son dưỡng <b>chính hãng</b> <script>evil()</script>',
            "tracked_url": "https://shope.ee/son-duong?sub=vc1p2",
        },
        {
            "sub_id": "vc1p3",
            "platform": "instagram",
            "title": "Link độc hại bị loại bỏ",
            "tracked_url": "javascript:alert('pwned')",
        },
    ]
    html_out = render_bio_html(ws, links)
    assert '<meta name="viewport"' in html_out
    assert "<script" not in html_out.lower()
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_out
    assert "&lt;script&gt;evil()&lt;/script&gt;" in html_out
    assert "javascript:" not in html_out.lower()
    assert "Link độc hại bị loại bỏ" not in html_out
    assert 'href="https://shope.ee/son-duong?sub=vc1p2"' in html_out

    # Also verify `publish_bio_page` excludes clickable platforms (`facebook`, `threads`)
    app = create_app(data_dir=tmp_path / "data_filter", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Lọc Nền Tảng", niche="Đồ da")
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Ví Da Bò Thật",
        kind="affiliate",
        affiliate_url="https://shope.ee/vi-da?sub={sub_id}",
    )
    acc_fb = upsert_account(
        paths, platform="facebook", external_id="fb_b", name="FB", access_token="t1", workspace_id=ws_id
    )
    acc_tt = upsert_account(
        paths, platform="tiktok", external_id="tt_b", name="TT", access_token="t2", workspace_id=ws_id
    )

    now_dt = datetime(2026, 11, 27, 9, 0, 0, tzinfo=timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    with get_conn(paths.db_file) as conn:
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, plan_json) VALUES (?, 'posted', ?)",
                (ws_id, json.dumps({"title": "Ví Da Nam Thủ Công"}, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        p_fb = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)",
                (vid, acc_fb, now_iso, now_iso),
            ).lastrowid
            or 0
        )
        p_tt = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)",
                (vid, acc_tt, now_iso, now_iso),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO tracked_links (workspace_id, offer_id, post_id, video_id, platform, kind, target_url, tracked_url, sub_id)
            VALUES
                (?, ?, ?, ?, 'facebook', 'affiliate', 'https://shope.ee/fb', 'https://shope.ee/fb?sub=vc2p1', ?),
                (?, ?, ?, ?, 'tiktok', 'affiliate', 'https://shope.ee/tt', 'https://shope.ee/tt?sub=vc2p2', ?)
            """,
            (ws_id, offer["id"], p_fb, vid, f"vc{ws_id}p{p_fb}", ws_id, offer["id"], p_tt, vid, f"vc{ws_id}p{p_tt}"),
        )

    uploader = InProcessBioUploader()
    res = publish_bio_page(paths, ws_id, uploader=uploader, now_dt=now_dt)
    assert res["changed"] is True
    uploaded_html = uploader.uploads[0][1].decode("utf-8")
    assert f"vc{ws_id}p{p_tt}" in uploaded_html
    assert f"vc{ws_id}p{p_fb}" not in uploaded_html


def test_publish_bio_page_hash_dedupe_stable_key_and_unconfigured_r2_graceful_handling(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_bio", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Trà Đạo", niche="Trà")

    # 1. No links yet and never published -> returns `changed=False, url=""` without calling uploader
    uploader = InProcessBioUploader()
    empty_res = publish_bio_page(paths, ws_id, uploader=uploader)
    assert empty_res == {"changed": False, "url": ""}
    assert uploader.uploads == []

    # 2. Manual API publish (`force=True`) when R2 is NOT configured -> HTTP 400 with clear message
    with TestClient(app) as client:
        r2_err = client.post(f"/api/v1/workspaces/{ws_id}/bio-page/publish")
        assert r2_err.status_code == 400
        assert "Cloudflare R2" in r2_err.json()["detail"]

    # Seed 1 posted TikTok link
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Ấm Tử Sa Nghi Hưng",
        kind="own",
        source_url="https://tradao.example.com/am-tu-sa",
    )
    acc_tt = upsert_account(
        paths, platform="tiktok", external_id="tt_tra", name="TT Trà", access_token="t1", workspace_id=ws_id
    )
    now_dt = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    with get_conn(paths.db_file) as conn:
        vid1 = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, plan_json) VALUES (?, 'posted', ?)",
                (ws_id, json.dumps({"title": "Cách Dưỡng Ấm Tử Sa"}, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        p1 = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)",
                (vid1, acc_tt, now_iso, now_iso),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO tracked_links (workspace_id, offer_id, post_id, video_id, platform, kind, target_url, tracked_url, sub_id)
            VALUES (?, ?, ?, ?, 'tiktok', 'utm', 'https://tradao.example.com/am-tu-sa', 'https://tradao.example.com/am-tu-sa?utm_content=vc2p1', ?)
            """,
            (ws_id, offer["id"], p1, vid1, f"vc{ws_id}p{p1}"),
        )

    # Hourly scheduler tick with unconfigured R2 must NOT crash!
    sched = AppScheduler(paths)
    asyncio.run(sched._tick_bio_pages())

    # 3. Call 1 with in-process uploader -> uploads once, creates fixed key `bio/<slug>-<12hex>.html`
    r1 = publish_bio_page(paths, ws_id, uploader=uploader, now_dt=now_dt)
    assert r1["changed"] is True
    assert len(uploader.uploads) == 1
    first_key, _, first_ctype = uploader.uploads[0]
    assert first_ctype == "text/html; charset=utf-8"
    assert re.match(r"^bio/kenh-tra-dao-[0-9a-f]{12}\.html$", first_key)

    # Call 2 with unchanged data -> skips upload (`len(uploads) == 1`), keeps exact same `bio_key`!
    r2 = publish_bio_page(paths, ws_id, uploader=uploader, now_dt=now_dt + timedelta(minutes=10))
    assert r2["changed"] is False
    assert r2["url"] == r1["url"]
    assert r2["bio_key"] == first_key
    assert len(uploader.uploads) == 1

    # Add a second posted link on Instagram -> uploads a second time, STILL reusing the exact same `bio_key`!
    acc_ig = upsert_account(
        paths,
        platform="instagram",
        external_id="ig_tra",
        name="IG Trà",
        access_token="t2",
        workspace_id=ws_id,
    )
    later_iso = (now_dt + timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with get_conn(paths.db_file) as conn:
        p2 = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)",
                (vid1, acc_ig, later_iso, later_iso),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO tracked_links (workspace_id, offer_id, post_id, video_id, platform, kind, target_url, tracked_url, sub_id)
            VALUES (?, ?, ?, ?, 'instagram', 'utm', 'https://tradao.example.com/am-tu-sa', 'https://tradao.example.com/am-tu-sa?utm_content=vc2p2', ?)
            """,
            (ws_id, offer["id"], p2, vid1, f"vc{ws_id}p{p2}"),
        )

    r3 = publish_bio_page(paths, ws_id, uploader=uploader, now_dt=now_dt + timedelta(minutes=20))
    assert r3["changed"] is True
    assert r3["bio_key"] == first_key
    assert len(uploader.uploads) == 2


def test_end_to_end_tiktok_publish_populates_bio_page_then_next_tiktok_post_includes_sub_id(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_e2e_bio", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Skincare", niche="Skincare")
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Serum Vitamin C",
        kind="affiliate",
        affiliate_url="https://shope.ee/vit-c?sub={sub_id}",
    )
    acc_tt = upsert_account(
        paths, platform="tiktok", external_id="tt_skin", name="TT Skin", access_token="t1", workspace_id=ws_id
    )

    for idx in (1, 2):
        dest = paths.media_dir / "output" / f"bio_v{idx}.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_PORTRAIT, dest)

    caps = {"tiktok": {"text": "Da sáng đều màu sau 2 tuần", "hashtags": ["#skincare"]}}
    with get_conn(paths.db_file) as conn:
        s1 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo 1', 'accepted', 'promo', ?)",
                (ws_id, offer["id"]),
            ).lastrowid
            or 0
        )
        s2 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo 2', 'accepted', 'promo', ?)",
                (ws_id, offer["id"]),
            ).lastrowid
            or 0
        )
        v1 = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/bio_v1.mp4', ?)",
                (ws_id, s1, json.dumps(caps, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        v2 = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', 'output/bio_v2.mp4', ?)",
                (ws_id, s2, json.dumps(caps, ensure_ascii=False)),
            ).lastrowid
            or 0
        )

    base_dt = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
    sched_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    tt_poster = InProcessSocialPoster("tiktok")
    bio_uploader = InProcessBioUploader()

    # 1. First TikTok post publishes -> triggers `publish_bio_page` automatically after `posted`!
    pids_1 = schedule_approved_video(
        paths.db_file, v1, account_ids=[acc_tt], scheduled_at_iso=sched_iso
    )
    publish_due_posts(
        paths,
        poster_overrides={"tiktok": tt_poster},
        bio_uploader=bio_uploader,
        now_dt=base_dt + timedelta(seconds=10),
    )
    assert len(bio_uploader.uploads) == 1
    cp_after_1 = query_one(
        paths.db_file,
        "SELECT bio_url FROM channel_profiles WHERE workspace_id = ?",
        (ws_id,),
    )
    assert cp_after_1 is not None and str(cp_after_1["bio_url"]).startswith("https://cdn.example.com/bio/")

    # 2. Second TikTok post now sees `channel_profiles.bio_url` -> caption includes `"🔗 Link ở bio — mã <sub_id>"`!
    pids_2 = schedule_approved_video(
        paths.db_file, v2, account_ids=[acc_tt], scheduled_at_iso=sched_iso
    )
    publish_due_posts(
        paths,
        poster_overrides={"tiktok": tt_poster},
        bio_uploader=bio_uploader,
        now_dt=base_dt + timedelta(seconds=20),
    )
    second_caption = tt_poster.published[-1][1]
    assert "http" not in second_caption
    assert f"🔗 Link ở bio — mã vc{ws_id}p{pids_2[0]}" in second_caption
    assert len(bio_uploader.uploads) == 2
    latest_bio_html = bio_uploader.uploads[-1][1].decode("utf-8")
    assert f"vc{ws_id}p{pids_1[0]}" in latest_bio_html
    assert f"vc{ws_id}p{pids_2[0]}" in latest_bio_html
