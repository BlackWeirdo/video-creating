"""REST endpoints for `/api/v1/campaigns` (WP-1.9)."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from videocreator.ai import AIError, BudgetExceeded
from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.campaigns.conductor import ConductorBusy, run_conductor_tick
from videocreator.campaigns.crud import (
    create_campaign,
    end_campaign,
    get_campaign,
    list_campaign_items,
    list_campaigns,
    pause_campaign,
    update_campaign,
)
from videocreator.campaigns.results import campaign_results
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import AppPaths

router = APIRouter()


class CampaignCreateBody(BaseModel):
    workspace_id: int | None = None
    offer_id: int | None = None
    name: str
    daily_target: int = 2
    autonomy_level: int = 1
    budgets: dict[str, Any] | None = None
    status: str = "active"


class CampaignPatchBody(BaseModel):
    offer_id: int | None = None
    name: str | None = None
    daily_target: int | None = None
    autonomy_level: int | None = None
    hook_variants: Any = None
    accept_promotions: Any = None
    budgets: dict[str, Any] | None = None
    status: str | None = None


@router.get("/campaigns")
def api_v1_list_campaigns(
    request: Request,
    workspace_id: int | None = Query(default=None),
    include_ended: bool = Query(default=True),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    campaigns = list_campaigns(paths.db_file, ws_id, include_ended=include_ended)
    return JSONResponse({"campaigns": campaigns, "workspace_id": ws_id})


@router.get("/campaigns/{campaign_id}")
def api_v1_get_campaign(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    camp = get_campaign(paths.db_file, campaign_id)
    if camp is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy chiến dịch #{campaign_id}")
    return JSONResponse({"campaign": camp})


@router.post("/campaigns", status_code=201)
def api_v1_create_campaign(request: Request, body: CampaignCreateBody) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)
    try:
        created = create_campaign(
            paths.db_file,
            ws_id,
            name=body.name,
            offer_id=body.offer_id,
            daily_target=body.daily_target,
            autonomy_level=body.autonomy_level,
            budgets=body.budgets,
            status=body.status,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"campaign": created}, status_code=201)


@router.patch("/campaigns/{campaign_id}")
def api_v1_patch_campaign(
    request: Request,
    campaign_id: int,
    body: CampaignPatchBody,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    patch = body.model_dump(exclude_unset=True)
    try:
        updated = update_campaign(paths.db_file, campaign_id, patch, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"campaign": updated})


@router.post("/campaigns/{campaign_id}/pause")
def api_v1_pause_campaign(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        updated = pause_campaign(paths.db_file, campaign_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"campaign": updated})


@router.post("/campaigns/{campaign_id}/end")
def api_v1_end_campaign(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        updated = end_campaign(paths.db_file, campaign_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"campaign": updated})


@router.get("/campaigns/{campaign_id}/items")
def api_v1_list_campaign_items(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    camp = get_campaign(paths.db_file, campaign_id)
    if camp is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy chiến dịch #{campaign_id}")
    items = list_campaign_items(paths.db_file, campaign_id)
    return JSONResponse({"campaign": camp, "items": items})


@router.get("/campaigns/{campaign_id}/results")
def api_v1_get_campaign_results(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        results = campaign_results(paths.db_file, campaign_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"campaign_id": campaign_id, "results": results})


@router.post("/campaigns/{campaign_id}/tick")
async def api_v1_tick_campaign(request: Request, campaign_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        result = await asyncio.to_thread(
            run_conductor_tick,
            paths,
            campaign_id=campaign_id,
        )
    except ConductorBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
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
    return JSONResponse({"campaign_id": campaign_id, "result": result})
