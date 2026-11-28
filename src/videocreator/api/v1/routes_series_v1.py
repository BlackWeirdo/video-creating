"""REST endpoints for workspace recurring series (`/api/v1/workspaces/{id}/series`, `/api/v1/series/{id}`)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from videocreator.campaigns.series import (
    create_series,
    delete_series,
    list_series,
    update_series,
)
from videocreator.paths import AppPaths
from videocreator.workspaces import require_workspace

router = APIRouter()


@router.get("/workspaces/{workspace_id}/series")
def api_v1_list_workspace_series(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        require_workspace(paths.db_file, workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"series": list_series(paths.db_file, workspace_id)})


@router.post("/workspaces/{workspace_id}/series", status_code=201)
def api_v1_create_workspace_series(
    request: Request,
    workspace_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    unknown = sorted(
        str(k)
        for k in body.keys()
        if k not in {"name", "format_id", "cadence", "title_template"}
    )
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi tạo series: {', '.join(unknown)}.",
        )
    try:
        created = create_series(
            paths.db_file,
            workspace_id,
            name=body.get("name"),  # type: ignore[arg-type]
            format_id=body.get("format_id"),
            cadence=body.get("cadence") if body.get("cadence") is not None else "daily",
            title_template=body.get("title_template", ""),
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"series": created}, status_code=201)


@router.patch("/series/{series_id}")
def api_v1_patch_series(
    request: Request,
    series_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    try:
        updated = update_series(paths.db_file, series_id, body, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"series": updated})


@router.delete("/series/{series_id}")
def api_v1_delete_series(request: Request, series_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        delete_series(paths.db_file, series_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"deleted": True, "id": series_id})
