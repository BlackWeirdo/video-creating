"""Workspace-scoped Offer CRUD backed by `products` facts and reference images (WP-1.2)."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from videocreator.config import Settings
from videocreator.db import get_write_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.products import (
    get_product,
    insert_product_in_tx,
    update_product_in_tx,
)
from videocreator.workspaces import require_workspace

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


def _default_offer_profile() -> dict[str, Any]:
    return {
        "usp": [],
        "pains": [],
        "personas": [],
        "objections": [],
        "cta": "",
        "compliance_notes": "",
    }


def _parse_stored_profile(raw: Any) -> dict[str, Any]:
    parsed = loads_or(raw, {}) if isinstance(raw, str) else raw
    out = _default_offer_profile()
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


def _validate_and_merge_profile(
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


def _validate_number_or_none(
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


def _validate_offer_urls(kind: str, source_url: str, affiliate_url: str) -> tuple[str, str]:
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


def _format_price_fact(price: float | None, currency: str) -> str:
    if price is None:
        return ""
    if price == int(price):
        return f"{int(price):,} {currency}".replace(",", ".")
    return f"{price:g} {currency}"


def format_price_fact(price: float | None, currency: str) -> str:
    return _format_price_fact(price, currency)


def _hydrate_offer_row(
    db_file: Path,
    row: dict[str, Any],
    *,
    products_by_id: dict[int, dict[str, Any]] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    pid = int(row["product_id"])
    if products_by_id is not None and pid in products_by_id:
        product = products_by_id[pid]
    else:
        product = get_product(db_file, pid)
    profile = _parse_stored_profile(row.get("profile_json"))
    raw_check = loads_or(row.get("check_json"), {})
    check_obj = raw_check if isinstance(raw_check, dict) else {}
    kind = str(row["kind"])
    source_url = str(row.get("source_url") or "")
    affiliate_url = str(row.get("affiliate_url") or "")
    network = str(row.get("network") or "")
    return {
        "id": int(row["id"]),
        "workspace_id": int(row["workspace_id"]),
        "product_id": pid,
        "name": str(product["name"]) if product else "",
        "kind": kind,
        "source_url": source_url,
        "affiliate_url": affiliate_url,
        "network": network,
        "price": float(row["price"]) if row.get("price") is not None else None,
        "currency": str(row.get("currency") or "VND"),
        "commission_pct": (
            float(row["commission_pct"])
            if row.get("commission_pct") is not None
            else None
        ),
        "profile": profile,
        "profile_json": json.dumps(profile, ensure_ascii=False),
        "status": str(row.get("status") or "active"),
        "attributable": compute_offer_attributable(
            kind=kind,
            source_url=source_url,
            affiliate_url=affiliate_url,
            network=network,
            settings=settings,
        ),
        "checked_at": row.get("checked_at"),
        "check": check_obj,
        "check_json": json.dumps(check_obj, ensure_ascii=False),
        "last_checked_at": row.get("last_checked_at"),
        "created_at": str(row.get("created_at") or ""),
        "product": product,
    }


def get_offer(
    db_file: Path,
    offer_id: int,
    *,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    row = query_one(db_file, "SELECT * FROM offers WHERE id = ?", (int(offer_id),))
    return _hydrate_offer_row(db_file, row, settings=settings) if row is not None else None


def list_offers(
    db_file: Path,
    workspace_id: int,
    *,
    include_inactive: bool = False,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    ws_id = int(workspace_id)
    if include_inactive:
        rows = query_all(
            db_file,
            "SELECT * FROM offers WHERE workspace_id = ? ORDER BY id DESC",
            (ws_id,),
        )
    else:
        rows = query_all(
            db_file,
            "SELECT * FROM offers WHERE workspace_id = ? AND status = 'active' ORDER BY id DESC",
            (ws_id,),
        )
    if not rows:
        return []
    products_by_id: dict[int, dict[str, Any]] = {}
    for r in rows:
        pid = int(r["product_id"])
        if pid not in products_by_id:
            prod = get_product(db_file, pid)
            if prod is not None:
                products_by_id[pid] = prod
    return [
        _hydrate_offer_row(db_file, r, products_by_id=products_by_id, settings=settings)
        for r in rows
    ]


def create_offer(
    db_file: Path,
    workspace_id: int,
    *,
    name: str,
    kind: str,
    material: str = "",
    facts: dict[str, Any] | None = None,
    source_url: str = "",
    affiliate_url: str = "",
    network: str = "",
    price: float | int | None = None,
    currency: str = "VND",
    commission_pct: float | int | None = None,
    profile: dict[str, Any] | None = None,
    status: str = "active",
    actor: str = "api",
) -> dict[str, Any]:
    """Atomically creates a `products` row and an `offers` row in a single transaction."""
    ws_id = int(workspace_id)
    require_workspace(db_file, ws_id)

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Tên offer/sản phẩm không được để trống.")
    clean_name = name.strip()

    if not isinstance(kind, str) or kind.strip() not in VALID_OFFER_KINDS:
        raise ValueError("Loại offer (kind) phải là 'own' hoặc 'affiliate'.")
    clean_kind = kind.strip()

    if not isinstance(status, str) or status.strip() not in VALID_OFFER_STATUSES:
        raise ValueError("Trạng thái offer (status) phải là active, paused hoặc expired.")
    clean_status = status.strip()

    if not isinstance(source_url, str) or not isinstance(affiliate_url, str):
        raise ValueError("source_url và affiliate_url phải là chuỗi URL.")
    clean_source_url, clean_affiliate_url = _validate_offer_urls(
        clean_kind, source_url, affiliate_url
    )

    if not isinstance(network, str):
        raise ValueError("network phải là chuỗi văn bản.")
    clean_network = network.strip()[:64]

    if not isinstance(currency, str) or not currency.strip():
        clean_currency = "VND"
    else:
        clean_currency = currency.strip().upper()[:16]

    clean_price = _validate_number_or_none(price, field_label="Giá bán (price)", min_val=0.0)
    clean_comm = _validate_number_or_none(
        commission_pct,
        field_label="Hoa hồng (commission_pct)",
        min_val=0.0,
        max_val=100.0,
    )

    clean_profile = _default_offer_profile()
    if profile is not None:
        clean_profile = _validate_and_merge_profile(clean_profile, profile)

    if facts is not None and not isinstance(facts, dict):
        raise ValueError("Trường 'facts' phải là object JSON.")
    merged_facts: dict[str, Any] = dict(facts or {})
    if clean_price is not None and not str(merged_facts.get("price") or "").strip():
        merged_facts["price"] = _format_price_fact(clean_price, clean_currency)

    if not isinstance(material, str):
        raise ValueError("Trường 'material' phải là chuỗi văn bản.")

    profile_json = json.dumps(clean_profile, ensure_ascii=False)

    with get_write_conn(db_file) as conn:
        product_id = insert_product_in_tx(
            conn,
            workspace_id=ws_id,
            name=clean_name,
            material=material,
            facts=merged_facts,
            actor=actor,
        )
        cur = conn.execute(
            """
            INSERT INTO offers (
                workspace_id, product_id, kind, source_url, affiliate_url,
                network, price, currency, commission_pct, profile_json, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ws_id,
                product_id,
                clean_kind,
                clean_source_url,
                clean_affiliate_url,
                clean_network,
                clean_price,
                clean_currency,
                clean_comm,
                profile_json,
                clean_status,
            ),
        )
        offer_id = int(cur.lastrowid or 0)
        record_audit(
            conn,
            actor=actor,
            action="offer.created",
            object_type="offer",
            object_id=offer_id,
            detail=f"ws={ws_id}, kind={clean_kind}, product_id={product_id}",
        )

    created = get_offer(db_file, offer_id)
    assert created is not None
    return created


def update_offer(
    db_file: Path,
    offer_id: int,
    patch: dict[str, Any],
    *,
    actor: str = "api",
) -> dict[str, Any]:
    oid = int(offer_id)
    existing = get_offer(db_file, oid)
    if existing is None:
        raise LookupError(f"Không tìm thấy Offer #{oid}")

    if not isinstance(patch, dict):
        raise ValueError("Dữ liệu cập nhật offer phải là object JSON.")
    unknown = sorted(str(k) for k in patch.keys() if k not in ALLOWED_PATCH_KEYS)
    if unknown:
        raise ValueError(f"Trường không hợp lệ khi cập nhật offer: {', '.join(unknown)}")

    kind = str(existing["kind"])
    if "kind" in patch and patch["kind"] is not None:
        if not isinstance(patch["kind"], str) or patch["kind"].strip() not in VALID_OFFER_KINDS:
            raise ValueError("Loại offer (kind) phải là 'own' hoặc 'affiliate'.")
        kind = patch["kind"].strip()

    status = str(existing["status"])
    if "status" in patch and patch["status"] is not None:
        if not isinstance(patch["status"], str) or patch["status"].strip() not in VALID_OFFER_STATUSES:
            raise ValueError("Trạng thái offer (status) phải là active, paused hoặc expired.")
        status = patch["status"].strip()

    source_url = str(existing["source_url"])
    if "source_url" in patch and patch["source_url"] is not None:
        if not isinstance(patch["source_url"], str):
            raise ValueError("source_url phải là chuỗi URL.")
        source_url = patch["source_url"]

    affiliate_url = str(existing["affiliate_url"])
    if "affiliate_url" in patch and patch["affiliate_url"] is not None:
        if not isinstance(patch["affiliate_url"], str):
            raise ValueError("affiliate_url phải là chuỗi URL.")
        affiliate_url = patch["affiliate_url"]

    clean_source_url, clean_affiliate_url = _validate_offer_urls(
        kind, source_url, affiliate_url
    )

    network = str(existing["network"])
    if "network" in patch and patch["network"] is not None:
        if not isinstance(patch["network"], str):
            raise ValueError("network phải là chuỗi văn bản.")
        network = patch["network"].strip()[:64]

    currency = str(existing["currency"] or "VND")
    if "currency" in patch and patch["currency"] is not None:
        if not isinstance(patch["currency"], str) or not patch["currency"].strip():
            raise ValueError("currency phải là mã tiền tệ hợp lệ.")
        currency = patch["currency"].strip().upper()[:16]

    price = existing["price"]
    if "price" in patch:
        price = _validate_number_or_none(patch["price"], field_label="Giá bán (price)", min_val=0.0)

    commission_pct = existing["commission_pct"]
    if "commission_pct" in patch:
        commission_pct = _validate_number_or_none(
            patch["commission_pct"],
            field_label="Hoa hồng (commission_pct)",
            min_val=0.0,
            max_val=100.0,
        )

    profile = existing["profile"]
    if "profile" in patch and patch["profile"] is not None:
        profile = _validate_and_merge_profile(profile, patch["profile"])

    last_checked_at = existing.get("last_checked_at")
    if "last_checked_at" in patch:
        raw_lca = patch["last_checked_at"]
        if raw_lca is not None and not isinstance(raw_lca, str):
            raise ValueError("last_checked_at phải là chuỗi ISO hoặc null.")
        last_checked_at = raw_lca.strip() if isinstance(raw_lca, str) and raw_lca.strip() else None

    prod = existing.get("product") or {}
    prod_name = str(prod.get("name") or existing.get("name") or "")
    prod_material = str(prod.get("material") or "")
    prod_facts: dict[str, Any] = dict(prod.get("facts") or {})
    product_dirty = False

    if "name" in patch and patch["name"] is not None:
        if not isinstance(patch["name"], str) or not patch["name"].strip():
            raise ValueError("Tên offer/sản phẩm không được để trống.")
        prod_name = patch["name"].strip()
        product_dirty = True

    if "material" in patch and patch["material"] is not None:
        if not isinstance(patch["material"], str):
            raise ValueError("Trường 'material' phải là chuỗi văn bản.")
        prod_material = patch["material"]
        product_dirty = True

    if "facts" in patch and patch["facts"] is not None:
        if not isinstance(patch["facts"], dict):
            raise ValueError("Trường 'facts' phải là object JSON.")
        prod_facts = dict(patch["facts"])
        product_dirty = True
    elif "price" in patch and "facts" not in patch:
        if price is not None:
            prod_facts["price"] = _format_price_fact(price, currency)
        else:
            prod_facts.pop("price", None)
        product_dirty = True

    profile_json = json.dumps(profile, ensure_ascii=False)

    with get_write_conn(db_file) as conn:
        if product_dirty and existing.get("product") is not None:
            update_product_in_tx(
                conn,
                int(existing["product_id"]),
                name=prod_name,
                material=prod_material,
                facts=prod_facts,
                actor=actor,
            )
        conn.execute(
            """
            UPDATE offers
            SET kind = ?, source_url = ?, affiliate_url = ?, network = ?,
                price = ?, currency = ?, commission_pct = ?, profile_json = ?,
                status = ?, last_checked_at = ?, checked_at = NULL, check_json = '{}'
            WHERE id = ?
            """,
            (
                kind,
                clean_source_url,
                clean_affiliate_url,
                network,
                price,
                currency,
                commission_pct,
                profile_json,
                status,
                last_checked_at,
                oid,
            ),
        )
        record_audit(
            conn,
            actor=actor,
            action="offer.updated",
            object_type="offer",
            object_id=oid,
            detail=f"kind={kind}, status={status}",
        )

    updated = get_offer(db_file, oid)
    assert updated is not None
    return updated


def _is_offer_referenced(conn: Any, offer_id: int) -> bool:
    oid = int(offer_id)
    if (
        conn.execute(
            "SELECT 1 FROM suggestions WHERE offer_id = ? LIMIT 1",
            (oid,),
        ).fetchone()
        is not None
    ):
        return True
    if (
        conn.execute(
            "SELECT 1 FROM campaigns WHERE offer_id = ? LIMIT 1",
            (oid,),
        ).fetchone()
        is not None
    ):
        return True
    return False


def delete_offer(
    db_file: Path,
    offer_id: int,
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Expires the offer if referenced by suggestions/campaigns; otherwise deletes the `offers` row while keeping `products` intact."""
    oid = int(offer_id)
    existing = query_one(db_file, "SELECT id, product_id FROM offers WHERE id = ?", (oid,))
    if existing is None:
        raise LookupError(f"Không tìm thấy Offer #{oid}")

    with get_write_conn(db_file) as conn:
        if _is_offer_referenced(conn, oid):
            conn.execute("UPDATE offers SET status = 'expired' WHERE id = ?", (oid,))
            outcome = "expired"
        else:
            conn.execute("DELETE FROM offers WHERE id = ?", (oid,))
            outcome = "deleted"
        record_audit(
            conn,
            actor=actor,
            action=f"offer.{outcome}",
            object_type="offer",
            object_id=oid,
            detail=f"product_id={existing['product_id']}",
        )

    return {
        "outcome": outcome,
        "offer_id": oid,
        "product_id": int(existing["product_id"]),
    }
