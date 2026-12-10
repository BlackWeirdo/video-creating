"""Pre-publish offer verification (source_url health, price drift, stock availability, 6h cache — WP-2.2)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from videocreator.db import get_conn
from videocreator.net_safety import is_public_http_url
from videocreator.catalog.offer_profiles import format_price_fact
from videocreator.catalog.offers import get_offer
from videocreator.catalog.page_html import PageFetchError, fetch_page, parse_offer_page_html
from videocreator.paths import AppPaths
from videocreator.timeutil import parse_iso_utc, utc_now, utc_now_iso

OFFER_CHECK_CACHE_TTL = timedelta(hours=6)
_OUT_OF_STOCK_TOKENS: tuple[str, ...] = ("outofstock", "soldout", "discontinued")


def _persist_check_result(
    db_file: Path,
    offer_id: int,
    result: dict[str, Any],
    now_utc: datetime,
) -> None:
    now_iso = utc_now_iso(now_utc)
    payload = json.dumps(result, ensure_ascii=False)
    with get_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE offers
            SET checked_at = ?, check_json = ?, last_checked_at = ?
            WHERE id = ?
            """,
            (now_iso, payload, now_iso, int(offer_id)),
        )


def check_offer_before_publish(
    paths: AppPaths,
    offer_id: int,
    *,
    allow_private_hosts: bool = False,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Checks `offers.source_url` before publishing a promo post (D8–D12).

    Returns `{"status": "ok" | "unverified" | "blocked", "reason": str, "dead_link": bool}`.
    Network/timeout/5xx errors return `"unverified"` without writing the 6h cache.
    """
    oid = int(offer_id)
    offer = get_offer(paths.db_file, oid)
    if offer is None:
        return {
            "status": "blocked",
            "reason": f"Không tìm thấy Offer #{oid}",
            "dead_link": False,
        }

    cur_status = str(offer.get("status") or "")
    if cur_status != "active":
        return {
            "status": "blocked",
            "reason": f"Offer đang {cur_status}",
            "dead_link": False,
        }

    now_utc = utc_now(now_dt)
    checked_at_raw = offer.get("checked_at")
    if checked_at_raw:
        checked_dt = parse_iso_utc(str(checked_at_raw))
        cached = offer.get("check")
        if (
            checked_dt is not None
            and timedelta(0) <= (now_utc - checked_dt) < OFFER_CHECK_CACHE_TTL
            and isinstance(cached, dict)
            and cached.get("status") in ("ok", "unverified", "blocked")
        ):
            return {
                "status": str(cached["status"]),
                "reason": str(cached.get("reason") or ""),
                "dead_link": bool(cached.get("dead_link", False)),
            }

    # D8: Only ever fetch `source_url`, NEVER `affiliate_url`.
    source_url = str(offer.get("source_url") or "").strip()
    if not source_url:
        res = {
            "status": "unverified",
            "reason": "Offer không có link trang gốc (source_url)",
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res

    url_check = lambda u: is_public_http_url(u, allow_private_hosts=allow_private_hosts)
    try:
        html_text = fetch_page(source_url, url_check=url_check)
    except PageFetchError as exc:
        code = exc.status_code
        if code is None or code >= 500:
            return {
                "status": "unverified",
                "reason": f"không kết nối được trang sản phẩm ({exc})",
                "dead_link": False,
            }
        if code in (404, 410):
            res = {
                "status": "blocked",
                "reason": f"link sản phẩm không còn tồn tại (HTTP {code})",
                "dead_link": True,
            }
            _persist_check_result(paths.db_file, oid, res, now_utc)
            return res
        res = {
            "status": "unverified",
            "reason": f"trang chặn kiểm tự động (HTTP {code})",
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res
    except Exception as exc:
        res = {
            "status": "unverified",
            "reason": f"không đọc được trang ({exc})",
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res

    try:
        parsed = parse_offer_page_html(html_text, base_url=source_url)
    except Exception as exc:
        res = {
            "status": "unverified",
            "reason": f"lỗi phân tích trang ({exc})",
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res

    # D11: OutOfStock / SoldOut / Discontinued -> blocked (do not pause offer)
    avail_raw = str(parsed.get("availability") or "").strip()
    avail_compact = re.sub(r"[\s_-]+", "", avail_raw.lower())
    if any(tok in avail_compact for tok in _OUT_OF_STOCK_TOKENS):
        res = {
            "status": "blocked",
            "reason": f"sản phẩm đang hết hàng ({avail_raw})",
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res

    # D10: Compare page price against `offers.price` when currency matches (> 5% drift -> blocked)
    page_price = parsed.get("price")
    saved_price = offer.get("price")
    page_currency = str(parsed.get("currency") or "VND").strip().upper()
    saved_currency = str(offer.get("currency") or "VND").strip().upper()

    if (
        page_price is not None
        and saved_price is not None
        and page_currency == saved_currency
    ):
        p_val = float(page_price)
        s_val = float(saved_price)
        exceeded = (
            (abs(p_val - s_val) / s_val) > (0.05 + 1e-9)
            if s_val > 0
            else p_val > 0
        )
        if exceeded:
            x_txt = format_price_fact(p_val, page_currency)
            y_txt = format_price_fact(s_val, saved_currency)
            res = {
                "status": "blocked",
                "reason": f"giá trang {x_txt} khác giá đã lưu {y_txt}",
                "dead_link": False,
            }
            _persist_check_result(paths.db_file, oid, res, now_utc)
            return res

    # D9: Missing price or missing availability -> `unverified` (post still publishes)
    if page_price is None or not avail_raw:
        if page_price is None and not avail_raw:
            missing_reason = "trang không có giá và tình trạng hàng"
        elif page_price is None:
            missing_reason = "trang không có giá số"
        else:
            missing_reason = "trang không có thông tin tồn kho (availability)"
        res = {
            "status": "unverified",
            "reason": missing_reason,
            "dead_link": False,
        }
        _persist_check_result(paths.db_file, oid, res, now_utc)
        return res

    res = {
        "status": "ok",
        "reason": "",
        "dead_link": False,
    }
    _persist_check_result(paths.db_file, oid, res, now_utc)
    return res
