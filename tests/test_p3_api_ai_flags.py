"""Real SQLite tests for WP-3.8 optional platform API AI disclosure flags (D22, no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from videocreator.config import load_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.catalog.offers import create_offer
from videocreator.paths import get_paths
from videocreator.posting.facebook import build_facebook_finish_data
from videocreator.posting.publish_outcomes import (
    inbox_message_text,
    tiktok_inbox_needs_ai_reminder,
)
from videocreator.posting.threads import build_threads_container_data
from videocreator.posting.tiktok import build_tiktok_direct_init_payload
from videocreator.posting.youtube import build_youtube_upload_metadata
from videocreator.tracking import disclosure_for_video, should_send_api_ai_flag
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_footage_shot(db_file: Path, ws_id: int) -> int:
    with get_conn(db_file) as conn:
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) "
                "VALUES (?, ?, 'footage/real.mp4', 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_ft_{ws_id}"),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) "
                "VALUES (?, 0, 0.0, 4.0, 'Cảnh quay thật', '[\"closeup\"]', 1, 9)",
                (fid,),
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
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) "
                "VALUES (?, 'broll', ?, 4.0, ?)",
                (ws_id, f"assets/{suffix}.mp4", json.dumps(meta, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, description, tags_json, has_product, quality) "
                "VALUES (?, 0, 0.0, 4.0, 'Cảnh asset', ?, 0, 8)",
                (aid, json.dumps(tags or [])),
            ).lastrowid
            or 0
        )


def _seed_video(
    db_file: Path,
    ws_id: int,
    *,
    shot_ids: list[int],
    offer_id: int | None = None,
    ai_generated_product: bool = False,
) -> dict:
    captions = {
        "tiktok": {"text": "Video kiểm tra nhãn AI", "hashtags": ["#review"]},
    }
    plan: dict = {
        "title": "Video Kiểm Nhãn API",
        "shots": [{"shot_id": sid, "start_s": 0.0, "end_s": 3.0} for sid in shot_ids],
        "captions": captions,
    }
    if ai_generated_product:
        plan["ai_generated_product"] = True

    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) "
                "VALUES (?, 'Đề xuất test API AI flag', '{}', 'accepted', ?, ?)",
                (ws_id, "promo" if offer_id else "growth", offer_id),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, captions_json) "
                "VALUES (?, ?, 'scheduled', ?, ?)",
                (
                    ws_id,
                    sid,
                    json.dumps(plan, ensure_ascii=False),
                    json.dumps(captions, ensure_ascii=False),
                ),
            ).lastrowid
            or 0
        )
    row = query_one(db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert row is not None
    return row


def _write_config(config_file: Path, *, api_ai_flags: bool, tiktok_mode: str = "inbox") -> None:
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f"[disclosure]\napi_ai_flags = {'true' if api_ai_flags else 'false'}\n\n"
        f"[tiktok]\nmode = \"{tiktok_mode}\"\n",
        encoding="utf-8",
    )


def _setup_videos(tmp_path: Path) -> tuple:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Kênh Nhãn AI API")

    real_shot = _seed_footage_shot(paths.db_file, ws_id)
    backdrop_shot = _seed_asset_shot(
        paths.db_file, ws_id, meta={"studio_backdrop": True, "source": "local"}, suffix="backdrop"
    )
    muse_shot = _seed_asset_shot(
        paths.db_file, ws_id, meta={"source": "muse"}, suffix="muse"
    )
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Sản phẩm Affiliate",
        kind="affiliate",
        affiliate_url="https://example.com/aff?sub={sub_id}",
    )

    ai_video = _seed_video(paths.db_file, ws_id, shot_ids=[muse_shot])
    non_ai_promo_video = _seed_video(
        paths.db_file, ws_id, shot_ids=[real_shot, backdrop_shot], offer_id=int(offer["id"])
    )
    return paths, ai_video, non_ai_promo_video


def test_api_ai_flags_disabled_by_default_keeps_legacy_payloads(tmp_path: Path) -> None:
    paths, ai_video, _ = _setup_videos(tmp_path)
    assert load_settings(paths.config_file).disclosure.api_ai_flags is False
    assert disclosure_for_video(paths, ai_video)["uses_ai"] is True

    ai_flag = should_send_api_ai_flag(paths, int(ai_video["id"]))
    assert ai_flag is False

    yt_meta = build_youtube_upload_metadata("Tiêu đề", "Mô tả", is_ai_generated=ai_flag)
    assert yt_meta == {
        "snippet": {"title": "Tiêu đề", "description": "Mô tả", "categoryId": "22"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    assert "containsSyntheticMedia" not in yt_meta["status"]

    th_data = build_threads_container_data(
        video_url="https://cdn.example/v.mp4", caption="Chữ", token="tok", is_ai_generated=ai_flag
    )
    assert th_data == {
        "media_type": "VIDEO",
        "video_url": "https://cdn.example/v.mp4",
        "text": "Chữ",
        "access_token": "tok",
    }
    assert "is_made_with_ai" not in th_data

    fb_data = build_facebook_finish_data(video_id="vid_1", caption="Mô tả", is_ai_generated=ai_flag)
    assert fb_data == {
        "video_id": "vid_1",
        "upload_phase": "finish",
        "video_state": "PUBLISHED",
        "description": "Mô tả",
    }
    assert "is_ai_generated" not in fb_data

    tt_payload = build_tiktok_direct_init_payload(
        caption="Mô tả", privacy_level="PUBLIC_TO_EVERYONE", video_size=4096, is_ai_generated=ai_flag
    )
    assert "is_aigc" not in tt_payload["post_info"]

    post_row = {"id": 91, "video_id": int(ai_video["id"]), "platform": "tiktok", "account_name": "Ken TT"}
    remind_ai = tiktok_inbox_needs_ai_reminder(paths, int(ai_video["id"]), video_row=ai_video)
    assert remind_ai is False
    msg = inbox_message_text(ai_video, post_row, remind_ai_label=remind_ai)
    assert "AI-generated content" not in msg


def test_api_ai_flags_enabled_with_ai_video_sets_platform_flags_and_inbox_reminder(
    tmp_path: Path,
) -> None:
    paths, ai_video, _ = _setup_videos(tmp_path)
    _write_config(paths.config_file, api_ai_flags=True, tiktok_mode="inbox")

    ai_vid_id = int(ai_video["id"])
    ai_flag = should_send_api_ai_flag(paths, ai_vid_id)
    assert ai_flag is True
    assert should_send_api_ai_flag(paths, None) is False

    yt_meta = build_youtube_upload_metadata("Tiêu đề", "Mô tả", is_ai_generated=ai_flag)
    assert yt_meta["status"]["containsSyntheticMedia"] is True
    assert "paidProductPlacementDetails" not in yt_meta

    th_data = build_threads_container_data(
        video_url="https://cdn.example/v.mp4", caption="Chữ", token="tok", is_ai_generated=ai_flag
    )
    assert th_data["is_made_with_ai"] == "true"

    fb_data = build_facebook_finish_data(video_id="vid_1", caption="Mô tả", is_ai_generated=ai_flag)
    assert fb_data["is_ai_generated"] == "true"

    tt_payload = build_tiktok_direct_init_payload(
        caption="Mô tả", privacy_level="PUBLIC_TO_EVERYONE", video_size=4096, is_ai_generated=ai_flag
    )
    assert tt_payload["post_info"]["is_aigc"] is True
    assert "brand_content_toggle" not in tt_payload["post_info"]
    assert "brand_organic_toggle" not in tt_payload["post_info"]

    # TikTok inbox mode reminds user in Telegram; direct mode does not
    post_row = {"id": 92, "video_id": ai_vid_id, "platform": "tiktok", "account_name": "Ken TT"}
    remind_ai = tiktok_inbox_needs_ai_reminder(paths, ai_vid_id, video_row=ai_video)
    assert remind_ai is True
    msg = inbox_message_text(ai_video, post_row, remind_ai_label=remind_ai)
    assert "Caption để dán:\nVideo kiểm tra nhãn AI\n\n#review" in msg
    assert "nhớ bật nhãn nội dung AI" in msg
    assert "AI-generated content" in msg

    _write_config(paths.config_file, api_ai_flags=True, tiktok_mode="direct")
    assert tiktok_inbox_needs_ai_reminder(paths, ai_vid_id, video_row=ai_video) is False


def test_api_ai_flags_enabled_without_ai_video_omits_all_flags_even_on_promo(tmp_path: Path) -> None:
    paths, _, non_ai_promo = _setup_videos(tmp_path)
    _write_config(paths.config_file, api_ai_flags=True, tiktok_mode="inbox")

    disc = disclosure_for_video(paths, non_ai_promo)
    assert disc == {"is_ad": True, "is_affiliate": True, "uses_ai": False}

    non_ai_id = int(non_ai_promo["id"])
    ai_flag = should_send_api_ai_flag(paths, non_ai_id)
    assert ai_flag is False

    yt_meta = build_youtube_upload_metadata("Tiêu đề", "Mô tả", is_ai_generated=ai_flag)
    assert "containsSyntheticMedia" not in yt_meta["status"]

    th_data = build_threads_container_data(
        video_url="https://cdn.example/v.mp4", caption="Chữ", token="tok", is_ai_generated=ai_flag
    )
    assert "is_made_with_ai" not in th_data

    fb_data = build_facebook_finish_data(video_id="vid_1", caption="Mô tả", is_ai_generated=ai_flag)
    assert "is_ai_generated" not in fb_data

    tt_payload = build_tiktok_direct_init_payload(
        caption="Mô tả", privacy_level="PUBLIC_TO_EVERYONE", video_size=4096, is_ai_generated=ai_flag
    )
    assert "is_aigc" not in tt_payload["post_info"]

    post_row = {"id": 93, "video_id": non_ai_id, "platform": "tiktok", "account_name": "Ken TT"}
    remind_ai = tiktok_inbox_needs_ai_reminder(paths, non_ai_id, video_row=non_ai_promo)
    assert remind_ai is False
    msg = inbox_message_text(non_ai_promo, post_row, remind_ai_label=remind_ai)
    assert "AI-generated content" not in msg
