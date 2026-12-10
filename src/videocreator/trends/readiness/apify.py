"""Apify monthly spend cache and secret fingerprinting."""
from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime
from typing import Any

import httpx

from videocreator.config import load_settings
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.trends.apify import APIFY_TOKEN_KEY
from videocreator.trends.apify_client import APIFY_API, RUN_CHARGE_CAP_USD, check_budget

logger = logging.getLogger("videocreator.trends.readiness")

APIFY_USAGE_CACHE_TTL_S = 600.0  # 10 minutes
APIFY_HTTP_TIMEOUT_S = 8.0

_APIFY_USAGE_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def secret_fingerprint(secret_value: str | None) -> str:
    if not secret_value:
        return ""
    return hashlib.sha256(secret_value.encode("utf-8")).hexdigest()[:16]


def clear_apify_usage_cache() -> None:
    _APIFY_USAGE_CACHE.clear()


def get_cached_apify_usage(paths: AppPaths, secrets: SecretsStore) -> dict[str, Any] | None:
    """Last fetched Apify usage while still fresh, without any network call."""
    tok = secrets.get(APIFY_TOKEN_KEY)
    if not tok:
        return None
    cached = _APIFY_USAGE_CACHE.get((str(paths.db_file), secret_fingerprint(tok)))
    if cached is not None and time.monotonic() < cached[0]:
        return cached[1]
    return None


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
    fp = secret_fingerprint(token)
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


__all__ = [
    "APIFY_HTTP_TIMEOUT_S",
    "APIFY_USAGE_CACHE_TTL_S",
    "clear_apify_usage_cache",
    "fetch_apify_usage_cached",
    "get_cached_apify_usage",
    "secret_fingerprint",
]
