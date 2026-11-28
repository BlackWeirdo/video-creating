"""REST endpoints for Offer Scout (`/api/v1/offer-candidates`, WP-3.4)."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from videocreator.ai import AIError, BudgetExceeded
from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.api.v1.uploads import read_upload_bytes_checked
from videocreator.jobs import QuotaWaitRequested
from videocreator.offer_scout import (
    MAX_OFFER_SCOUT_CSV_BYTES,
    create_offer_from_candidate,
    ignore_offer_candidate,
    import_offer_candidates_csv,
    top_offer_candidates,
)
from videocreator.paths import AppPaths
from videocreator.tracking.conversions import preview_csv

router = APIRouter()

_ALLOWED_CSV_EXTENSIONS = frozenset({".csv", ".txt", ".tsv"})


@router.post("/offer-candidates/preview")
async def api_v1_preview_offer_candidates_csv(
    file: UploadFile = File(...),
) -> JSONResponse:
    raw_bytes, _ = await read_upload_bytes_checked(
        file,
        allowed_extensions=_ALLOWED_CSV_EXTENSIONS,
        default_ext=".csv",
        max_bytes=MAX_OFFER_SCOUT_CSV_BYTES,
        invalid_ext_message="Chỉ chấp nhận file feed sản phẩm định dạng .csv",
        empty_message="File CSV tải lên rỗng.",
    )
    try:
        preview = await asyncio.to_thread(preview_csv, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(preview)


@router.post("/offer-candidates/import")
async def api_v1_import_offer_candidates_csv(
    request: Request,
    file: UploadFile = File(...),
    workspace_id: int | None = Form(default=None),
    network: str = Form(default="shopee"),
    mapping: str = Form(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id, require_active=True)
    raw_bytes, _ = await read_upload_bytes_checked(
        file,
        allowed_extensions=_ALLOWED_CSV_EXTENSIONS,
        default_ext=".csv",
        max_bytes=MAX_OFFER_SCOUT_CSV_BYTES,
        invalid_ext_message="Chỉ chấp nhận file feed sản phẩm định dạng .csv",
        empty_message="File CSV tải lên rỗng.",
    )
    try:
        mapping_obj = json.loads(mapping)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail="Trường mapping phải là chuỗi JSON hợp lệ."
        ) from exc
    if not isinstance(mapping_obj, dict):
        raise HTTPException(
            status_code=400, detail="Trường mapping phải là object JSON."
        )

    try:
        result = await asyncio.to_thread(
            import_offer_candidates_csv,
            paths,
            ws_id,
            raw_bytes,
            network=network,
            mapping=mapping_obj,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(result)


@router.get("/offer-candidates")
def api_v1_list_offer_candidates(
    request: Request,
    workspace_id: int | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=50),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    items = top_offer_candidates(paths.db_file, ws_id, limit=limit)
    return JSONResponse({"candidates": items, "workspace_id": ws_id})


@router.post("/offer-candidates/{candidate_id}/create-offer", status_code=201)
def api_v1_create_offer_from_candidate(
    request: Request,
    candidate_id: int,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    allow_priv = bool(getattr(request.app.state, "allow_private_offer_hosts", False))
    try:
        res = create_offer_from_candidate(
            paths,
            candidate_id,
            writer_provider=getattr(request.app.state, "writer_provider", None),
            allow_private_hosts=allow_priv,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (QuotaWaitRequested, BudgetExceeded) as exc:
        raise HTTPException(
            status_code=503,
            detail="AI đang tạm hết hạn mức; hãy thử lại sau ít phút.",
        ) from exc
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return JSONResponse(res, status_code=201)


@router.post("/offer-candidates/{candidate_id}/ignore")
def api_v1_ignore_offer_candidate(
    request: Request,
    candidate_id: int,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        cand = ignore_offer_candidate(paths.db_file, candidate_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"candidate": cand})
