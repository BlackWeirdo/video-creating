"""Muse Storyboards and Trend Motion Remix endpoints (`/api/v1/muse/storyboards*`, `/api/v1/muse/trends/*`)."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.api.v1.routes_muse_v1 import map_muse_http_error
from videocreator.muse_gateway.storyboard import (
    assemble_storyboard,
    create_storyboard,
    delete_storyboard,
    get_storyboard,
    list_storyboards,
    regenerate_storyboard_segment,
    start_storyboard_generation,
    update_storyboard,
)
from videocreator.muse_gateway.studio_bridge import create_trend_motion_remix_task
from videocreator.paths import AppPaths

router = APIRouter()


class MuseTrendRemixBody(BaseModel):
    workspace_id: int | None = None
    prompt: str = ""
    rights_confirmed: bool = False
    duration_sec: int = 10
    ratio: str = "9:16"


class MuseStoryboardCreateBody(BaseModel):
    workspace_id: int | None = None
    title: str
    segments: list[dict[str, Any]]
    ratio: str = "9:16"
    model: str | None = None
    continuity: bool = True
    narration: dict[str, Any] = Field(default_factory=dict)
    style_preset: str = "tiktok_karaoke"
    shared_refs: list[dict[str, Any]] = Field(default_factory=list)


class MuseStoryboardPatchBody(BaseModel):
    title: str | None = None
    style_preset: str | None = None
    narration: dict[str, Any] | None = None


class MuseSegmentRegenBody(BaseModel):
    prompt: str | None = None


@router.post("/muse/trends/{trend_id}/remix", status_code=201)
async def api_v1_muse_trend_remix(
    request: Request, trend_id: int, body: MuseTrendRemixBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id)
    try:
        task = await asyncio.to_thread(
            create_trend_motion_remix_task,
            paths,
            workspace_id=ws_id,
            trend_id=trend_id,
            prompt=body.prompt,
            rights_confirmed=body.rights_confirmed,
            duration_sec=body.duration_sec,
            ratio=body.ratio,
        )
        return JSONResponse({"task": task}, status_code=201)
    except Exception as exc:
        raise map_muse_http_error(exc) from exc


@router.get("/muse/storyboards")
async def api_v1_muse_list_storyboards(
    request: Request, workspace_id: int | None = Query(default=None)
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    return JSONResponse({"storyboards": list_storyboards(paths.db_file, workspace_id=ws_id)})


@router.post("/muse/storyboards", status_code=201)
async def api_v1_muse_create_storyboard(
    request: Request, body: MuseStoryboardCreateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id)
    try:
        sb = create_storyboard(
            paths,
            workspace_id=ws_id,
            title=body.title,
            segments=body.segments,
            ratio=body.ratio,
            model=body.model,
            continuity=body.continuity,
            narration=body.narration,
            style_preset=body.style_preset,
            shared_refs=body.shared_refs,
        )
        return JSONResponse({"storyboard": sb}, status_code=201)
    except Exception as exc:
        raise map_muse_http_error(exc) from exc


@router.get("/muse/storyboards/{sb_id}")
async def api_v1_muse_get_storyboard(request: Request, sb_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    sb = get_storyboard(paths.db_file, sb_id)
    if sb is None:
        raise HTTPException(status_code=404, detail=f"Storyboard #{sb_id} not found")
    return JSONResponse({"storyboard": sb})


@router.patch("/muse/storyboards/{sb_id}")
async def api_v1_muse_patch_storyboard(
    request: Request, sb_id: int, body: MuseStoryboardPatchBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    sb = update_storyboard(
        paths, sb_id, title=body.title, style_preset=body.style_preset, narration=body.narration
    )
    if sb is None:
        raise HTTPException(status_code=404, detail=f"Storyboard #{sb_id} not found")
    return JSONResponse({"storyboard": sb})


@router.delete("/muse/storyboards/{sb_id}")
async def api_v1_muse_delete_storyboard(request: Request, sb_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not delete_storyboard(paths.db_file, sb_id):
        raise HTTPException(status_code=404, detail=f"Storyboard #{sb_id} not found")
    return JSONResponse({"deleted": True})


@router.post("/muse/storyboards/{sb_id}/generate")
async def api_v1_muse_generate_storyboard(request: Request, sb_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        sb = await asyncio.to_thread(start_storyboard_generation, paths, sb_id)
        return JSONResponse({"storyboard": sb})
    except Exception as exc:
        raise map_muse_http_error(exc) from exc


@router.post("/muse/storyboards/{sb_id}/assemble")
async def api_v1_muse_assemble_storyboard(request: Request, sb_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        sb = await asyncio.to_thread(assemble_storyboard, paths, sb_id)
        return JSONResponse({"storyboard": sb})
    except Exception as exc:
        raise map_muse_http_error(exc) from exc


@router.post("/muse/storyboards/{sb_id}/segments/{seg_idx}/regenerate")
async def api_v1_muse_regen_storyboard_segment(
    request: Request, sb_id: int, seg_idx: int, body: MuseSegmentRegenBody | None = None
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    payload = body or MuseSegmentRegenBody()
    try:
        sb = await asyncio.to_thread(
            regenerate_storyboard_segment, paths, sb_id, seg_idx, prompt=payload.prompt
        )
        return JSONResponse({"storyboard": sb})
    except Exception as exc:
        raise map_muse_http_error(exc) from exc
