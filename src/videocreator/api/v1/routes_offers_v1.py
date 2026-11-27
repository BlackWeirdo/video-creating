"""Workspace-scoped Offer CRUD endpoints for `/api/v1` (WP-1.2)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from videocreator.ai.base import AIError
from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.config import load_settings
from videocreator.jobs import QuotaWaitRequested
from videocreator.offers import (
    create_offer,
    delete_offer,
    get_offer,
    list_offers,
    update_offer,
)
from videocreator.offers_intake import import_offer_from_text, import_offer_from_url
from videocreator.paths import AppPaths

router = APIRouter()


@router.get("/offers")
def api_v1_list_offers(
    request: Request,
    workspace_id: int | None = Query(default=None),
    include_inactive: bool = Query(default=False),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    settings = load_settings(paths.config_file)
    items = list_offers(
        paths.db_file, ws_id, include_inactive=include_inactive, settings=settings
    )
    return JSONResponse({"offers": items, "workspace_id": ws_id})


@router.post("/offers", status_code=201)
def api_v1_create_offer(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    raw_ws = body.get("workspace_id")
    if raw_ws is not None and (isinstance(raw_ws, bool) or not isinstance(raw_ws, int)):
        raise HTTPException(status_code=400, detail="workspace_id phải là số nguyên.")
    ws_id = resolve_workspace_id(paths.db_file, raw_ws, require_active=True)

    allowed = {
        "workspace_id",
        "name",
        "kind",
        "material",
        "facts",
        "source_url",
        "affiliate_url",
        "network",
        "price",
        "currency",
        "commission_pct",
        "profile",
        "status",
    }
    unknown = sorted(str(k) for k in body.keys() if k not in allowed)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi tạo offer: {', '.join(unknown)}",
        )

    try:
        offer = create_offer(
            paths.db_file,
            ws_id,
            name=body.get("name") or "",
            kind=body.get("kind") or "",
            material=body.get("material") or "",
            facts=body.get("facts"),
            source_url=body.get("source_url") or "",
            affiliate_url=body.get("affiliate_url") or "",
            network=body.get("network") or "",
            price=body.get("price"),
            currency=body.get("currency") or "VND",
            commission_pct=body.get("commission_pct"),
            profile=body.get("profile"),
            status=body.get("status") or "active",
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"offer": offer}, status_code=201)


@router.get("/offers/{offer_id}")
def api_v1_get_offer(request: Request, offer_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    settings = load_settings(paths.config_file)
    offer = get_offer(paths.db_file, offer_id, settings=settings)
    if offer is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy Offer #{offer_id}")
    return JSONResponse({"offer": offer})


@router.patch("/offers/{offer_id}")
def api_v1_update_offer(
    request: Request,
    offer_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        offer = update_offer(paths.db_file, offer_id, body, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"offer": offer})


@router.delete("/offers/{offer_id}")
def api_v1_delete_offer(request: Request, offer_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        result = delete_offer(paths.db_file, offer_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(result)


@router.post("/offers/import-url", status_code=201)
def api_v1_import_offer_url(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    raw_ws = body.get("workspace_id")
    if raw_ws is not None and (isinstance(raw_ws, bool) or not isinstance(raw_ws, int)):
        raise HTTPException(status_code=400, detail="workspace_id phải là số nguyên.")
    ws_id = resolve_workspace_id(paths.db_file, raw_ws, require_active=True)

    allowed = {
        "workspace_id",
        "url",
        "kind",
        "affiliate_url",
        "network",
        "commission_pct",
    }
    unknown = sorted(str(k) for k in body.keys() if k not in allowed)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi nhập offer từ link: {', '.join(unknown)}",
        )

    try:
        result = import_offer_from_url(
            paths,
            ws_id,
            str(body.get("url") or ""),
            str(body.get("kind") or "own"),
            affiliate_url=str(body.get("affiliate_url") or ""),
            network=str(body.get("network") or ""),
            commission_pct=body.get("commission_pct"),
            writer_provider=getattr(request.app.state, "writer_provider", None),
            allow_private_hosts=bool(
                getattr(request.app.state, "allow_private_offer_hosts", False)
            ),
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except QuotaWaitRequested as exc:
        raise HTTPException(
            status_code=503,
            detail="AI đang tạm hết hạn mức; hãy thử lại sau ít phút.",
        ) from exc
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return JSONResponse(result, status_code=201)


@router.post("/offers/import-text", status_code=201)
def api_v1_import_offer_text(
    request: Request,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    raw_ws = body.get("workspace_id")
    if raw_ws is not None and (isinstance(raw_ws, bool) or not isinstance(raw_ws, int)):
        raise HTTPException(status_code=400, detail="workspace_id phải là số nguyên.")
    ws_id = resolve_workspace_id(paths.db_file, raw_ws, require_active=True)

    allowed = {
        "workspace_id",
        "name",
        "description",
        "kind",
        "source_url",
        "affiliate_url",
        "network",
        "price",
        "currency",
        "commission_pct",
    }
    unknown = sorted(str(k) for k in body.keys() if k not in allowed)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi nhập offer từ mô tả: {', '.join(unknown)}",
        )

    try:
        result = import_offer_from_text(
            paths,
            ws_id,
            name=str(body.get("name") or ""),
            description=str(body.get("description") or ""),
            kind=str(body.get("kind") or "own"),
            source_url=str(body.get("source_url") or ""),
            affiliate_url=str(body.get("affiliate_url") or ""),
            network=str(body.get("network") or ""),
            price=body.get("price"),
            currency=str(body.get("currency") or "VND"),
            commission_pct=body.get("commission_pct"),
            writer_provider=getattr(request.app.state, "writer_provider", None),
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except QuotaWaitRequested as exc:
        raise HTTPException(
            status_code=503,
            detail="AI đang tạm hết hạn mức; hãy thử lại sau ít phút.",
        ) from exc
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return JSONResponse(result, status_code=201)

