"""Real SQLite tests for WP-4.6 optional API ad disclosure flags and Instagram AI flag (D15–D16, no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from videocreator.config import load_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.catalog.offers import create_offer
from videocreator.paths import get_paths
from videocreator.posting.instagram import build_instagram_reel_container_data
from videocreator.posting.tiktok import build_tiktok_direct_init_payload
from videocreator.posting.youtube import (
    YOUTUBE_UPLOAD_INIT_URL,
    YOUTUBE_UPLOAD_INIT_WITH_AD_URL,
    build_youtube_upload_metadata,
    youtube_upload_init_url,
)
from videocreator.tracking import should_send_api_ad_flag, should_send_api_ai_flag
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_shot(db_file: Path, ws_id: int, *, muse: bool, suffix: str) -> int:
    with get_conn(db_file) as conn:
        if muse:
            aid = int(
                conn.execute(
                    "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (?, 'broll', ?, 4.0, '{\"source\": \"muse\"}')",
                    (ws_id, f"assets/{suffix}.mp4"),
                ).lastrowid
                or 0
            )
            return int(
                conn.execute(
                    "INSERT INTO shots (asset_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'AI', '[]', 0, 8)",
                    (aid,),
                ).lastrowid
                or 0
            )
        fid = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, ?, ?, 4.0, 360, 640, 'ready')",
                (ws_id, f"sha_{suffix}", f"footage/{suffix}.mp4"),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Thật', '[]', 1, 9)",
                (fid,),
            ).lastrowid
            or 0
        )


def _seed_video(db_file: Path, ws_id: int, *, shot_id: int, offer_id: int | None) -> int:
    plan = {"title": "Video Ad Flags", "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}]}
    with get_conn(db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, 'Ad test', '{}', 'accepted', ?, ?)",
                (ws_id, "promo" if offer_id else "growth", offer_id),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, captions_json) VALUES (?, ?, 'scheduled', ?, '{}')",
                (ws_id, sid, json.dumps(plan, ensure_ascii=False)),
            ).lastrowid
            or 0
        )


def _write_flags(config_file: Path, *, api_ad_flags: bool, api_ai_flags: bool) -> None:
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f"[disclosure]\napi_ai_flags = {'true' if api_ai_flags else 'false'}\n"
        f"api_ad_flags = {'true' if api_ad_flags else 'false'}\n",
        encoding="utf-8",
    )


def test_api_ad_flags_and_instagram_ai_flag(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Kênh Ad Flags")

    real_shot = _seed_shot(paths.db_file, ws_id, muse=False, suffix="real")
    muse_shot = _seed_shot(paths.db_file, ws_id, muse=True, suffix="muse")

    aff_offer = create_offer(
        paths.db_file,
        ws_id,
        name="Offer Affiliate",
        kind="affiliate",
        affiliate_url="https://example.com/aff?sub={sub_id}",
    )
    own_offer = create_offer(paths.db_file, ws_id, name="Offer Own", kind="own")

    v_aff = _seed_video(paths.db_file, ws_id, shot_id=real_shot, offer_id=int(aff_offer["id"]))
    v_own = _seed_video(paths.db_file, ws_id, shot_id=real_shot, offer_id=int(own_offer["id"]))
    v_growth_ai = _seed_video(paths.db_file, ws_id, shot_id=muse_shot, offer_id=None)

    # 1. Default config (flags off): payloads match legacy dicts exactly
    cfg_default = load_settings(paths.config_file)
    assert cfg_default.disclosure.api_ad_flags is False
    assert cfg_default.disclosure.api_ai_flags is False

    assert should_send_api_ad_flag(paths, v_aff) is None
    assert should_send_api_ad_flag(paths, v_own) is None
    assert should_send_api_ad_flag(paths, v_growth_ai) is None
    assert should_send_api_ai_flag(paths, v_growth_ai) is False

    assert youtube_upload_init_url(is_paid_promotion=False) == YOUTUBE_UPLOAD_INIT_URL
    assert build_youtube_upload_metadata("T", "D") == {
        "snippet": {"title": "T", "description": "D", "categoryId": "22"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    assert build_tiktok_direct_init_payload(
        caption="C", privacy_level="PUBLIC_TO_EVERYONE", video_size=1024
    ) == {
        "post_info": {
            "title": "C",
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "disable_duet": False,
            "disable_comment": False,
            "disable_stitch": False,
        },
        "source_info": {"source": "FILE_UPLOAD", "video_size": 1024, "chunk_size": 1024, "total_chunk_count": 1},
    }
    assert build_instagram_reel_container_data(video_url="https://cdn/v.mp4", caption="C") == {
        "media_type": "REELS",
        "video_url": "https://cdn/v.mp4",
        "caption": "C",
        "share_to_feed": "true",
    }

    # 2. Enable api_ad_flags=true, api_ai_flags=false
    _write_flags(paths.config_file, api_ad_flags=True, api_ai_flags=False)

    # 2a. Affiliate offer
    aff_flag = should_send_api_ad_flag(paths, v_aff)
    assert aff_flag == {"is_affiliate": True}
    assert youtube_upload_init_url(is_paid_promotion=True) == YOUTUBE_UPLOAD_INIT_WITH_AD_URL
    yt_aff = build_youtube_upload_metadata("T", "D", is_paid_promotion=True)
    assert yt_aff["paidProductPlacementDetails"] == {"hasPaidProductPlacement": True}

    tt_aff = build_tiktok_direct_init_payload(
        caption="C", privacy_level="PUBLIC_TO_EVERYONE", video_size=1024, ad_flag=aff_flag
    )
    assert tt_aff["post_info"]["brand_content_toggle"] is True
    assert "brand_organic_toggle" not in tt_aff["post_info"]

    ig_aff = build_instagram_reel_container_data(
        video_url="https://cdn/v.mp4",
        caption="C",
        is_ai_generated=should_send_api_ai_flag(paths, v_aff),
        is_paid_partnership=True,
    )
    assert ig_aff["is_paid_partnership"] == "true"
    assert "is_ai_generated" not in ig_aff

    # 2b. Own offer
    own_flag = should_send_api_ad_flag(paths, v_own)
    assert own_flag == {"is_affiliate": False}
    tt_own = build_tiktok_direct_init_payload(
        caption="C", privacy_level="PUBLIC_TO_EVERYONE", video_size=1024, ad_flag=own_flag
    )
    assert tt_own["post_info"]["brand_organic_toggle"] is True
    assert "brand_content_toggle" not in tt_own["post_info"]

    # 2c. Growth video -> NO ad flag
    assert should_send_api_ad_flag(paths, v_growth_ai) is None
    ig_growth_no_ai_flag = build_instagram_reel_container_data(
        video_url="https://cdn/v.mp4",
        caption="C",
        is_ai_generated=should_send_api_ai_flag(paths, v_growth_ai),
        is_paid_partnership=False,
    )
    assert "is_paid_partnership" not in ig_growth_no_ai_flag
    assert "is_ai_generated" not in ig_growth_no_ai_flag

    # 3. Enable api_ai_flags=true -> Instagram gets is_ai_generated='true' ONLY for AI video
    _write_flags(paths.config_file, api_ad_flags=True, api_ai_flags=True)
    assert should_send_api_ai_flag(paths, v_growth_ai) is True
    assert should_send_api_ai_flag(paths, v_aff) is False

    ig_growth_ai = build_instagram_reel_container_data(
        video_url="https://cdn/v.mp4",
        caption="C",
        is_ai_generated=should_send_api_ai_flag(paths, v_growth_ai),
        is_paid_partnership=should_send_api_ad_flag(paths, v_growth_ai) is not None,
    )
    assert ig_growth_ai["is_ai_generated"] == "true"
    assert "is_paid_partnership" not in ig_growth_ai
    assert query_one(paths.db_file, "SELECT id FROM videos WHERE id = ?", (v_growth_ai,)) is not None
