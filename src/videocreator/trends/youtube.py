"""YouTube Data API v3 Shorts trend source with daily quota guard (Phase 12)."""
from __future__ import annotations
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from videocreator.config import load_settings
from videocreator.db import get_conn, query_one, set_setting
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.trends.base import TrendItem, WatchItem

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
DAILY_YOUTUBE_QUOTA_LIMIT = 8000  # Reserve margin below 10,000 units/day
SEARCH_COST_UNITS = 100
VIDEOS_COST_UNITS = 1
YOUTUBE_QUOTA_TZ = ZoneInfo("America/Los_Angeles")


def validate_youtube_api_key_format(raw_key: str | None) -> str | None:
    """Returns a Vietnamese error string if `raw_key` is missing or clearly from another credential type."""
    key = (raw_key or "").strip()
    if not key:
        return "Thiếu khóa YOUTUBE_API_KEY trong Cài đặt → Kho Khóa API."
    if " " in key:
        return "Khóa YOUTUBE_API_KEY chứa khoảng trắng không hợp lệ — hãy sao chép lại chuỗi khóa AIzaSy..."
    if key.startswith("AQ."):
        return (
            "Khóa YOUTUBE_API_KEY đang dán nhầm mã Gemini / Vertex Express (bắt đầu bằng 'AQ....') — "
            "YouTube Data API v3 từ chối mã này (HTTP 401). Hãy vào Google Cloud Console bật 'YouTube Data API v3' "
            "và tạo API Key chuẩn bắt đầu bằng 'AIzaSy...'."
        )
    if key.startswith("GOCSPX-") or ".apps.googleusercontent.com" in key:
        return (
            "Khóa YOUTUBE_API_KEY đang dán nhầm mã OAuth đăng bài (Client ID / GOCSPX-...) — "
            "hãy chọn '+ Create Credentials → API key' để lấy chuỗi bắt đầu bằng 'AIzaSy...'."
        )
    if key.startswith("ya29."):
        return (
            "Khóa YOUTUBE_API_KEY đang dán nhầm OAuth Access Token tạm thời ('ya29....') — "
            "hãy tạo 'API key' cố định bắt đầu bằng 'AIzaSy...'."
        )
    if key.startswith(("apify_api_", "sk-", "EAA")):
        return (
            "Khóa YOUTUBE_API_KEY đang dán nhầm khóa của nền tảng khác — "
            "cần dùng khóa Google Cloud bắt đầu bằng 'AIzaSy...'."
        )
    return None


def normalize_youtube_keyword_query(raw_value: str) -> str:
    """Converts comma/semicolon-separated keyword lists into YouTube Search OR (`|`) queries."""
    cleaned = raw_value.strip()
    if "," not in cleaned and ";" not in cleaned:
        return cleaned
    parts = [p.strip() for p in re.split(r"[,;]+", cleaned) if p.strip()]
    if len(parts) <= 1:
        return parts[0] if parts else cleaned
    return " | ".join(parts)


def format_youtube_http_error(resp: httpx.Response) -> tuple[str, bool]:
    """Returns `(vietnamese_message, is_permanent_credential_error)` for a failed YouTube HTTP response."""
    reason = ""
    api_msg = ""
    try:
        payload = resp.json()
        err = (payload or {}).get("error") or {}
        if isinstance(err, dict):
            api_msg = str(err.get("message") or "")[:140]
            errs = err.get("errors") or []
            if isinstance(errs, list) and errs and isinstance(errs[0], dict):
                reason = str(errs[0].get("reason") or "")
            for det in err.get("details") or []:
                if isinstance(det, dict) and det.get("reason") and not reason:
                    reason = str(det["reason"])
    except Exception:
        pass

    low_msg = api_msg.lower()
    low_reason = reason.lower()
    if resp.status_code == 401 or "credentials_missing" in low_reason or "api keys are not supported" in low_msg:
        return (
            "YouTube từ chối khóa YOUTUBE_API_KEY (HTTP 401): mã đang lưu không phải Google Cloud API Key chuẩn "
            "(cần chuỗi bắt đầu bằng 'AIzaSy...' đã bật YouTube Data API v3, không dùng mã 'AQ....' của Gemini).",
            True,
        )
    if resp.status_code == 400 and ("keyinvalid" in low_reason or "api_key_invalid" in low_reason or "api key not valid" in low_msg):
        return (
            "Khóa YOUTUBE_API_KEY không hợp lệ hoặc đã bị thu hồi trên Google Cloud (HTTP 400).",
            True,
        )
    if resp.status_code == 403 and ("quota" in low_reason or "quota" in low_msg):
        return (
            "Đã dùng hết hạn mức miễn phí trong ngày của YouTube Data API v3 (HTTP 403 quotaExceeded).",
            False,
        )
    if resp.status_code == 403 and (
        "accessnotconfigured" in low_reason
        or "service_disabled" in low_reason
        or "has not been used" in low_msg
        or "disabled" in low_msg
    ):
        return (
            "Project Google Cloud chứa khóa YOUTUBE_API_KEY chưa bấm 'Enable' cho dịch vụ YouTube Data API v3 (HTTP 403).",
            True,
        )
    if resp.status_code == 403:
        return (
            f"Khóa YOUTUBE_API_KEY bị chặn quyền truy cập YouTube Data API v3 (HTTP 403{': ' + api_msg if api_msg else ''}).",
            True,
        )
    return (
        f"Lỗi gọi YouTube Data API v3 (HTTP {resp.status_code}{': ' + api_msg if api_msg else ''}).",
        resp.status_code in (400, 401),
    )


def _record_youtube_auth_failure(db_file: Path, api_key: str, message: str) -> None:
    if not api_key:
        return
    fp = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
    payload = {
        "ok": False,
        "message": message.strip()[:240],
        "fingerprint": fp,
        "checked_at": utc_now().strftime(UTC_ISO_FORMAT),
    }
    set_setting(db_file, "trend_conn_check:youtube", json.dumps(payload, ensure_ascii=False))


def youtube_quota_day(now_dt: datetime | None = None) -> str:
    """Quota day key; Google resets YouTube Data API quota at midnight Pacific Time, not UTC."""
    return utc_now(now_dt).astimezone(YOUTUBE_QUOTA_TZ).strftime("%Y-%m-%d")


def next_youtube_quota_reset_utc(now_dt: datetime | None = None) -> datetime:
    local_now = utc_now(now_dt).astimezone(YOUTUBE_QUOTA_TZ)
    next_midnight = (local_now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return next_midnight.astimezone(timezone.utc)


def get_youtube_quota_used(db_file: Path, day_str: str | None = None) -> int:
    day = day_str or youtube_quota_day()
    row = query_one(
        db_file, "SELECT value FROM settings WHERE key = ?", (f"yt_quota:{day}",)
    )
    if row is None:
        return 0
    try:
        return int(row["value"])
    except ValueError:
        return 0


def add_youtube_quota_used(db_file: Path, units: int, day_str: str | None = None) -> int:
    day = day_str or youtube_quota_day()
    key = f"yt_quota:{day}"
    # Single-statement increment so concurrent scan jobs never overwrite each other's units.
    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(settings.value AS INTEGER) + ? AS TEXT)
            """,
            (key, str(int(units)), int(units)),
        )
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return int(row["value"]) if row else int(units)


class YouTubeTrendSource:
    name = "youtube"
    kinds = ("keyword", "account")

    def __init__(
        self,
        paths: AppPaths,
        secrets_store: SecretsStore | None = None,
        *,
        http_client: Any = None,
    ) -> None:
        self.paths = paths
        self.secrets = secrets_store or SecretsStore(paths.secrets_file)
        self._http_client = http_client

    def status(self) -> tuple[bool, str | None]:
        raw_key = self.secrets.get("YOUTUBE_API_KEY")
        fmt_err = validate_youtube_api_key_format(raw_key)
        if fmt_err:
            return False, f"chưa bật: {fmt_err}"
        used = get_youtube_quota_used(self.paths.db_file)
        if used + SEARCH_COST_UNITS + VIDEOS_COST_UNITS > DAILY_YOUTUBE_QUOTA_LIMIT:
            return False, f"chưa bật: đã chạm trần quota ngày ({used}/{DAILY_YOUTUBE_QUOTA_LIMIT} units)"
        return True, None

    def fetch(self, watch: WatchItem) -> list[TrendItem]:
        ok, reason = self.status()
        if not ok:
            raise RuntimeError(reason or "YouTube source disabled")

        api_key = (self.secrets.get("YOUTUBE_API_KEY") or "").strip()
        cfg = load_settings(self.paths.config_file)
        published_after = (
            datetime.now(timezone.utc) - timedelta(days=max(1, cfg.trends.lookback_days))
        ).strftime(UTC_ISO_FORMAT)

        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "videoDuration": "short",
            "order": "viewCount",
            "publishedAfter": published_after,
            "maxResults": 15,
            "key": api_key,
        }
        if watch.kind == "account" and watch.value.strip().startswith("UC"):
            params["channelId"] = watch.value.strip()
        else:
            params["q"] = normalize_youtube_keyword_query(watch.value)

        own_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=30.0)
        try:
            r_search = client.get(f"{YOUTUBE_API_BASE}/search", params=params)
            if r_search.status_code >= 400:
                vi_msg, is_auth_err = format_youtube_http_error(r_search)
                if is_auth_err:
                    _record_youtube_auth_failure(self.paths.db_file, api_key, vi_msg)
                raise RuntimeError(vi_msg)
            add_youtube_quota_used(self.paths.db_file, SEARCH_COST_UNITS)
            s_items = r_search.json().get("items") or []
            video_ids = [
                str((it.get("id") or {}).get("videoId") or "")
                for it in s_items
                if (it.get("id") or {}).get("videoId")
            ]
            if not video_ids:
                return []

            r_vids = client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params={
                    "part": "snippet,statistics",
                    "id": ",".join(video_ids[:50]),
                    "key": api_key,
                },
            )
            if r_vids.status_code >= 400:
                vi_msg, is_auth_err = format_youtube_http_error(r_vids)
                if is_auth_err:
                    _record_youtube_auth_failure(self.paths.db_file, api_key, vi_msg)
                raise RuntimeError(vi_msg)
            add_youtube_quota_used(self.paths.db_file, VIDEOS_COST_UNITS)
            v_items = r_vids.json().get("items") or []

            results: list[TrendItem] = []
            for v in v_items:
                vid = str(v.get("id") or "")
                if not vid:
                    continue
                snippet = v.get("snippet") or {}
                stats = v.get("statistics") or {}
                pub_str = str(snippet.get("publishedAt") or "")
                try:
                    pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                except Exception:
                    pub_dt = datetime.now(timezone.utc)

                title = str(snippet.get("title") or "").strip()
                desc = str(snippet.get("description") or "").strip()
                caption = f"{title}\n{desc}".strip()[:1000]
                url = f"https://www.youtube.com/shorts/{vid}"
                results.append(
                    TrendItem(
                        source="youtube",
                        external_id=vid,
                        url=url,
                        author=str(snippet.get("channelTitle") or ""),
                        caption=caption,
                        published_at=pub_dt,
                        metrics={
                            "views": int(stats.get("viewCount") or 0),
                            "likes": int(stats.get("likeCount") or 0),
                            "comments": int(stats.get("commentCount") or 0),
                        },
                        video_url=url,
                    )
                )
            return results
        finally:
            if own_client:
                client.close()
