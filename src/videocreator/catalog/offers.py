"""Workspace-scoped Offer CRUD backed by `products` facts and reference images (WP-1.2)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.catalog.offer_profiles import (
    ALLOWED_PATCH_KEYS,
    VALID_OFFER_KINDS,
    VALID_OFFER_STATUSES,
    compute_offer_attributable,
    default_offer_profile,
    format_price_fact,
    parse_stored_profile,
    validate_and_merge_profile,
    validate_number_or_none,
    validate_offer_urls,
)
from videocreator.catalog.products import (
    get_product,
    insert_product_in_tx,
    update_product_in_tx,
)
from videocreator.config import Settings
from videocreator.db import get_write_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.workspaces import require_workspace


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
    profile = parse_stored_profile(row.get("profile_json"))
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
    clean_source_url, clean_affiliate_url = validate_offer_urls(
        clean_kind, source_url, affiliate_url
    )

    if not isinstance(network, str):
        raise ValueError("network phải là chuỗi văn bản.")
    clean_network = network.strip()[:64]

    if not isinstance(currency, str) or not currency.strip():
        clean_currency = "VND"
    else:
        clean_currency = currency.strip().upper()[:16]

    clean_price = validate_number_or_none(price, field_label="Giá bán (price)", min_val=0.0)
    clean_comm = validate_number_or_none(
        commission_pct,
        field_label="Hoa hồng (commission_pct)",
        min_val=0.0,
        max_val=100.0,
    )

    clean_profile = default_offer_profile()
    if profile is not None:
        clean_profile = validate_and_merge_profile(clean_profile, profile)

    if facts is not None and not isinstance(facts, dict):
        raise ValueError("Trường 'facts' phải là object JSON.")
    merged_facts: dict[str, Any] = dict(facts or {})
    if clean_price is not None and not str(merged_facts.get("price") or "").strip():
        merged_facts["price"] = format_price_fact(clean_price, clean_currency)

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


def _resolve_updated_product_fields(
    existing: dict[str, Any],
    patch: dict[str, Any],
    *,
    price: float | None,
    currency: str,
) -> tuple[str, str, dict[str, Any], bool]:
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
            prod_facts["price"] = format_price_fact(price, currency)
        else:
            prod_facts.pop("price", None)
        product_dirty = True

    return prod_name, prod_material, prod_facts, product_dirty


def _persist_offer_update(
    db_file: Path,
    *,
    oid: int,
    existing: dict[str, Any],
    product_dirty: bool,
    prod_name: str,
    prod_material: str,
    prod_facts: dict[str, Any],
    kind: str,
    clean_source_url: str,
    clean_affiliate_url: str,
    network: str,
    price: float | None,
    currency: str,
    commission_pct: float | None,
    profile_json: str,
    status: str,
    last_checked_at: str | None,
    actor: str,
) -> None:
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

    clean_source_url, clean_affiliate_url = validate_offer_urls(kind, source_url, affiliate_url)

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

    price = (
        validate_number_or_none(patch["price"], field_label="Giá bán (price)", min_val=0.0)
        if "price" in patch
        else existing["price"]
    )
    commission_pct = (
        validate_number_or_none(
            patch["commission_pct"],
            field_label="Hoa hồng (commission_pct)",
            min_val=0.0,
            max_val=100.0,
        )
        if "commission_pct" in patch
        else existing["commission_pct"]
    )
    profile = (
        validate_and_merge_profile(existing["profile"], patch["profile"])
        if ("profile" in patch and patch["profile"] is not None)
        else existing["profile"]
    )

    last_checked_at = existing.get("last_checked_at")
    if "last_checked_at" in patch:
        raw_lca = patch["last_checked_at"]
        if raw_lca is not None and not isinstance(raw_lca, str):
            raise ValueError("last_checked_at phải là chuỗi ISO hoặc null.")
        last_checked_at = raw_lca.strip() if isinstance(raw_lca, str) and raw_lca.strip() else None

    prod_name, prod_material, prod_facts, product_dirty = _resolve_updated_product_fields(
        existing, patch, price=price, currency=currency
    )
    _persist_offer_update(
        db_file,
        oid=oid,
        existing=existing,
        product_dirty=product_dirty,
        prod_name=prod_name,
        prod_material=prod_material,
        prod_facts=prod_facts,
        kind=kind,
        clean_source_url=clean_source_url,
        clean_affiliate_url=clean_affiliate_url,
        network=network,
        price=price,
        currency=currency,
        commission_pct=commission_pct,
        profile_json=json.dumps(profile, ensure_ascii=False),
        status=status,
        last_checked_at=last_checked_at,
        actor=actor,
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


__all__ = [
    "create_offer",
    "delete_offer",
    "get_offer",
    "list_offers",
    "update_offer",
]
