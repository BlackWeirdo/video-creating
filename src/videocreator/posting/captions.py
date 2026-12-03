"""Per-platform caption text of a video and the manual-posting bundle built from it."""
from __future__ import annotations

import json
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from videocreator.config import Settings, load_settings
from videocreator.db import query_one
from videocreator.paths import AppPaths


def _extract_caption_parts(video_row: dict[str, Any], platform: str) -> tuple[str, list[str]]:
    plan_caps: dict[str, Any] = {}
    if video_row.get("plan_json"):
        try:
            raw_plan_caps = json.loads(str(video_row["plan_json"])).get("captions")
            if isinstance(raw_plan_caps, dict):
                plan_caps = raw_plan_caps
        except Exception:
            plan_caps = {}

    override_caps: dict[str, Any] = {}
    if video_row.get("captions_json"):
        try:
            raw_override = json.loads(str(video_row["captions_json"]))
            if isinstance(raw_override, dict):
                override_caps = raw_override
        except Exception:
            override_caps = {}

    captions = {**plan_caps, **override_caps}
    plat_obj = captions.get(platform)
    if (not isinstance(plat_obj, dict) or not str(plat_obj.get("text") or "").strip()) and platform == "youtube":
        plat_obj = captions.get("tiktok") or captions.get("facebook") or {}
    if not isinstance(plat_obj, dict):
        plat_obj = {}
    text = str(plat_obj.get("text") or "").strip()
    tags = [str(t).strip() for t in (plat_obj.get("hashtags") or []) if str(t).strip()]
    return text, tags


def format_platform_caption(video_row: dict[str, Any], platform: str) -> str:
    """Extracts the platform-specific caption text + hashtags from `videos.captions_json` merged over `plan_json`."""
    text, tags = _extract_caption_parts(video_row, platform)
    if tags:
        return f"{text}\n\n{' '.join(tags)}".strip()
    return text


def _extract_series_title(db_file: Path, video_row: dict[str, Any]) -> str:
    sid = video_row.get("suggestion_id")
    if sid is None:
        return ""
    sug = query_one(db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (int(sid),))
    if not sug or not sug.get("formula_json"):
        return ""
    try:
        formula = json.loads(str(sug["formula_json"]))
    except Exception:
        return ""
    if not isinstance(formula, dict):
        return ""
    series_obj = formula.get("series")
    if not isinstance(series_obj, dict):
        return ""
    return str(series_obj.get("title") or "").strip()


_CROSS_PROMO_PLATFORM_LABELS: dict[str, str] = {
    "youtube": "YouTube",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "threads": "Threads",
}


def _cross_promo_caption_line(
    db_file: Path,
    video_row: dict[str, Any],
    platform: str,
    *,
    clickable_platforms: set[str],
) -> str:
    sid = video_row.get("suggestion_id")
    if sid is None:
        return ""
    sug = query_one(db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (int(sid),))
    if not sug or not sug.get("formula_json"):
        return ""
    try:
        formula = json.loads(str(sug["formula_json"]))
    except Exception:
        return ""
    if not isinstance(formula, dict):
        return ""
    cp = formula.get("cross_promo")
    if not isinstance(cp, dict):
        return ""
    tgt_ws_id = int(cp.get("target_workspace_id") or 0)
    tgt_name = str(cp.get("target_name") or "").strip()
    if tgt_ws_id <= 0 or not tgt_name:
        return ""

    plat = str(platform or "").strip().lower()
    acc_row = query_one(
        db_file,
        """
        SELECT profile_url
        FROM accounts
        WHERE workspace_id = ? AND platform = ? AND enabled = 1
        ORDER BY CASE WHEN TRIM(COALESCE(profile_url, '')) != '' THEN 0 ELSE 1 END ASC, id ASC
        LIMIT 1
        """,
        (tgt_ws_id, plat),
    )
    if acc_row is None:
        return ""

    profile_url = str(acc_row.get("profile_url") or "").strip()
    if plat in clickable_platforms and profile_url:
        return f"👉 Theo dõi {tgt_name}: {profile_url}"
    plat_label = _CROSS_PROMO_PLATFORM_LABELS.get(plat, plat.capitalize())
    return f"👉 Tìm kênh {tgt_name} trên {plat_label}"


def disclosure_lines(
    paths: AppPaths,
    video_row: dict[str, Any],
    platform: str,
    existing_hashtags: Sequence[str] = (),
) -> tuple[list[str], list[str]]:
    """Computes public ad/affiliate & AI disclosure `(text_label_lines, extra_hashtags)` for `video_row` (WP-2.7, WP-3.7)."""
    from videocreator.tracking.disclosure import disclosure_for_video

    plat = str(platform or "").strip().lower()
    settings = load_settings(paths.config_file)
    disc = disclosure_for_video(paths, video_row)
    disc_cfg = settings.disclosure
    text_label_plats = {
        str(p).strip().lower()
        for p in disc_cfg.text_label_platforms
        if str(p).strip()
    }

    if plat in text_label_plats:
        label_parts: list[str] = []
        if disc["is_ad"]:
            label_parts.append("Quảng cáo")
        if disc["uses_ai"]:
            label_parts.append("Có nội dung AI")
        if label_parts:
            return ([" · ".join(label_parts)], [])
        return ([], [])

    req_tags: list[str] = []
    if disc["is_ad"] and str(disc_cfg.ad_hashtag or "").strip():
        req_tags.append(str(disc_cfg.ad_hashtag).strip())
    if disc["is_affiliate"] and str(disc_cfg.affiliate_hashtag or "").strip():
        req_tags.append(str(disc_cfg.affiliate_hashtag).strip())
    if disc["uses_ai"] and str(disc_cfg.ai_hashtag or "").strip():
        req_tags.append(str(disc_cfg.ai_hashtag).strip())

    seen_lower = {str(t).strip().lower() for t in existing_hashtags if str(t).strip()}
    extra_tags: list[str] = []
    for rt in req_tags:
        clean_rt = rt if rt.startswith("#") else f"#{rt}"
        if clean_rt.lower() not in seen_lower:
            extra_tags.append(clean_rt)
            seen_lower.add(clean_rt.lower())
    return ([], extra_tags)


def _assemble_caption_within_limit(
    text: str,
    *,
    series_title: str,
    tail_blocks: list[str],
    max_chars: int,
) -> str:
    tail_str = "\n\n".join(tail_blocks)
    head_text = (
        f"{series_title}\n{text}" if (series_title and text) else (series_title or text)
    )
    if head_text and tail_str:
        full_caption = f"{head_text}\n\n{tail_str}"
    elif head_text:
        full_caption = head_text
    else:
        full_caption = tail_str

    if len(full_caption) <= max_chars:
        return full_caption

    if not series_title:
        if not tail_str:
            if max_chars <= 0:
                return ""
            budget = max(0, max_chars - 1)
            return f"{text[:budget].rstrip()}…" if budget > 0 else "…"

        avail_body = max_chars - len(tail_str) - 3  # 2 for "\n\n" + 1 for "…"
        if avail_body >= 1:
            trimmed_body = f"{text[:avail_body].rstrip()}…"
            return f"{trimmed_body}\n\n{tail_str}"

        return tail_str[:max_chars]

    # Series episode title stays as the first line when trimming body, while preserving tail_str (D10, P2-D7).
    if text:
        prefix_len = len(series_title) + 1  # "\n"
        suffix_len = (len(tail_str) + 2) if tail_str else 0  # "\n\n"
        avail_body = max_chars - prefix_len - suffix_len - 1  # "…"
        if avail_body >= 1:
            trimmed_body = f"{series_title}\n{text[:avail_body].rstrip()}…"
            return f"{trimmed_body}\n\n{tail_str}" if tail_str else trimmed_body

    no_body = f"{series_title}\n\n{tail_str}" if tail_str else series_title
    if len(no_body) <= max_chars:
        return no_body
    if not tail_str:
        if max_chars <= 0:
            return ""
        budget = max(0, max_chars - 1)
        return f"{series_title[:budget].rstrip()}…" if budget > 0 else "…"
    return no_body[:max_chars]


def build_publish_caption(
    paths: AppPaths,
    video_row: dict[str, Any],
    platform: str,
    *,
    tracked_link: dict[str, Any] | None = None,
    bio_url: str = "",
) -> str:
    """Builds the live publish caption ([series title] -> body -> link/bio line -> [disclosure slot] -> hashtags) within `max_caption_chars` (D6, D7, P3-D10)."""
    plat = str(platform or "").strip().lower()
    settings = load_settings(paths.config_file)
    clickable_platforms = {
        str(p).strip().lower()
        for p in settings.tracking.clickable_link_platforms
        if str(p).strip()
    }

    series_title = _extract_series_title(paths.db_file, video_row)
    text, tags = _extract_caption_parts(video_row, plat)

    link_line = ""
    if tracked_link:
        if plat in clickable_platforms:
            tracked_url = str(tracked_link.get("tracked_url") or "").strip()
            if tracked_url:
                link_line = f"🔗 {tracked_url}"
        elif str(bio_url or "").strip():
            sub_id = str(tracked_link.get("sub_id") or "").strip()
            if sub_id:
                link_line = f"🔗 Link ở bio — mã {sub_id}"

    cross_promo_line = _cross_promo_caption_line(
        paths.db_file, video_row, plat, clickable_platforms=clickable_platforms
    )

    disc_label_lines, extra_tags = disclosure_lines(paths, video_row, plat, tags)
    if extra_tags:
        tags = [*tags, *extra_tags]

    tail_blocks: list[str] = []
    if link_line:
        tail_blocks.append(link_line)
    if cross_promo_line:
        tail_blocks.append(cross_promo_line)
    tail_blocks.extend(disc_label_lines)
    hashtags_line = " ".join(tags)
    if hashtags_line:
        tail_blocks.append(hashtags_line)

    limit_cfg = settings.platform_limits.get(plat)
    max_chars = int(limit_cfg.max_caption_chars) if limit_cfg is not None else 2200
    return _assemble_caption_within_limit(
        text,
        series_title=series_title,
        tail_blocks=tail_blocks,
        max_chars=max_chars,
    )


def labeled_platform_caption(
    paths: AppPaths,
    video_row: dict[str, Any],
    platform: str,
    settings: Settings | None = None,
) -> str:
    """Builds a platform caption including public ad/affiliate & AI disclosure labels (WP-3.7, D21)."""
    eff_settings = settings or load_settings(paths.config_file)
    plat = str(platform or "").strip().lower()
    text, tags = _extract_caption_parts(video_row, plat)
    label_lines, extra_tags = disclosure_lines(paths, video_row, plat, tags)
    if not label_lines and not extra_tags:
        return format_platform_caption(video_row, plat)
    merged_tags = [*tags, *extra_tags]
    tail_blocks = list(label_lines)
    if merged_tags:
        tail_blocks.append(" ".join(merged_tags))
    limit_cfg = eff_settings.platform_limits.get(plat)
    max_chars = int(limit_cfg.max_caption_chars) if limit_cfg is not None else 2200
    return _assemble_caption_within_limit(
        text,
        series_title="",
        tail_blocks=tail_blocks,
        max_chars=max_chars,
    )


def build_manual_bundle_zip(paths: AppPaths, video_id: int) -> Path:
    """Builds a downloadable `.zip` containing the rendered MP4, cover image, and 4 platform captions with public disclosure labels (WP-3.7, D21)."""
    v_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if v_row is None or not v_row.get("output_path"):
        raise LookupError(f"Rendered video #{video_id} not found")

    mp4_path = paths.media_dir / str(v_row["output_path"])
    if not mp4_path.exists():
        raise FileNotFoundError(f"Video file not found on disk: {mp4_path}")

    zip_path = paths.work_dir / f"manual_bundle_video_{video_id}.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    settings = load_settings(paths.config_file)

    caption_lines = [f"=== PACK ĐĂNG TAY VIDEO #{video_id} ===", ""]
    for plat in ("facebook", "instagram", "threads", "tiktok"):
        caption_lines.append(f"--- {plat.upper()} ---")
        caption_lines.append(labeled_platform_caption(paths, v_row, plat, settings))
        caption_lines.append("")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(mp4_path, arcname=f"video_{video_id}.mp4")
        if v_row.get("cover_path"):
            cov = paths.media_dir / str(v_row["cover_path"])
            if cov.exists():
                ext = cov.suffix.lower() or ".jpg"
                zf.write(cov, arcname=f"cover_{video_id}{ext}")
        zf.writestr("captions.txt", "\n".join(caption_lines))

    return zip_path
