"""Product catalog: the only source of product facts for scripts and captions (`BR-PRD-04`)."""
from __future__ import annotations
import json
import secrets
import shutil
from pathlib import Path
from typing import Any

from videocreator.db import get_conn, get_write_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.safe_paths import (
    UnsafePathError,
    is_strictly_within,
    resolve_within,
    safe_upload_stem,
    validated_extension,
)
from videocreator.workspaces import DEFAULT_WORKSPACE_ID, require_workspace

MAX_PRODUCT_IMAGES = 8
ALLOWED_PRODUCT_IMAGE_EXTENSIONS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")


def _normalize_product_images(raw: Any) -> list[str]:
    parsed = loads_or(raw, []) if isinstance(raw, str) else raw
    if not isinstance(parsed, list):
        return []
    out: list[str] = []
    for item in parsed:
        rel = str(item or "").replace("\\", "/").strip().lstrip("/")
        if rel:
            out.append(rel)
    return out


def _parse_product_row(row: dict[str, Any]) -> dict[str, Any]:
    facts = loads_or(row.get("facts_json"), {})
    if not isinstance(facts, dict):
        facts = {}
    images = _normalize_product_images(row.get("images_json"))
    return {
        "id": int(row["id"]),
        "workspace_id": int(row.get("workspace_id") or DEFAULT_WORKSPACE_ID),
        "name": str(row["name"]),
        "material": str(row.get("material") or ""),
        "hidden": bool(row.get("hidden")),
        "created_at": str(row.get("created_at") or ""),
        "facts": {
            "stone": str(facts.get("stone") or ""),
            "size": str(facts.get("size") or ""),
            "craftsmanship": str(facts.get("craftsmanship") or ""),
            "price": str(facts.get("price") or ""),
            "notes": str(facts.get("notes") or ""),
        },
        "facts_json": json.dumps(facts, ensure_ascii=False),
        "images": images,
        "image_urls": [f"/files/{rel}" for rel in images],
        "images_json": json.dumps(images, ensure_ascii=False),
    }


def list_products(
    db_file: Path,
    *,
    include_hidden: bool = False,
    workspace_id: int | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if not include_hidden:
        clauses.append("hidden = 0")
    if workspace_id is not None:
        clauses.append("workspace_id = ?")
        params.append(int(workspace_id))
    sql = "SELECT * FROM products"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"
    return [_parse_product_row(r) for r in query_all(db_file, sql, params)]


def get_product(db_file: Path, product_id: int) -> dict[str, Any] | None:
    row = query_one(db_file, "SELECT * FROM products WHERE id = ?", (product_id,))
    return _parse_product_row(row) if row else None


def insert_product_in_tx(
    conn: Any,
    *,
    workspace_id: int = DEFAULT_WORKSPACE_ID,
    name: str,
    material: str = "",
    facts: dict[str, Any] | None = None,
    actor: str = "ui",
) -> int:
    """Inserts a `products` row + audit entry using an caller-owned write connection."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required")
    clean_facts = {
        str(k): str(v).strip()
        for k, v in (facts or {}).items()
        if v is not None and str(v).strip()
    }
    facts_json = json.dumps(clean_facts, ensure_ascii=False)
    cur = conn.execute(
        "INSERT INTO products (workspace_id, name, material, facts_json) VALUES (?, ?, ?, ?)",
        (int(workspace_id), clean_name, material.strip(), facts_json),
    )
    new_id = int(cur.lastrowid or 0)
    record_audit(
        conn,
        actor=actor,
        action="product.created",
        object_type="product",
        object_id=new_id,
        detail=clean_name,
    )
    return new_id


def update_product_in_tx(
    conn: Any,
    product_id: int,
    *,
    name: str,
    material: str = "",
    facts: dict[str, Any] | None = None,
    actor: str = "ui",
) -> None:
    """Updates a `products` row + audit entry using a caller-owned write connection."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required")
    clean_facts = {
        str(k): str(v).strip()
        for k, v in (facts or {}).items()
        if v is not None and str(v).strip()
    }
    facts_json = json.dumps(clean_facts, ensure_ascii=False)
    cur = conn.execute(
        """
        UPDATE products
        SET name = ?, material = ?, facts_json = ?, hidden = 0
        WHERE id = ?
        """,
        (clean_name, material.strip(), facts_json, int(product_id)),
    )
    if cur.rowcount == 0:
        raise LookupError(f"Product {product_id} not found")
    record_audit(
        conn,
        actor=actor,
        action="product.updated",
        object_type="product",
        object_id=int(product_id),
        detail=clean_name,
    )


def create_product(
    db_file: Path,
    *,
    name: str,
    material: str = "",
    facts: dict[str, Any] | None = None,
    workspace_id: int = DEFAULT_WORKSPACE_ID,
    actor: str = "ui",
) -> int:
    require_workspace(db_file, workspace_id)
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required")
    with get_conn(db_file) as conn:
        return insert_product_in_tx(
            conn,
            workspace_id=int(workspace_id),
            name=clean_name,
            material=material,
            facts=facts,
            actor=actor,
        )


def update_product(
    db_file: Path,
    product_id: int,
    *,
    name: str,
    material: str = "",
    facts: dict[str, Any] | None = None,
    actor: str = "ui",
) -> None:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required")
    with get_conn(db_file) as conn:
        update_product_in_tx(
            conn,
            product_id,
            name=clean_name,
            material=material,
            facts=facts,
            actor=actor,
        )


def is_product_referenced(db_file: Path, product_id: int) -> bool:
    for table in ("footage", "shots", "videos"):
        rows = query_all(db_file, f"SELECT product_ids_json FROM {table}")
        for r in rows:
            try:
                ids = json.loads(r.get("product_ids_json") or "[]")
            except json.JSONDecodeError:
                continue
            if isinstance(ids, list) and product_id in [int(x) for x in ids if str(x).isdigit()]:
                return True
    return False


def delete_or_hide_product(db_file: Path, product_id: int, actor: str = "ui") -> str:
    """Deletes a product if unreferenced, or marks hidden=1 if linked to footage/shots/videos (FR-PRD-02)."""
    existing = query_one(db_file, "SELECT id, name FROM products WHERE id = ?", (product_id,))
    if existing is None:
        raise LookupError(f"Product {product_id} not found")

    referenced = is_product_referenced(db_file, product_id)
    with get_conn(db_file) as conn:
        if referenced:
            conn.execute("UPDATE products SET hidden = 1 WHERE id = ?", (product_id,))
            action = "hidden"
        else:
            conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
            action = "deleted"
        record_audit(
            conn,
            actor=actor,
            action=f"product.{action}",
            object_type="product",
            object_id=product_id,
            detail=str(existing["name"]),
        )
    return action


def product_name_map(
    db_file: Path, *, workspace_id: int | None = None
) -> dict[int, str]:
    """`{product_id: name}` of every product, hidden ones included (old videos still reference them)."""
    return {
        p["id"]: p["name"]
        for p in list_products(db_file, include_hidden=True, workspace_id=workspace_id)
    }


def add_product_image(
    paths: AppPaths,
    product_id: int,
    *,
    temp_file: Path,
    original_filename: str | None,
    actor: str = "api",
) -> dict[str, Any]:
    """Moves a validated temporary upload into `media/products/<id>/` and appends it to `images_json`."""
    pid = int(product_id)
    try:
        ext = validated_extension(original_filename, ALLOWED_PRODUCT_IMAGE_EXTENSIONS)
        if not temp_file.is_file() or temp_file.stat().st_size <= 0:
            raise ValueError("Tệp ảnh sản phẩm rỗng.")

        stem = safe_upload_stem(original_filename, fallback="product")[:40]
        filename = f"{stem}_{secrets.token_hex(4)}{ext}"
        rel_path = f"products/{pid}/{filename}"
        dest = resolve_within(paths.media_dir, rel_path)
        if not is_strictly_within(paths.media_dir, dest):
            raise UnsafePathError("Đường dẫn lưu ảnh sản phẩm không hợp lệ.")

        with get_write_conn(paths.db_file) as conn:
            row = conn.execute(
                "SELECT id, images_json FROM products WHERE id = ?",
                (pid,),
            ).fetchone()
            if row is None:
                raise LookupError(f"Không tìm thấy sản phẩm #{pid}")
            images = _normalize_product_images(row["images_json"])
            if len(images) >= MAX_PRODUCT_IMAGES:
                raise ValueError(f"Mỗi sản phẩm tối đa {MAX_PRODUCT_IMAGES} ảnh tham chiếu.")

            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(temp_file), str(dest))
            images.append(rel_path)
            conn.execute(
                "UPDATE products SET images_json = ? WHERE id = ?",
                (json.dumps(images, ensure_ascii=False), pid),
            )
            record_audit(
                conn,
                actor=actor,
                action="product.image_added",
                object_type="product",
                object_id=pid,
                detail=rel_path,
            )
    finally:
        temp_file.unlink(missing_ok=True)

    updated = get_product(paths.db_file, pid)
    assert updated is not None
    return updated


def delete_product_image(
    paths: AppPaths,
    product_id: int,
    idx: int,
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Removes image at `idx` from `products.images_json` and unlinks its file inside `media_dir`."""
    pid = int(product_id)
    image_idx = int(idx)
    with get_write_conn(paths.db_file) as conn:
        row = conn.execute(
            "SELECT id, images_json FROM products WHERE id = ?",
            (pid,),
        ).fetchone()
        if row is None:
            raise LookupError(f"Không tìm thấy sản phẩm #{pid}")
        images = _normalize_product_images(row["images_json"])
        if image_idx < 0 or image_idx >= len(images):
            raise LookupError(f"Ảnh thứ #{image_idx} không tồn tại trên sản phẩm #{pid}")
        removed_rel = images.pop(image_idx)
        conn.execute(
            "UPDATE products SET images_json = ? WHERE id = ?",
            (json.dumps(images, ensure_ascii=False), pid),
        )
        record_audit(
            conn,
            actor=actor,
            action="product.image_deleted",
            object_type="product",
            object_id=pid,
            detail=removed_rel,
        )

    try:
        target = resolve_within(paths.media_dir, removed_rel)
        if is_strictly_within(paths.media_dir, target):
            target.unlink(missing_ok=True)
    except UnsafePathError:
        pass

    updated = get_product(paths.db_file, pid)
    assert updated is not None
    return updated

