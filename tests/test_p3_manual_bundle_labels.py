"""Real SQLite tests for WP-3.7 public disclosure labels in manual posting bundles (D21, no mocks)."""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.offers import create_offer
from videocreator.paths import REPO_ROOT
from videocreator.posting.captions import (
    build_manual_bundle_zip,
    disclosure_lines,
    format_platform_caption,
)
from videocreator.posting.publish_pack import PUBLISH_PACK_PLATFORMS, build_publish_pack_zip
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _seed_bundle_video(
    paths,
    ws_id: int,
    *,
    content_kind: str,
    offer_id: int | None,
    shot_meta: dict,
    threads_text: str = "Tóm tắt trải nghiệm sản phẩm thực tế.",
) -> dict:
    rel_mp4 = f"renders/bundle_{content_kind}_{ws_id}.mp4"
    mp4_abs = paths.media_dir / rel_mp4
    mp4_abs.parent.mkdir(parents=True, exist_ok=True)
    mp4_abs.write_bytes(b"fake_mp4_payload")

    plan = {
        "title": "Video Manual Bundle",
        "captions": {
            "facebook": {"text": "Đánh giá chi tiết trên Facebook.", "hashtags": ["#review"]},
            "instagram": {"text": "Đánh giá trên Instagram.", "hashtags": ["#review"]},
            "threads": {"text": threads_text, "hashtags": ["#review"]},
            "tiktok": {"text": "Đánh giá trên TikTok.", "hashtags": ["#review"]},
        },
    }
    with get_conn(paths.db_file) as conn:
        aid = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (?, 'broll', 'assets/s.mp4', 3.0, ?)",
                (ws_id, json.dumps(shot_meta, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        sid_shot = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 3.0, 'Shot', '[]', 0, 8)",
                (aid,),
            ).lastrowid
            or 0
        )
        plan["shots"] = [{"shot_id": sid_shot, "start_s": 0.0, "end_s": 3.0}]
        sug_id = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id) VALUES (?, 'Gợi ý', '{}', 'accepted', ?, ?)",
                (ws_id, content_kind, offer_id),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, output_path) VALUES (?, ?, 'pending_approval', ?, ?)",
                (ws_id, sug_id, json.dumps(plan, ensure_ascii=False), rel_mp4),
            ).lastrowid
            or 0
        )
    row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert row is not None
    return row


def _parse_bundle_sections(captions_txt: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    cur_plat: str | None = None
    for line in captions_txt.splitlines():
        if line.startswith("--- ") and line.endswith(" ---"):
            cur_plat = line.strip("- ").lower()
            sections[cur_plat] = []
        elif cur_plat is not None:
            sections[cur_plat].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def test_manual_bundle_zip_adds_disclosure_labels_without_links_and_keeps_growth_footage_exact(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_bundle_disc", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gói Đăng Tay", niche="Gia dụng")

    offer_aff = create_offer(
        paths.db_file,
        ws_id,
        name="Nồi Cơm Điện Mini",
        kind="affiliate",
        affiliate_url="https://shope.ee/noicom?sub={sub_id}",
    )

    # 1. Promo affiliate video with Muse shot -> bundle contains 3 hashtags on FB, text label on Threads, NO `http`
    long_threads = "Nội dung rất dài kiểm tra cắt gọnThreads mà vẫn phải giữ nguyên nhãn công khai. " * 10
    v_promo = _seed_bundle_video(
        paths,
        ws_id,
        content_kind="promo",
        offer_id=int(offer_aff["id"]),
        shot_meta={"source": "muse", "task_id": 99},
        threads_text=long_threads,
    )
    txt_lines, extra_tags = disclosure_lines(paths, v_promo, "facebook", ["#review"])
    assert txt_lines == []
    assert extra_tags == ["#quangcao", "#affiliate", "#AIgenerated"]

    zip_promo = build_manual_bundle_zip(paths, int(v_promo["id"]))
    with zipfile.ZipFile(zip_promo, "r") as zf:
        raw_txt = zf.read("captions.txt").decode("utf-8")
    assert "http" not in raw_txt.lower()
    secs_promo = _parse_bundle_sections(raw_txt)
    assert "#quangcao" in secs_promo["facebook"]
    assert "#affiliate" in secs_promo["facebook"]
    assert "#AIgenerated" in secs_promo["facebook"]
    assert "Quảng cáo · Có nội dung AI" in secs_promo["threads"]
    assert len(secs_promo["threads"]) <= 500
    assert "#review" in secs_promo["threads"]

    # 2. Real-footage growth video -> bundle blocks match `format_platform_caption` verbatim
    with get_conn(paths.db_file) as conn:
        ft_id = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_real_1', 'footage/r.mp4', 4.0, 360, 640, 'ready')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        real_shot = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Cảnh thật', '[]', 0, 9)",
                (ft_id,),
            ).lastrowid
            or 0
        )
        sug_g = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Gợi ý growth', '{}', 'accepted', 'growth')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        mp4_g = paths.media_dir / "renders" / "growth_real.mp4"
        mp4_g.parent.mkdir(parents=True, exist_ok=True)
        mp4_g.write_bytes(b"fake_mp4_g")
        plan_g = {
            "title": "Growth Real",
            "shots": [{"shot_id": real_shot, "start_s": 0.0, "end_s": 3.0}],
            "captions": {
                "facebook": {"text": "Mẹo dọn bếp sạch.", "hashtags": ["#meovat"]},
                "instagram": {"text": "Mẹo dọn bếp.", "hashtags": ["#meovat"]},
                "threads": {"text": "Mẹo nhỏ mỗi ngày.", "hashtags": ["#meovat"]},
                "tiktok": {"text": "Dọn bếp nhanh.", "hashtags": ["#meovat"]},
            },
        }
        vid_g = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, output_path) VALUES (?, ?, 'pending_approval', ?, 'renders/growth_real.mp4')",
                (ws_id, sug_g, json.dumps(plan_g, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
    v_growth = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_g,))
    assert v_growth is not None
    zip_growth = build_manual_bundle_zip(paths, vid_g)
    with zipfile.ZipFile(zip_growth, "r") as zf:
        raw_g = zf.read("captions.txt").decode("utf-8")
    secs_g = _parse_bundle_sections(raw_g)
    for plat in ("facebook", "instagram", "threads", "tiktok"):
        assert secs_g[plat] == format_platform_caption(v_growth, plat)


def test_publish_pack_zip_adds_disclosure_labels_and_keeps_plain_growth_unchanged(
    tmp_path: Path,
) -> None:
    sample_clip = REPO_ROOT / "tests" / "samples" / "clip1_6s.mp4"
    app = create_app(data_dir=tmp_path / "data_pub_pack", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Publish Pack", niche="Trang sức")

    offer_own = create_offer(
        paths.db_file,
        ws_id,
        name="Nhẫn Bạc S925",
        kind="own",
    )

    v_promo = _seed_bundle_video(
        paths,
        ws_id,
        content_kind="promo",
        offer_id=int(offer_own["id"]),
        shot_meta={"source": "muse", "task_id": 101},
    )
    shutil.copy2(sample_clip, paths.media_dir / str(v_promo["output_path"]))

    zip_promo = build_publish_pack_zip(paths, int(v_promo["id"]))
    with zipfile.ZipFile(zip_promo, "r") as zf:
        raw_txt = zf.read("captions.txt").decode("utf-8")
        meta = json.loads(zf.read("metadata.json").decode("utf-8"))

    secs_promo = _parse_bundle_sections(raw_txt)
    for plat in ("facebook", "instagram", "tiktok"):
        assert "#quangcao" in secs_promo[plat]
        assert "#AIgenerated" in secs_promo[plat]
        assert "#quangcao" in meta["captions"][plat]
        assert "#AIgenerated" in meta["captions"][plat]
    assert "Quảng cáo · Có nội dung AI" in secs_promo["threads"]
    assert "Quảng cáo · Có nội dung AI" in meta["captions"]["threads"]
    assert "youtube" in secs_promo and "youtube" in meta["captions"]

    # Plain growth video using real footage (not ad, not AI) matches format_platform_caption
    with get_conn(paths.db_file) as conn:
        ft_id = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_pp_real_1', 'footage/pp_r.mp4', 4.0, 360, 640, 'ready')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        real_shot = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.0, 'Cảnh thật', '[]', 0, 9)",
                (ft_id,),
            ).lastrowid
            or 0
        )
        sug_g = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind) VALUES (?, 'Gợi ý growth', '{}', 'accepted', 'growth')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        mp4_g = paths.media_dir / "renders" / "pp_growth_real.mp4"
        mp4_g.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sample_clip, mp4_g)
        plan_g = {
            "title": "Growth Real Pack",
            "shots": [{"shot_id": real_shot, "start_s": 0.0, "end_s": 3.0}],
            "captions": {
                "facebook": {"text": "Mẹo bảo quản bạc.", "hashtags": ["#meovat"]},
                "instagram": {"text": "Mẹo bảo quản.", "hashtags": ["#meovat"]},
                "threads": {"text": "Mẹo nhỏ mỗi ngày.", "hashtags": ["#meovat"]},
                "tiktok": {"text": "Giữ bạc sáng.", "hashtags": ["#meovat"]},
                "youtube": {"text": "Giữ bạc sáng bóng.", "hashtags": ["#meovat"]},
            },
        }
        vid_g = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json, output_path) VALUES (?, ?, 'pending_approval', ?, 'renders/pp_growth_real.mp4')",
                (ws_id, sug_g, json.dumps(plan_g, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
    v_growth = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid_g,))
    assert v_growth is not None
    zip_growth = build_publish_pack_zip(paths, vid_g)
    with zipfile.ZipFile(zip_growth, "r") as zf:
        raw_g = zf.read("captions.txt").decode("utf-8")
        meta_g = json.loads(zf.read("metadata.json").decode("utf-8"))
    secs_g = _parse_bundle_sections(raw_g)
    for plat in PUBLISH_PACK_PLATFORMS:
        expected = format_platform_caption(v_growth, plat)
        assert secs_g[plat] == expected
        assert meta_g["captions"][plat] == expected
