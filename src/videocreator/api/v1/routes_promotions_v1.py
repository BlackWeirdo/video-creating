"""REST endpoints for Promotion Router (`/api/v1/promotions`, WP-3.3)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from videocreator.ai import BudgetExceeded
from videocreator.campaigns.router import (
    assign_promotion,
    create_promotion,
    get_promotion,
    list_promotions,
    update_promotion,
)
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import AppPaths

router = APIRouter()


@router.get("/promotions")
def api_v1_list_promotions(request: Request) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    return JSONResponse({"promotions": list_promotions(paths.db_file)})


@router.post("/promotions", status_code=201)
def api_v1_create_promotion(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    allowed = {
        "workspace_id",
        "offer_id",
        "name",
        "audience_brief",
        "start_day",
        "end_day",
        "max_items_per_channel",
    }
    unknown = sorted(str(k) for k in body.keys() if k not in allowed)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi tạo quảng bá: {', '.join(unknown)}.",
        )
    ws_id = body.get("workspace_id")
    offer_id = body.get("offer_id")
    if isinstance(ws_id, bool) or not isinstance(ws_id, int):
        raise HTTPException(status_code=400, detail="workspace_id phải là số nguyên.")
    if isinstance(offer_id, bool) or not isinstance(offer_id, int):
        raise HTTPException(status_code=400, detail="offer_id phải là số nguyên.")
    try:
        created = create_promotion(
            paths,
            workspace_id=ws_id,
            offer_id=offer_id,
            name=body.get("name"),  # type: ignore[arg-type]
            audience_brief=body.get("audience_brief", ""),
            start_day=body.get("start_day"),
            end_day=body.get("end_day"),
            max_items_per_channel=body.get("max_items_per_channel", 10),
            writer_provider=getattr(request.app.state, "writer_provider", None),
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (QuotaWaitRequested, BudgetExceeded) as exc:
        raise HTTPException(
            status_code=503,
            detail="AI đang tạm hết hạn mức; hãy thử lại sau ít phút.",
        ) from exc
    return JSONResponse({"promotion": created}, status_code=201)


@router.patch("/promotions/{promotion_id}")
def api_v1_patch_promotion(
    request: Request,
    promotion_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    try:
        updated = update_promotion(paths.db_file, promotion_id, body, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"promotion": updated})


@router.post("/promotions/{promotion_id}/assign")
def api_v1_assign_promotion(request: Request, promotion_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        assignments = assign_promotion(
            paths,
            promotion_id,
            writer_provider=getattr(request.app.state, "writer_provider", None),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (QuotaWaitRequested, BudgetExceeded) as exc:
        raise HTTPException(
            status_code=503,
            detail="AI đang tạm hết hạn mức; hãy thử lại sau ít phút.",
        ) from exc
    promo = get_promotion(paths.db_file, promotion_id)
    return JSONResponse({"promotion": promo, "assignments": assignments})
