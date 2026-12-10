"""3-level trend source status evaluation and live connection probing."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from videocreator.db import get_setting, query_one, set_setting
from videocreator.jsonutil import loads_or
from videocreator.localday import app_timezone
from videocreator.paths import AppPaths
from videocreator.posting.meta_auth import GRAPH_BASE_URL
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.trends.apify import APIFY_SOURCE_CLASSES, APIFY_TOKEN_KEY
from videocreator.trends.apify_client import APIFY_API
from videocreator.trends.facebook import FACEBOOK_MANUAL_REASON
from videocreator.trends.ig_hashtag import MAX_HASHTAGS_PER_7_DAYS
from videocreator.trends.readiness import CANONICAL_SOURCE_ORDER, SOURCE_METADATA
from videocreator.trends.readiness.apify import (
    fetch_apify_usage_cached,
    get_cached_apify_usage,
    secret_fingerprint,
)
from videocreator.trends.scan import build_trend_sources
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

TEST_HTTP_TIMEOUT_S = 10.0
_StatusEval = tuple[str, str, str | None, str | None, bool, str | None]


def _conn_check_key(source_name: str) -> str:
    return f"trend_conn_check:{source_name}"


def _load_connection_check(db_file: Path, source_name: str, expected_fp: str) -> dict[str, Any] | None:
    if not expected_fp:
        return None
    data = loads_or(get_setting(db_file, _conn_check_key(source_name), ""), None)
    if not isinstance(data, dict) or str(data.get("fingerprint") or "") != expected_fp:
        return None
    return data


def _save_connection_check(
    db_file: Path, source_name: str, *, ok: bool, message: str, fingerprint: str, now_dt: datetime | None = None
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
        "SELECT external_id, secret_key FROM accounts WHERE platform = 'instagram' AND enabled = 1 ORDER BY id ASC LIMIT 1",
    )


def _source_credential_fingerprint(paths: AppPaths, secrets: SecretsStore, source_name: str) -> str:
    if source_name == "youtube":
        return secret_fingerprint(secrets.get("YOUTUBE_API_KEY"))
    apify_tok = secrets.get(APIFY_TOKEN_KEY)
    if apify_tok and source_name in ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"):
        return f"apify:{secret_fingerprint(apify_tok)}"
    if source_name in ("ig_discovery", "ig_hashtag"):
        row = _get_ig_account_row(paths.db_file)
        if row:
            tok = secrets.get(str(row["secret_key"]))
            if tok:
                return f"ig:{row['external_id']}:{secret_fingerprint(tok)}"
        return ""
    if source_name == "ad_library":
        return f"meta:{secret_fingerprint(secrets.get('META_AD_LIBRARY_TOKEN'))}" if secrets.has("META_AD_LIBRARY_TOKEN") else ""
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
    entries = loads_or(get_setting(db_file, "ig_hashtag_7d", ""), None)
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


def _evaluate_youtube_status(
    paths: AppPaths,
    secrets: SecretsStore,
    conn_check: dict[str, Any] | None,
    now_dt: datetime | None,
) -> _StatusEval:
    fmt_err = validate_youtube_api_key_format(secrets.get("YOUTUBE_API_KEY"))
    if fmt_err:
        return "locked", fmt_err, None, None, False, None
    used = get_youtube_quota_used(paths.db_file)
    quota_summary = f"{used:,}/{DAILY_YOUTUBE_QUOTA_LIMIT:,} units hôm nay"
    if conn_check and not conn_check.get("ok"):
        reason = str(conn_check.get("message") or "Key YOUTUBE_API_KEY không hợp lệ.")
        return "locked", reason, None, quota_summary, True, None
    if used + SEARCH_COST_UNITS + VIDEOS_COST_UNITS > DAILY_YOUTUBE_QUOTA_LIMIT:
        reopens_at = _next_youtube_reset_local_label(paths.db_file, now_dt)
        reason = f"Hết quota YouTube hôm nay ({quota_summary}), mở lại lúc {reopens_at}."
        return "temporarily_locked", reason, reopens_at, quota_summary, True, None
    return "ready", f"Sẵn sàng ({quota_summary})", None, quota_summary, True, None


def _evaluate_apify_status(
    apify_usage: dict[str, Any] | None,
    conn_check: dict[str, Any] | None,
) -> _StatusEval:
    quota_summary = (
        f"Apify: ${apify_usage['used_usd']:.2f}/${apify_usage['ceiling_usd']:.2f}/tháng"
        if (apify_usage and apify_usage.get("used_usd") is not None)
        else None
    )
    warning = str(apify_usage["warning"]) if (apify_usage and apify_usage.get("warning")) else None
    if conn_check and not conn_check.get("ok"):
        reason = str(conn_check.get("message") or "Key APIFY_API_TOKEN không hợp lệ.")
        return "locked", reason, None, quota_summary, True, warning
    if apify_usage and apify_usage.get("auth_error"):
        reason = str(apify_usage.get("message") or "Key APIFY_API_TOKEN không hợp lệ (HTTP 401).")
        return "locked", reason, None, quota_summary, True, warning
    if apify_usage and apify_usage.get("over_budget"):
        reason = str(apify_usage.get("message") or "Apify đã vượt trần chi tiêu tháng.")
        return "temporarily_locked", reason, "chu kỳ thanh toán tháng sau", quota_summary, True, warning
    reason = f"Sẵn sàng ({quota_summary})" if quota_summary else "Sẵn sàng (qua Apify)"
    return "ready", reason, None, quota_summary, True, warning


def _evaluate_ig_official_status(
    paths: AppPaths,
    secrets: SecretsStore,
    name: str,
    conn_check: dict[str, Any] | None,
    now_dt: datetime | None,
) -> _StatusEval:
    row = _get_ig_account_row(paths.db_file)
    if not (row and secrets.get(str(row["secret_key"]))):
        return (
            "locked",
            "Chưa kết nối tài khoản Instagram Business (tại Duyệt & Lịch đăng) và chưa có APIFY_API_TOKEN.",
            None,
            None,
            False,
            None,
        )
    if conn_check and not conn_check.get("ok"):
        reason = str(conn_check.get("message") or "Token Instagram Business không hợp lệ hoặc đã hết hạn.")
        return "locked", reason, None, None, True, None
    if name == "ig_hashtag":
        used_tags, reopen_str = _ig_hashtag_quota_info(paths.db_file, now_dt)
        quota_summary = f"{used_tags}/{MAX_HASHTAGS_PER_7_DAYS} hashtag trong 7 ngày"
        if used_tags >= MAX_HASHTAGS_PER_7_DAYS:
            reopens_at = reopen_str or "sau 7 ngày"
            reason = f"Đã chạm giới hạn {quota_summary}, mở lại lúc {reopens_at}."
            return "temporarily_locked", reason, reopens_at, quota_summary, True, None
        return "ready", f"Sẵn sàng ({quota_summary})", None, quota_summary, True, None
    return "ready", "Sẵn sàng (Instagram Business)", None, None, True, None


def _evaluate_single_source_state(
    paths: AppPaths,
    secrets: SecretsStore,
    name: str,
    *,
    is_apify: bool,
    has_apify: bool,
    apify_usage: dict[str, Any] | None,
    conn_check: dict[str, Any] | None,
    now_dt: datetime | None,
) -> _StatusEval:
    if name == "youtube":
        return _evaluate_youtube_status(paths, secrets, conn_check, now_dt)
    if is_apify and has_apify:
        return _evaluate_apify_status(apify_usage, conn_check)
    if name == "tiktok":
        return "locked", "Thiếu khóa APIFY_API_TOKEN trong Cài đặt → Kho Khóa API.", None, None, False, None
    if name == "facebook":
        return (
            "locked",
            "Thiếu APIFY_API_TOKEN để quét tự động Fanpage/Profile Facebook (không có token hãy dán từng link Reel ở cột bên phải).",
            None,
            None,
            False,
            None,
        )
    if name in ("ig_discovery", "ig_hashtag"):
        return _evaluate_ig_official_status(paths, secrets, name, conn_check, now_dt)
    if not secrets.has("META_AD_LIBRARY_TOKEN"):
        return (
            "locked",
            "Thiếu META_AD_LIBRARY_TOKEN hoặc APIFY_API_TOKEN trong Cài đặt → Kho Khóa API.",
            None,
            None,
            False,
            None,
        )
    if conn_check and not conn_check.get("ok"):
        reason = str(conn_check.get("message") or "META_AD_LIBRARY_TOKEN không hợp lệ.")
        return "locked", reason, None, None, True, None
    return "ready", "Sẵn sàng (Meta Ad Library EU)", None, None, True, None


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
        apify_usage = (
            fetch_apify_usage_cached(
                paths, secrets, http_client=http_client, api_base=apify_api_base, now_dt=now_dt
            )
            if check_apify_live
            else get_cached_apify_usage(paths, secrets)
        )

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
        state, reason, reopens_at, quota_summary, can_test, warning = _evaluate_single_source_state(
            paths,
            secrets,
            name,
            is_apify=is_apify,
            has_apify=has_apify,
            apify_usage=apify_usage,
            conn_check=conn_check,
            now_dt=now_dt,
        )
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


def _probe_youtube_connection(
    paths: AppPaths, secrets: SecretsStore, fp: str, *, http_client: httpx.Client | None, youtube_api_base: str, now_dt: datetime | None
) -> dict[str, Any]:
    api_key = (secrets.get("YOUTUBE_API_KEY") or "").strip()
    fmt_err = validate_youtube_api_key_format(api_key)
    if fmt_err:
        if api_key:
            _save_connection_check(paths.db_file, "youtube", ok=False, message=fmt_err, fingerprint=fp, now_dt=now_dt)
        return {"source": "youtube", "ok": False, "state": "locked", "message": fmt_err}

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
            _save_connection_check(paths.db_file, "youtube", ok=True, message=msg, fingerprint=fp, now_dt=now_dt)
            return {"source": "youtube", "ok": True, "state": "ready", "message": msg}
        vi_msg, is_auth_err = format_youtube_http_error(resp)
        if resp.status_code == 403 and not is_auth_err:
            reopen = _next_youtube_reset_local_label(paths.db_file, now_dt)
            return {
                "source": "youtube",
                "ok": False,
                "state": "temporarily_locked",
                "message": f"YouTube báo hết quota hôm nay (mở lại lúc {reopen}).",
            }
        _save_connection_check(paths.db_file, "youtube", ok=False, message=vi_msg, fingerprint=fp, now_dt=now_dt)
        return {"source": "youtube", "ok": False, "state": "locked", "message": vi_msg}
    except Exception as exc:
        return {
            "source": "youtube",
            "ok": False,
            "state": "ready",
            "message": f"Không kết nối được tới YouTube API ({exc.__class__.__name__}). Thử lại sau.",
        }
    finally:
        if own:
            client.close()


def _probe_apify_connection(
    paths: AppPaths, secrets: SecretsStore, clean: str, fp: str, *, http_client: httpx.Client | None, apify_api_base: str, now_dt: datetime | None
) -> dict[str, Any]:
    usage = fetch_apify_usage_cached(
        paths, secrets, force_refresh=True, http_client=http_client, api_base=apify_api_base, now_dt=now_dt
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


def _probe_ig_connection(
    paths: AppPaths, secrets: SecretsStore, clean: str, fp: str, *, http_client: httpx.Client | None, graph_base_url: str, now_dt: datetime | None
) -> dict[str, Any]:
    row = _get_ig_account_row(paths.db_file)
    tok = secrets.get(str(row["secret_key"])) if row else None
    if not row or not tok:
        return {"source": clean, "ok": False, "state": "locked", "message": "Chưa kết nối tài khoản Instagram Business hoặc APIFY_API_TOKEN."}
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


def _probe_ad_library_connection(
    paths: AppPaths, secrets: SecretsStore, clean: str, fp: str, *, http_client: httpx.Client | None, graph_base_url: str, now_dt: datetime | None
) -> dict[str, Any]:
    token = secrets.get("META_AD_LIBRARY_TOKEN") or ""
    if not token:
        return {"source": clean, "ok": False, "state": "locked", "message": "Chưa cài META_AD_LIBRARY_TOKEN hoặc APIFY_API_TOKEN."}
    own = http_client is None
    client = http_client or httpx.Client(timeout=TEST_HTTP_TIMEOUT_S)
    try:
        resp = client.get(
            f"{graph_base_url.rstrip('/')}/ads_archive",
            params={"ad_reached_countries": '["DE"]', "search_terms": "test", "limit": 1, "fields": "id", "access_token": token},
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

    fp = _source_credential_fingerprint(paths, secrets, clean)
    if clean == "youtube":
        return _probe_youtube_connection(
            paths, secrets, fp, http_client=http_client, youtube_api_base=youtube_api_base, now_dt=now_dt
        )
    if secrets.has(APIFY_TOKEN_KEY) and clean in ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"):
        return _probe_apify_connection(
            paths, secrets, clean, fp, http_client=http_client, apify_api_base=apify_api_base, now_dt=now_dt
        )
    if clean == "tiktok":
        return {
            "source": clean,
            "ok": False,
            "state": "locked",
            "message": "Chưa cài APIFY_API_TOKEN trong Cài đặt → Kho Khóa API.",
        }
    if clean == "facebook":
        return {"source": clean, "ok": False, "state": "locked", "message": FACEBOOK_MANUAL_REASON}
    if clean in ("ig_discovery", "ig_hashtag"):
        return _probe_ig_connection(
            paths, secrets, clean, fp, http_client=http_client, graph_base_url=graph_base_url, now_dt=now_dt
        )
    return _probe_ad_library_connection(
        paths, secrets, clean, fp, http_client=http_client, graph_base_url=graph_base_url, now_dt=now_dt
    )


__all__ = [
    "TEST_HTTP_TIMEOUT_S",
    "evaluate_source_statuses",
    "probe_source_connection",
]
