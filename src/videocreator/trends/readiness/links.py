"""Readiness and daily counter for single pasted Facebook/Instagram video links."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from videocreator.db import query_one
from videocreator.localday import budget_day
from videocreator.paths import AppPaths, find_yt_dlp_command
from videocreator.trends.links import MAX_PASTED_LINKS_PER_DAY


def get_pasted_link_readiness(
    paths: AppPaths,
    *,
    now_dt: datetime | None = None,
    yt_dlp_finder: Callable[[], list[str]] = find_yt_dlp_command,
) -> dict[str, Any]:
    """Returns readiness and today's usage counter for single pasted FB/IG links."""
    day = budget_day(paths.db_file, now_dt)
    row = query_one(
        paths.db_file,
        "SELECT value FROM settings WHERE key = ?",
        (f"pasted_links:{day}",),
    )
    used = int(row["value"]) if row and str(row["value"]).isdigit() else 0
    has_ytdlp = True
    try:
        cmd = yt_dlp_finder()
        has_ytdlp = bool(cmd)
    except Exception:
        has_ytdlp = False

    if not has_ytdlp:
        return {
            "ready": False,
            "state": "locked",
            "used_today": used,
            "daily_limit": MAX_PASTED_LINKS_PER_DAY,
            "supported_platforms": ["Facebook", "Instagram"],
            "reason": "Thiếu công cụ yt-dlp trên máy nên không thể đọc liên kết video.",
        }
    if used >= MAX_PASTED_LINKS_PER_DAY:
        return {
            "ready": False,
            "state": "locked",
            "used_today": used,
            "daily_limit": MAX_PASTED_LINKS_PER_DAY,
            "supported_platforms": ["Facebook", "Instagram"],
            "reason": f"Đã dùng hết {used}/{MAX_PASTED_LINKS_PER_DAY} link hôm nay. Thử lại vào ngày mai.",
        }
    return {
        "ready": True,
        "state": "ready",
        "used_today": used,
        "daily_limit": MAX_PASTED_LINKS_PER_DAY,
        "supported_platforms": ["Facebook", "Instagram"],
        "reason": None,
    }


__all__ = ["get_pasted_link_readiness"]
