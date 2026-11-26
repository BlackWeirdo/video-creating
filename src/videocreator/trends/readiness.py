"""Trend source readiness, 3-level lock status, Apify balance cache, manual connection tests & ETA."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import httpx

from videocreator.ai.budget import app_timezone, budget_day
from videocreator.ai.cli_base import find_claude_binary
from videocreator.ai.key_pool import list_pooled_keys
from videocreator.config import load_settings
from videocreator.db import get_setting, query_all, query_one, set_setting
from videocreator.paths import AppPaths, find_yt_dlp_command
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.trends.apify import APIFY_SOURCE_CLASSES, APIFY_TOKEN_KEY
from videocreator.trends.apify_client import APIFY_API, RUN_CHARGE_CAP_USD, check_budget
from videocreator.trends.facebook import FACEBOOK_MANUAL_REASON
from videocreator.trends.ig_hashtag import MAX_HASHTAGS_PER_7_DAYS
from videocreator.trends.links import MAX_PASTED_LINKS_PER_DAY
from videocreator.trends.scan import build_trend_sources
from videocreator.trends.timing import estimate_scan_duration
from videocreator.trends.youtube import (
    DAILY_YOUTUBE_QUOTA_LIMIT,
    SEARCH_COST_UNITS,
    VIDEOS_COST_UNITS,
    YOUTUBE_API_BASE,
    add_youtube_quota_used,
    format_youtube_http_error,
    get_youtube_quota_used,
    next_youtube_quota_reset_utc,
    validate_youtube_api_key_format,
)

logger = logging.getLogger("videocreator.trends.readiness")

APIFY_USAGE_CACHE_TTL_S = 600.0  # 10 minutes
APIFY_HTTP_TIMEOUT_S = 8.0
TEST_HTTP_TIMEOUT_S = 10.0

CANONICAL_SOURCE_ORDER: tuple[str, ...] = (
    "youtube",
    "tiktok",
    "facebook",
    "ig_discovery",
    "ig_hashtag",
    "ad_library",
)

SOURCE_METADATA: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube Shorts",
        "kinds": ["keyword", "account"],
        "requirement_summary": "Cần khóa YOUTUBE_API_KEY (không dùng chung Apify)",
        "format_hint": "Từ khóa ngắn (VD: nhẫn bạc s925) hoặc ID kênh bắt đầu bằng UC...",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài YOUTUBE_API_KEY",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": f"Giới hạn {DAILY_YOUTUBE_QUOTA_LIMIT:,} units/ngày (~79 lượt tìm/ngày).",
    },
    "tiktok": {
        "label": "TikTok",
        "kinds": ["keyword", "hashtag", "account"],
        "requirement_summary": "Cần khóa APIFY_API_TOKEN",
        "format_hint": "Từ khóa, #hashtag hoặc @username TikTok công khai",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Quét qua Apify, tuân thủ trần chi tiêu tháng trong cấu hình.",
    },
    "facebook": {
        "label": "Facebook Reels Page",
        "kinds": ["page", "account"],
        "requirement_summary": "Cần khóa APIFY_API_TOKEN để quét tự động",
        "format_hint": "Link Fanpage hoặc Profile (VD: https://www.facebook.com/tentrang)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Không có Apify chỉ có thể dán link từng Reel công khai ở cột bên phải.",
    },
    "ig_discovery": {
        "label": "Instagram Khám phá",
        "kinds": ["account"],
        "requirement_summary": "Cần kết nối Instagram Business HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Tên tài khoản Instagram công khai (VD: @pandora)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": "/approval",
        "alt_setup_label": "Kết nối Instagram Business",
        "notes": "Chỉ đọc video/Reels từ tài khoản công khai.",
    },
    "ig_hashtag": {
        "label": "Instagram Hashtag",
        "kinds": ["hashtag"],
        "requirement_summary": "Cần kết nối Instagram Business HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Thẻ hashtag không dấu cách (VD: #nhannu)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": "/approval",
        "alt_setup_label": "Kết nối Instagram Business",
        "notes": "API chính thức Meta giới hạn 30 hashtag khác nhau / 7 ngày.",
    },
    "ad_library": {
        "label": "Thư viện Quảng cáo Meta",
        "kinds": ["keyword", "page"],
        "requirement_summary": "Cần META_AD_LIBRARY_TOKEN HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Từ khóa sản phẩm hoặc mã Page ID dạng số (VD: 637837956391837)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài khóa Quảng cáo / Apify",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Token Meta chính thức chỉ lọc quảng cáo video EU chạy ≥ 30 ngày; Apify quét theo quốc gia cấu hình.",
    },
}

_APIFY_USAGE_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def clear_apify_usage_cache() -> None:
    _APIFY_USAGE_CACHE.clear()


def get_cached_apify_usage(paths: AppPaths, secrets: SecretsStore) -> dict[str, Any] | None:
    """Last fetched Apify usage while still fresh, without any network call."""
    tok = secrets.get(APIFY_TOKEN_KEY)
    if not tok:
        return None
    cached = _APIFY_USAGE_CACHE.get((str(paths.db_file), _fingerprint(tok)))
    if cached is not None and time.monotonic() < cached[0]:
        return cached[1]
    return None


def _fingerprint(secret_value: str | None) -> str:
    if not secret_value:
        return ""
    return hashlib.sha256(secret_value.encode("utf-8")).hexdigest()[:16]


def _conn_check_key(source_name: str) -> str:
    return f"trend_conn_check:{source_name}"


def _load_connection_check(
    db_file: Path, source_name: str, expected_fp: str
) -> dict[str, Any] | None:
    if not expected_fp:
        return None
    raw = get_setting(db_file, _conn_check_key(source_name), "")
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or str(data.get("fingerprint") or "") != expected_fp:
        return None
    return data


def _save_connection_check(
    db_file: Path,
    source_name: str,
    *,
    ok: bool,
    message: str,
    fingerprint: str,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    payload = {
        "ok": bool(ok),
        "message": message.strip()[:240],
        "fingerprint": fingerprint,
        "checked_at": utc_now(now_dt).strftime(UTC_ISO_FORMAT),
    }
    set_setting(db_file, _conn_check_key(source_name), json.dumps(payload, ensure_ascii=False))
    return payload


def _get_ig_account_row(db_file: Path) -> dict[str, Any] | None:
    return query_one(
        db_file,
        """
        SELECT external_id, secret_key
        FROM accounts
        WHERE platform = 'instagram' AND enabled = 1
        ORDER BY id ASC LIMIT 1
        """,
    )


def _source_credential_fingerprint(
    paths: AppPaths, secrets: SecretsStore, source_name: str
) -> str:
    if source_name == "youtube":
        return _fingerprint(secrets.get("YOUTUBE_API_KEY"))
    apify_tok = secrets.get(APIFY_TOKEN_KEY)
    if apify_tok and source_name in ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"):
        return f"apify:{_fingerprint(apify_tok)}"
    if source_name in ("ig_discovery", "ig_hashtag"):
        row = _get_ig_account_row(paths.db_file)
        if row:
            tok = secrets.get(str(row["secret_key"]))
            if tok:
                return f"ig:{row['external_id']}:{_fingerprint(tok)}"
        return ""
    if source_name == "ad_library":
        return f"meta:{_fingerprint(secrets.get('META_AD_LIBRARY_TOKEN'))}" if secrets.has("META_AD_LIBRARY_TOKEN") else ""
    return ""


def _next_youtube_reset_local_label(db_file: Path, now_dt: datetime | None = None) -> str:
    base_utc = utc_now(now_dt)
    next_midnight_utc = next_youtube_quota_reset_utc(now_dt)
    tz_name = app_timezone(db_file)
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    local_dt = next_midnight_utc.astimezone(tz)
    now_local = base_utc.astimezone(tz)
    day_word = "hôm nay" if local_dt.date() == now_local.date() else "ngày mai"
    return f"{local_dt.strftime('%H:%M')} {day_word}"


def _ig_hashtag_quota_info(
    db_file: Path, now_dt: datetime | None = None
) -> tuple[int, str | None]:
    """Returns `(active_count_7d, earliest_reopen_local_label)`."""
    base_utc = utc_now(now_dt)
    cutoff = base_utc - timedelta(days=7)
    raw = get_setting(db_file, "ig_hashtag_7d", "")
    if not raw:
        return 0, None
    try:
        entries = json.loads(raw)
    except Exception:
        return 0, None
    if not isinstance(entries, dict):
        return 0, None
    active_dts: list[datetime] = []
    for iso_str in entries.values():
        try:
            dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt >= cutoff:
                active_dts.append(dt)
        except Exception:
            continue
    if not active_dts:
        return 0, None
    earliest = min(active_dts) + timedelta(days=7)
    try:
        tz = ZoneInfo(app_timezone(db_file))
    except Exception:
        tz = timezone.utc
    local_reopen = earliest.astimezone(tz).strftime("%H:%M %d/%m")
    return len(active_dts), local_reopen


def fetch_apify_usage_cached(
    paths: AppPaths,
    secrets: SecretsStore,
    *,
    force_refresh: bool = False,
    http_client: httpx.Client | None = None,
    api_base: str = APIFY_API,
    now_dt: datetime | None = None,
) -> dict[str, Any] | None:
    """Fetches Apify monthly spend with a 10-minute TTL cache. Returns None if token absent."""
    token = secrets.get(APIFY_TOKEN_KEY)
    if not token:
        return None
    fp = _fingerprint(token)
    cache_key = (str(paths.db_file), fp)
    now_mono = time.monotonic()
    if not force_refresh:
        cached = _APIFY_USAGE_CACHE.get(cache_key)
        if cached is not None and now_mono < cached[0]:
            return cached[1]

    cfg = load_settings(paths.config_file)
    budget_usd = float(cfg.trends.apify_monthly_usd)
    checked_iso = utc_now(now_dt).strftime(UTC_ISO_FORMAT)

    own = http_client is None
    client = http_client or httpx.Client(timeout=APIFY_HTTP_TIMEOUT_S)
    result: dict[str, Any]
    try:
        resp = client.get(
            f"{api_base.rstrip('/')}/users/me/limits",
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code == 401:
            result = {
                "ok": False,
                "auth_error": True,
                "over_budget": False,
                "used_usd": 0.0,
                "account_limit_usd": 0.0,
                "ceiling_usd": budget_usd,
                "message": "Key APIFY_API_TOKEN không hợp lệ (HTTP 401).",
                "checked_at": checked_iso,
            }
        elif resp.status_code in (402, 429):
            result = {
                "ok": False,
                "auth_error": False,
                "over_budget": True,
                "used_usd": budget_usd,
                "account_limit_usd": budget_usd,
                "ceiling_usd": budget_usd,
                "message": f"Apify báo hết hạn mức tháng (HTTP {resp.status_code}).",
                "checked_at": checked_iso,
            }
        elif resp.status_code >= 400:
            result = {
                "ok": True,
                "auth_error": False,
                "over_budget": False,
                "warning": f"Không kiểm tra được số dư Apify (HTTP {resp.status_code}).",
                "used_usd": None,
                "account_limit_usd": None,
                "ceiling_usd": budget_usd,
                "checked_at": checked_iso,
            }
        else:
            payload = resp.json() or {}
            data = payload.get("data") or {}
            used = float((data.get("current") or {}).get("monthlyUsageUsd") or 0.0)
            acct_limit = float((data.get("limits") or {}).get("maxMonthlyUsageUsd") or 0.0)
            ceiling = min(budget_usd, acct_limit) if acct_limit > 0 else budget_usd
            stop_reason = check_budget(used, acct_limit, budget_usd)
            result = {
                "ok": stop_reason is None,
                "auth_error": False,
                "over_budget": stop_reason is not None,
                "used_usd": round(used, 2),
                "account_limit_usd": round(acct_limit, 2),
                "ceiling_usd": round(ceiling, 2),
                "run_cap_usd": RUN_CHARGE_CAP_USD,
                "message": stop_reason or f"Đã dùng ${used:.2f} / ${ceiling:.2f} trong tháng",
                "checked_at": checked_iso,
            }
    except Exception as exc:
        logger.debug("Apify balance check skipped due to network error: %s", exc)
        result = {
            "ok": True,
            "auth_error": False,
            "over_budget": False,
            "warning": f"Không kết nối được Apify để kiểm tra số dư ({exc.__class__.__name__}).",
            "used_usd": None,
            "account_limit_usd": None,
            "ceiling_usd": budget_usd,
            "checked_at": checked_iso,
        }
    finally:
        if own:
            client.close()

    _APIFY_USAGE_CACHE[cache_key] = (now_mono + APIFY_USAGE_CACHE_TTL_S, result)
    return result


def evaluate_source_statuses(
    paths: AppPaths,
    secrets: SecretsStore,
    *,
    check_apify_live: bool = True,
    apify_usage_override: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    apify_api_base: str = APIFY_API,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Evaluates all 6 canonical trend sources with 3-level state: ready / temporarily_locked / locked."""
    sources = build_trend_sources(paths, secrets, include_all=True)
    has_apify = secrets.has(APIFY_TOKEN_KEY)
    apify_usage: dict[str, Any] | None = apify_usage_override
    if has_apify and apify_usage is None:
        if check_apify_live:
            apify_usage = fetch_apify_usage_cached(
                paths, secrets, http_client=http_client, api_base=apify_api_base, now_dt=now_dt
            )
        else:
            apify_usage = get_cached_apify_usage(paths, secrets)

    out: list[dict[str, Any]] = []
    for name in CANONICAL_SOURCE_ORDER:
        meta = SOURCE_METADATA[name]
        adapter = sources.get(name)
        kinds = list(adapter.kinds) if adapter is not None else list(meta["kinds"])
        is_apify = isinstance(adapter, APIFY_SOURCE_CLASSES)
        mode = "apify" if (is_apify and has_apify) else ("apify" if name == "tiktok" else "official")
        mode_label = "qua Apify" if (is_apify and has_apify) else "API chính thức"

        fp = _source_credential_fingerprint(paths, secrets, name)
        conn_check = _load_connection_check(paths.db_file, name, fp)

        state = "ready"
        reason = "Sẵn sàng"
        reopens_at: str | None = None
        quota_summary: str | None = None
        can_test = False
        warning: str | None = None

        if name == "youtube":
            yt_raw = secrets.get("YOUTUBE_API_KEY")
            fmt_err = validate_youtube_api_key_format(yt_raw)
            if fmt_err:
                state = "locked"
                reason = fmt_err
            else:
                can_test = True
                used = get_youtube_quota_used(paths.db_file)
                quota_summary = f"{used:,}/{DAILY_YOUTUBE_QUOTA_LIMIT:,} units hôm nay"
                if conn_check and not conn_check.get("ok"):
                    state = "locked"
                    reason = str(conn_check.get("message") or "Key YOUTUBE_API_KEY không hợp lệ.")
                elif used + SEARCH_COST_UNITS + VIDEOS_COST_UNITS > DAILY_YOUTUBE_QUOTA_LIMIT:
                    reopens_at = _next_youtube_reset_local_label(paths.db_file, now_dt)
                    state = "temporarily_locked"
                    reason = f"Hết quota YouTube hôm nay ({quota_summary}), mở lại lúc {reopens_at}."
                else:
                    state = "ready"
                    reason = f"Sẵn sàng ({quota_summary})"

        elif is_apify and has_apify:
            can_test = True
            if apify_usage and apify_usage.get("used_usd") is not None:
                quota_summary = f"Apify: ${apify_usage['used_usd']:.2f}/${apify_usage['ceiling_usd']:.2f}/tháng"
            if apify_usage and apify_usage.get("warning"):
                warning = str(apify_usage["warning"])

            if conn_check and not conn_check.get("ok"):
                state = "locked"
                reason = str(conn_check.get("message") or "Key APIFY_API_TOKEN không hợp lệ.")
            elif apify_usage and apify_usage.get("auth_error"):
                state = "locked"
                reason = str(apify_usage.get("message") or "Key APIFY_API_TOKEN không hợp lệ (HTTP 401).")
            elif apify_usage and apify_usage.get("over_budget"):
                state = "temporarily_locked"
                reopens_at = "chu kỳ thanh toán tháng sau"
                reason = str(apify_usage.get("message") or "Apify đã vượt trần chi tiêu tháng.")
            else:
                state = "ready"
                reason = f"Sẵn sàng ({quota_summary})" if quota_summary else "Sẵn sàng (qua Apify)"

        elif name == "tiktok":
            state = "locked"
            reason = "Thiếu khóa APIFY_API_TOKEN trong Cài đặt → Kho Khóa API."

        elif name == "facebook":
            state = "locked"
            reason = "Thiếu APIFY_API_TOKEN để quét tự động Fanpage/Profile Facebook (không có token hãy dán từng link Reel ở cột bên phải)."

        elif name in ("ig_discovery", "ig_hashtag"):
            row = _get_ig_account_row(paths.db_file)
            has_ig = bool(row and secrets.get(str(row["secret_key"])))
            if not has_ig:
                state = "locked"
                reason = "Chưa kết nối tài khoản Instagram Business (tại Duyệt & Lịch đăng) và chưa có APIFY_API_TOKEN."
            else:
                can_test = True
                if conn_check and not conn_check.get("ok"):
                    state = "locked"
                    reason = str(conn_check.get("message") or "Token Instagram Business không hợp lệ hoặc đã hết hạn.")
                elif name == "ig_hashtag":
                    used_tags, reopen_str = _ig_hashtag_quota_info(paths.db_file, now_dt)
                    quota_summary = f"{used_tags}/{MAX_HASHTAGS_PER_7_DAYS} hashtag trong 7 ngày"
                    if used_tags >= MAX_HASHTAGS_PER_7_DAYS:
                        state = "temporarily_locked"
                        reopens_at = reopen_str or "sau 7 ngày"
                        reason = f"Đã chạm giới hạn {quota_summary}, mở lại lúc {reopens_at}."
                    else:
                        state = "ready"
                        reason = f"Sẵn sàng ({quota_summary})"
                else:
                    state = "ready"
                    reason = "Sẵn sàng (Instagram Business)"

        elif name == "ad_library":
            if not secrets.has("META_AD_LIBRARY_TOKEN"):
                state = "locked"
                reason = "Thiếu META_AD_LIBRARY_TOKEN hoặc APIFY_API_TOKEN trong Cài đặt → Kho Khóa API."
            else:
                can_test = True
                if conn_check and not conn_check.get("ok"):
                    state = "locked"
                    reason = str(conn_check.get("message") or "META_AD_LIBRARY_TOKEN không hợp lệ.")
                else:
                    state = "ready"
                    reason = "Sẵn sàng (Meta Ad Library EU)"

        out.append(
            {
                "name": name,
                "label": meta["label"],
                "kinds": kinds,
                "enabled": state == "ready",
                "state": state,
                "reason": reason,
                "mode": mode,
                "mode_label": mode_label if state != "locked" else "",
                "requirement_summary": meta["requirement_summary"],
                "format_hint": meta["format_hint"],
                "notes": meta["notes"],
                "setup_href": meta["setup_href"],
                "setup_label": meta["setup_label"],
                "alt_setup_href": meta["alt_setup_href"],
                "alt_setup_label": meta["alt_setup_label"],
                "reopens_at": reopens_at,
                "quota_summary": quota_summary,
                "warning": warning,
                "can_test": can_test,
                "last_test": (
                    {
                        "ok": bool(conn_check.get("ok")),
                        "message": str(conn_check.get("message") or ""),
                        "checked_at": str(conn_check.get("checked_at") or ""),
                    }
                    if conn_check
                    else None
                ),
                "apify_usage": (
                    {
                        "used_usd": apify_usage.get("used_usd"),
                        "ceiling_usd": apify_usage.get("ceiling_usd"),
                        "checked_at": apify_usage.get("checked_at"),
                    }
                    if (is_apify and has_apify and apify_usage)
                    else None
                ),
            }
        )
    return out


def probe_source_connection(
    paths: AppPaths,
    secrets: SecretsStore,
    source_name: str,
    *,
    http_client: httpx.Client | None = None,
    youtube_api_base: str = YOUTUBE_API_BASE,
    apify_api_base: str = APIFY_API,
    graph_base_url: str = GRAPH_BASE_URL,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Runs ONE cheapest possible live check for `source_name` and persists the result."""
    clean = source_name.strip()
    if clean not in SOURCE_METADATA:
        raise ValueError(f"Nguồn '{clean}' không tồn tại.")

    has_apify = secrets.has(APIFY_TOKEN_KEY)
    fp = _source_credential_fingerprint(paths, secrets, clean)

    if clean == "youtube":
        api_key = (secrets.get("YOUTUBE_API_KEY") or "").strip()
        fmt_err = validate_youtube_api_key_format(api_key)
        if fmt_err:
            if api_key:
                _save_connection_check(paths.db_file, clean, ok=False, message=fmt_err, fingerprint=fp, now_dt=now_dt)
            return {
                "source": clean,
                "ok": False,
                "state": "locked",
                "message": fmt_err,
            }
        own = http_client is None
        client = http_client or httpx.Client(timeout=TEST_HTTP_TIMEOUT_S)
        try:
            resp = client.get(
                f"{youtube_api_base.rstrip('/')}/videos",
                params={"part": "id", "id": "dQw4w9WgXcQ", "key": api_key},
            )
            if resp.status_code == 200:
                add_youtube_quota_used(paths.db_file, VIDEOS_COST_UNITS)
                msg = "Kết nối YouTube Data API v3 thành công (tốn 1 unit)."
                _save_connection_check(paths.db_file, clean, ok=True, message=msg, fingerprint=fp, now_dt=now_dt)
                return {"source": clean, "ok": True, "state": "ready", "message": msg}
            vi_msg, is_auth_err = format_youtube_http_error(resp)
            if resp.status_code == 403 and not is_auth_err:
                reopen = _next_youtube_reset_local_label(paths.db_file, now_dt)
                return {
                    "source": clean,
                    "ok": False,
                    "state": "temporarily_locked",
                    "message": f"YouTube báo hết quota hôm nay (mở lại lúc {reopen}).",
                }
            _save_connection_check(paths.db_file, clean, ok=False, message=vi_msg, fingerprint=fp, now_dt=now_dt)
            return {"source": clean, "ok": False, "state": "locked", "message": vi_msg}
        except Exception as exc:
            return {
                "source": clean,
                "ok": False,
                "state": "ready",
                "message": f"Không kết nối được tới YouTube API ({exc.__class__.__name__}). Thử lại sau.",
            }
        finally:
            if own:
                client.close()

    if has_apify and clean in ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"):
        usage = fetch_apify_usage_cached(
            paths,
            secrets,
            force_refresh=True,
            http_client=http_client,
            api_base=apify_api_base,
            now_dt=now_dt,
        )
        assert usage is not None
        apify_sources = ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library")
        if usage.get("auth_error"):
            msg = str(usage.get("message") or "Key APIFY_API_TOKEN không hợp lệ (HTTP 401).")
            for s in apify_sources:
                _save_connection_check(paths.db_file, s, ok=False, message=msg, fingerprint=fp, now_dt=now_dt)
            return {"source": clean, "ok": False, "state": "locked", "message": msg, "apify_usage": usage}
        if usage.get("warning"):
            return {"source": clean, "ok": False, "state": "ready", "message": str(usage["warning"]), "apify_usage": usage}
        if usage.get("over_budget"):
            msg = str(usage.get("message") or "Apify đã vượt trần chi tiêu tháng.")
            for s in apify_sources:
                _save_connection_check(paths.db_file, s, ok=True, message="Token hợp lệ nhưng đã vượt trần tháng.", fingerprint=fp, now_dt=now_dt)
            return {"source": clean, "ok": False, "state": "temporarily_locked", "message": msg, "apify_usage": usage}
        msg = f"Kết nối Apify thành công ({usage.get('message')})."
        for s in apify_sources:
            _save_connection_check(paths.db_file, s, ok=True, message=msg, fingerprint=fp, now_dt=now_dt)
        return {"source": clean, "ok": True, "state": "ready", "message": msg, "apify_usage": usage}

    if clean == "tiktok":
        return {
            "source": clean,
            "ok": False,
            "state": "locked",
            "message": "Chưa cài APIFY_API_TOKEN trong Cài đặt → Kho Khóa API.",
        }

    if clean == "facebook":
        return {
            "source": clean,
            "ok": False,
            "state": "locked",
            "message": FACEBOOK_MANUAL_REASON,
        }

    if clean in ("ig_discovery", "ig_hashtag"):
        row = _get_ig_account_row(paths.db_file)
        tok = secrets.get(str(row["secret_key"])) if row else None
        if not row or not tok:
            return {
                "source": clean,
                "ok": False,
                "state": "locked",
                "message": "Chưa kết nối tài khoản Instagram Business hoặc APIFY_API_TOKEN.",
            }
        ig_id = str(row["external_id"])
        own = http_client is None
        client = http_client or httpx.Client(timeout=TEST_HTTP_TIMEOUT_S)
        try:
            resp = client.get(
                f"{graph_base_url.rstrip('/')}/{ig_id}",
                params={"fields": "id,username", "access_token": tok},
            )
            if resp.status_code == 200:
                uname = str((resp.json() or {}).get("username") or ig_id)
                msg = f"Kết nối Instagram Business (@{uname}) thành công."
                for s in ("ig_discovery", "ig_hashtag"):
                    _save_connection_check(paths.db_file, s, ok=True, message=msg, fingerprint=fp, now_dt=now_dt)
                return {"source": clean, "ok": True, "state": "ready", "message": msg}
            err_msg = _extract_api_error(resp)
            msg = f"Token Instagram Business không hợp lệ hoặc hết hạn (HTTP {resp.status_code}{': ' + err_msg if err_msg else ''})."
            for s in ("ig_discovery", "ig_hashtag"):
                _save_connection_check(paths.db_file, s, ok=False, message=msg, fingerprint=fp, now_dt=now_dt)
            return {"source": clean, "ok": False, "state": "locked", "message": msg}
        except Exception as exc:
            return {
                "source": clean,
                "ok": False,
                "state": "ready",
                "message": f"Không kết nối được tới Meta Graph API ({exc.__class__.__name__}).",
            }
        finally:
            if own:
                client.close()

    # ad_library (official Meta token)
    token = secrets.get("META_AD_LIBRARY_TOKEN") or ""
    if not token:
        return {
            "source": clean,
            "ok": False,
            "state": "locked",
            "message": "Chưa cài META_AD_LIBRARY_TOKEN hoặc APIFY_API_TOKEN.",
        }
    own = http_client is None
    client = http_client or httpx.Client(timeout=TEST_HTTP_TIMEOUT_S)
    try:
        resp = client.get(
            f"{graph_base_url.rstrip('/')}/ads_archive",
            params={
                "ad_reached_countries": '["DE"]',
                "search_terms": "test",
                "limit": 1,
                "fields": "id",
                "access_token": token,
            },
        )
        if resp.status_code == 200:
            msg = "Kết nối Meta Ad Library API thành công."
            _save_connection_check(paths.db_file, clean, ok=True, message=msg, fingerprint=fp, now_dt=now_dt)
            return {"source": clean, "ok": True, "state": "ready", "message": msg}
        err_msg = _extract_api_error(resp)
        msg = f"META_AD_LIBRARY_TOKEN không hợp lệ hoặc chưa xác minh danh tính (HTTP {resp.status_code}{': ' + err_msg if err_msg else ''})."
        _save_connection_check(paths.db_file, clean, ok=False, message=msg, fingerprint=fp, now_dt=now_dt)
        return {"source": clean, "ok": False, "state": "locked", "message": msg}
    except Exception as exc:
        return {
            "source": clean,
            "ok": False,
            "state": "ready",
            "message": f"Không kết nối được tới Meta Ad Library API ({exc.__class__.__name__}).",
        }
    finally:
        if own:
            client.close()


def _extract_api_error(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or "")[:120]
            if isinstance(err, str):
                return err[:120]
    except Exception:
        pass
    return ""


def check_ai_readiness(
    paths: AppPaths,
    secrets: SecretsStore,
    *,
    claude_finder: Callable[[], str | None] = find_claude_binary,
) -> dict[str, Any]:
    """Checks whether at least one AI provider is available for post-scan analysis & suggestions."""
    providers: list[str] = []
    try:
        if claude_finder():
            providers.append("Claude CLI")
    except Exception:
        pass
    if secrets.has("GEMINI_API_KEY"):
        providers.append("Gemini API")
    cfg = load_settings(paths.config_file)
    claude_mode = getattr(cfg.ai, "claude_provider_mode", "official")
    if claude_mode == "third_party":
        if cfg.ai.claude_base_url.strip() and secrets.has("ANTHROPIC_THIRD_PARTY_API_KEY"):
            providers.append("Anthropic (Bên thứ 3)")
    elif secrets.has("ANTHROPIC_API_KEY"):
        providers.append("Anthropic (Chính hãng)")
    if secrets.has("MUSE_API_KEY"):
        providers.append("Muse API")
    try:
        pooled = list_pooled_keys(paths, secrets_store=secrets)
        for pk in pooled:
            if pk.get("enabled") and pk.get("configured") and pk.get("provider") in (
                "gemini",
                "claude",
                "openai_compat",
                "muse",
            ):
                label = f"Bể khóa ({pk['provider']})"
                if label not in providers:
                    providers.append(label)
    except Exception:
        pass

    ready = len(providers) > 0
    return {
        "ready": ready,
        "providers": providers,
        "warning": (
            None
            if ready
            else "Chưa có AI (Claude CLI hoặc GEMINI_API_KEY / ANTHROPIC_API_KEY) — vẫn quét được xu hướng & điểm số, nhưng sẽ không tự phân tích video hay đề xuất kịch bản."
        ),
        "setup_href": "/settings?tab=keys",
    }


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


def evaluate_trends_readiness(
    paths: AppPaths,
    secrets: SecretsStore,
    workspace_id: int,
    *,
    check_apify_live: bool = True,
    apify_usage_override: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    apify_api_base: str = APIFY_API,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Computes full readiness snapshot for `/trends` and `POST /api/v1/trends/scan`."""
    sources = evaluate_source_statuses(
        paths,
        secrets,
        check_apify_live=check_apify_live,
        apify_usage_override=apify_usage_override,
        http_client=http_client,
        apify_api_base=apify_api_base,
        now_dt=now_dt,
    )
    source_by_name = {s["name"]: s for s in sources}
    watchlist = query_all(
        paths.db_file,
        "SELECT * FROM watch_items WHERE workspace_id = ? ORDER BY source, id ASC",
        (int(workspace_id),),
    )

    enabled_items = [w for w in watchlist if int(w.get("enabled") or 0) == 1]
    runnable_items: list[dict[str, Any]] = []
    skipped_items: list[dict[str, Any]] = []

    for w in enabled_items:
        src_name = str(w["source"])
        s_info = source_by_name.get(src_name)
        if s_info and s_info["state"] == "ready":
            runnable_items.append(w)
        else:
            skipped_items.append(
                {
                    "id": int(w["id"]),
                    "source": src_name,
                    "source_label": s_info["label"] if s_info else src_name,
                    "kind": str(w["kind"]),
                    "value": str(w["value"]),
                    "state": s_info["state"] if s_info else "locked",
                    "reason": s_info["reason"] if s_info else f"Nguồn '{src_name}' không tồn tại.",
                }
            )

    ready_sources_count = sum(1 for s in sources if s["state"] == "ready")
    eta = estimate_scan_duration(paths.db_file, runnable_items)

    can_scan = len(runnable_items) > 0
    if can_scan:
        scan_state = "partial" if skipped_items else "ready"
        scan_reason = (
            f"Sẽ quét {len(runnable_items)} mục sẵn sàng và bỏ qua {len(skipped_items)} mục đang bị khóa/tạm khóa."
            if skipped_items
            else f"Sẵn sàng quét {len(runnable_items)} mục ({eta['label']})."
        )
    else:
        scan_state = "blocked"
        if not enabled_items:
            if ready_sources_count == 0:
                scan_reason = (
                    "Chưa thể quét: chưa cài khóa API cho nguồn nào và danh sách theo dõi đang trống. "
                    "Hãy cài ít nhất 1 khóa API bên dưới rồi thêm từ khóa hoặc kênh cần theo dõi."
                )
            else:
                scan_reason = (
                    "Chưa thể quét: danh sách theo dõi của Workspace này đang trống. "
                    "Hãy thêm ít nhất 1 từ khóa, hashtag hoặc kênh thuộc nguồn đang Sẵn sàng."
                )
        else:
            distinct_reasons = list(
                dict.fromkeys(f"{it['source_label']} ({it['reason']})" for it in skipped_items)
            )
            scan_reason = (
                f"Chưa thể quét: cả {len(skipped_items)} mục đang theo dõi đều thuộc nguồn bị khóa/tạm khóa — "
                + "; ".join(distinct_reasons[:2])
            )

    return {
        "watchlist": watchlist,
        "sources": sources,
        "scan_readiness": {
            "can_scan": can_scan,
            "state": scan_state,
            "reason": scan_reason,
            "runnable_count": len(runnable_items),
            "skipped_count": len(skipped_items),
            "skipped_items": skipped_items,
            "ready_sources_count": ready_sources_count,
            "total_sources_count": len(sources),
            "estimated_seconds": eta["estimated_s"],
            "estimated_min_seconds": eta["min_s"],
            "estimated_max_seconds": eta["max_s"],
            "estimated_label": eta["label"],
            "eta_learned": eta["learned"],
            "setup_href": "/settings?tab=keys",
        },
        "ai_readiness": check_ai_readiness(paths, secrets),
        "link_readiness": get_pasted_link_readiness(paths, now_dt=now_dt),
    }
