"""Offer URL attribution helpers, profile parsing, and field validation (WP-1.2)."""
from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlparse

from videocreator.config import Settings
from videocreator.jsonutil import loads_or

VALID_OFFER_KINDS: tuple[str, ...] = ("own", "affiliate")
VALID_OFFER_STATUSES: tuple[str, ...] = ("active", "paused", "expired")

ALLOWED_PROFILE_KEYS: frozenset[str] = frozenset(
    {"usp", "pains", "personas", "objections", "cta", "compliance_notes"}
)
PROFILE_LIST_KEYS: frozenset[str] = frozenset(
    {"usp", "pains", "personas", "objections"}
)
PROFILE_STR_KEYS: frozenset[str] = frozenset({"cta", "compliance_notes"})

ALLOWED_PATCH_KEYS: frozenset[str] = frozenset(
    {
        "name",
        "material",
        "facts",
        "kind",
        "source_url",
        "affiliate_url",
        "network",
        "price",
        "currency",
        "commission_pct",
        "profile",
        "status",
        "last_checked_at",
    }
)


def is_http_url(url: str) -> bool:
    clean = str(url or "").strip()
    if not clean:
        return False
    parsed = urlparse(clean)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


SUB_ID_PLACEHOLDER_RE = re.compile(r"\{sub_id\}|%7[bB]sub_id%7[dD]")


def has_sub_id_placeholder(url: str) -> bool:
    return bool(SUB_ID_PLACEHOLDER_RE.search(str(url or "")))


def resolve_network_sub_id_param(network: str, settings: Settings | None) -> str:
    if settings is None:
        return ""
    net_key = str(network or "").strip().lower()
    if not net_key:
        return ""
    for cfg_key, net_cfg in settings.affiliate.networks.items():
        if str(cfg_key).strip().lower() == net_key:
            return str(net_cfg.sub_id_param or "").strip()
    return ""


def compute_offer_attributable(
    *,
    kind: str,
    source_url: str,
    affiliate_url: str,
    network: str,
    settings: Settings | None = None,
) -> bool:
    if kind == "own":
        return bool(str(source_url or "").strip())
    if kind == "affiliate":
        if has_sub_id_placeholder(affiliate_url):
            return True
        return bool(resolve_network_sub_id_param(network, settings))
    return False


def default_offer_profile() -> dict[str, Any]:
    return {
        "usp": [],
        "pains": [],
        "personas": [],
        "objections": [],
        "cta": "",
        "compliance_notes": "",
    }


def parse_stored_profile(raw: Any) -> dict[str, Any]:
    parsed = loads_or(raw, {}) if isinstance(raw, str) else raw
    out = default_offer_profile()
    if not isinstance(parsed, dict):
        return out
    for k in PROFILE_LIST_KEYS:
        val = parsed.get(k)
        if isinstance(val, list):
            out[k] = [str(x).strip() for x in val if isinstance(x, str) and x.strip()]
    for k in PROFILE_STR_KEYS:
        val = parsed.get(k)
        if isinstance(val, str):
            out[k] = val.strip()
    return out


def validate_and_merge_profile(
    current: dict[str, Any], incoming: Any
) -> dict[str, Any]:
    if not isinstance(incoming, dict):
        raise ValueError("Trường 'profile' phải là object JSON.")
    unknown = sorted(str(k) for k in incoming.keys() if k not in ALLOWED_PROFILE_KEYS)
    if unknown:
        raise ValueError(
            f"Khóa profile không hợp lệ: {', '.join(unknown)}. "
            "Chỉ chấp nhận: usp, pains, personas, objections, cta, compliance_notes."
        )
    merged = {
        "usp": list(current.get("usp") or []),
        "pains": list(current.get("pains") or []),
        "personas": list(current.get("personas") or []),
        "objections": list(current.get("objections") or []),
        "cta": str(current.get("cta") or ""),
        "compliance_notes": str(current.get("compliance_notes") or ""),
    }
    for k in PROFILE_LIST_KEYS:
        if k in incoming:
            val = incoming[k]
            if not isinstance(val, list) or any(not isinstance(x, str) for x in val):
                raise ValueError(f"Trường profile.{k} phải là danh sách chuỗi văn bản.")
            merged[k] = [x.strip()[:300] for x in val if x.strip()][:20]
    for k in PROFILE_STR_KEYS:
        if k in incoming:
            val = incoming[k]
            if not isinstance(val, str):
                raise ValueError(f"Trường profile.{k} phải là chuỗi văn bản.")
            merged[k] = val.strip()[:600]
    return merged


def validate_number_or_none(
    val: Any,
    *,
    field_label: str,
    min_val: float | None = None,
    max_val: float | None = None,
) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{field_label} phải là số hợp lệ.")
    num = float(val)
    if not math.isfinite(num):
        raise ValueError(f"{field_label} phải là số hữu hạn.")
    if min_val is not None and num < min_val:
        raise ValueError(f"{field_label} phải >= {min_val:g}.")
    if max_val is not None and num > max_val:
        raise ValueError(f"{field_label} phải <= {max_val:g}.")
    return num


def validate_offer_urls(kind: str, source_url: str, affiliate_url: str) -> tuple[str, str]:
    clean_source = source_url.strip()
    clean_aff = affiliate_url.strip()
    if clean_source and not is_http_url(clean_source):
        raise ValueError("source_url phải bắt đầu bằng http:// hoặc https://.")
    if kind == "affiliate":
        if not clean_aff or not is_http_url(clean_aff):
            raise ValueError(
                "Offer affiliate bắt buộc phải có affiliate_url hợp lệ bắt đầu bằng http:// hoặc https://."
            )
    elif clean_aff and not is_http_url(clean_aff):
        raise ValueError("affiliate_url phải bắt đầu bằng http:// hoặc https://.")
    return clean_source, clean_aff


def format_price_fact(price: float | None, currency: str) -> str:
    if price is None:
        return ""
    if price == int(price):
        return f"{int(price):,} {currency}".replace(",", ".")
    return f"{price:g} {currency}"


__all__ = [
    "ALLOWED_PATCH_KEYS",
    "ALLOWED_PROFILE_KEYS",
    "PROFILE_LIST_KEYS",
    "PROFILE_STR_KEYS",
    "SUB_ID_PLACEHOLDER_RE",
    "VALID_OFFER_KINDS",
    "VALID_OFFER_STATUSES",
    "compute_offer_attributable",
    "default_offer_profile",
    "format_price_fact",
    "has_sub_id_placeholder",
    "is_http_url",
    "parse_stored_profile",
    "resolve_network_sub_id_param",
    "validate_and_merge_profile",
    "validate_number_or_none",
    "validate_offer_urls",
]
