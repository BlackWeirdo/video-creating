"""Workspace-scoped Products CRUD endpoints for `/api/v1`."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.api.v1.uploads import (
    MAX_IMAGE_OR_VOICE_UPLOAD_BYTES,
    save_upload_to_temp,
)
from videocreator.paths import AppPaths
from videocreator.catalog.products import (
    ALLOWED_PRODUCT_IMAGE_EXTENSIONS,
    MAX_PRODUCT_IMAGES,
    add_product_image,
    create_product,
    delete_or_hide_product,
    delete_product_image,
    get_product,
    list_products,
    update_product,
)

router = APIRouter()


class ProductCreateBody(BaseModel):
    workspace_id: int | None = None
    name: str
    material: str = ""
    facts: dict[str, Any] = Field(default_factory=dict)


class ProductUpdateBody(BaseModel):
    name: str | None = None
    material: str | None = None
    facts: dict[str, Any] | None = None


@router.get("/products")
def api_v1_list_products(
    request: Request,
    workspace_id: int | None = Query(default=None),
    include_hidden: bool = Query(default=False),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    items = list_products(paths.db_file, include_hidden=include_hidden, workspace_id=ws_id)
    return JSONResponse({"products": items, "workspace_id": ws_id})


@router.post("/products", status_code=201)
def api_v1_create_product(request: Request, body: ProductCreateBody) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)
    try:
        pid = create_product(
            paths.db_file,
            name=body.name,
            material=body.material,
            facts=body.facts,
            workspace_id=ws_id,
            actor="api",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"product": get_product(paths.db_file, pid)}, status_code=201)


@router.patch("/products/{product_id}")
def api_v1_update_product(
    request: Request, product_id: int, body: ProductUpdateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    existing = get_product(paths.db_file, product_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Product #{product_id} not found")
    try:
        update_product(
            paths.db_file,
            product_id,
            name=body.name if body.name is not None else str(existing["name"]),
            material=body.material if body.material is not None else str(existing["material"]),
            facts=body.facts if body.facts is not None else dict(existing["facts"]),
            actor="api",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"product": get_product(paths.db_file, product_id)})


@router.delete("/products/{product_id}")
def api_v1_delete_product(request: Request, product_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    existing = get_product(paths.db_file, product_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Product #{product_id} not found")
    outcome = delete_or_hide_product(paths.db_file, product_id, actor="api")
    return JSONResponse({"outcome": outcome, "product_id": product_id})


@router.post("/products/{product_id}/images", status_code=201)
async def api_v1_upload_product_image(
    request: Request,
    product_id: int,
    file: UploadFile = File(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    existing = await asyncio.to_thread(get_product, paths.db_file, product_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy sản phẩm #{product_id}")
    if len(existing.get("images") or []) >= MAX_PRODUCT_IMAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Mỗi sản phẩm tối đa {MAX_PRODUCT_IMAGES} ảnh tham chiếu.",
        )

    tmp_file = await save_upload_to_temp(
        file,
        paths.work_dir / "uploads",
        allowed_extensions=ALLOWED_PRODUCT_IMAGE_EXTENSIONS,
        max_bytes=MAX_IMAGE_OR_VOICE_UPLOAD_BYTES,
        prefix=f"product_{product_id}",
        invalid_ext_message="Chỉ hỗ trợ ảnh sản phẩm định dạng .jpg, .jpeg, .png hoặc .webp.",
    )
    try:
        product = await asyncio.to_thread(
            add_product_image,
            paths,
            product_id,
            temp_file=tmp_file,
            original_filename=file.filename,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"product": product}, status_code=201)


@router.delete("/products/{product_id}/images/{idx}")
def api_v1_delete_product_image(
    request: Request,
    product_id: int,
    idx: int,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        product = delete_product_image(paths, product_id, idx, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"product": product})
