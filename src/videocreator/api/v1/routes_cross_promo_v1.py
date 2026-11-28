"""REST endpoints for `/api/v1/cross-promotions` (WP-4.3)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from videocreator.campaigns.cross_promo import (
    create_cross_promotion,
    list_cross_promotions,
    update_cross_promotion,
)
from videocreator.paths import AppPaths

router = APIRouter()


class CrossPromotionCreateBody(BaseModel):
    source_workspace_id: int
    target_workspace_id: int


class CrossPromotionPatchBody(BaseModel):
    status: str


@router.get("/cross-promotions")
def api_v1_list_cross_promotions(request: Request) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    items = list_cross_promotions(paths.db_file)
    return JSONResponse({"cross_promotions": items})


@router.post("/cross-promotions", status_code=201)
def api_v1_create_cross_promotion(
    request: Request, body: CrossPromotionCreateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        created = create_cross_promotion(
            paths.db_file,
            source_workspace_id=body.source_workspace_id,
            target_workspace_id=body.target_workspace_id,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"cross_promotion": created}, status_code=201)


@router.patch("/cross-promotions/{cross_promo_id}")
def api_v1_patch_cross_promotion(
    request: Request,
    cross_promo_id: int,
    body: CrossPromotionPatchBody,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        updated = update_cross_promotion(
            paths.db_file, cross_promo_id, status=body.status, actor="api"
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"cross_promotion": updated})
