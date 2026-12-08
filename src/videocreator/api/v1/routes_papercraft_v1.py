"""Papercraft pop-up 3D clip status, creation, and history endpoints for `/api/v1`."""
from __future__ import annotations

import math

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.jobs import enqueue_job
from videocreator.papercraft.engine import (
    DEFAULT_DURATION_S,
    MAX_DURATION_S,
    MIN_DURATION_S,
    PRESETS,
    WORLDS,
    probe_papercraft_gpu,
    world_moods,
    world_presets,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND
from videocreator.papercraft.store import create_papercraft_render, list_papercraft_renders
from videocreator.paths import AppPaths
from videocreator.workspaces import require_workspace

router = APIRouter()


class PapercraftRenderCreateBody(BaseModel):
    workspace_id: int | None = None
    world: str = "countryside"
    preset: str = "rise"
    mood: str = "day"
    duration_s: float = DEFAULT_DURATION_S


@router.get("/papercraft/status")
def api_v1_papercraft_status(refresh: bool = Query(default=False)) -> JSONResponse:
    gpu = probe_papercraft_gpu(refresh=refresh)
    return JSONResponse(
        {
            "available": bool(gpu.get("available")),
            "renderer": gpu.get("renderer"),
            "reason": gpu.get("reason"),
            "worlds": [
                {
                    "id": world_id,
                    "label": meta["label"],
                    "description": meta["description"],
                    "presets": [
                        {"id": preset_id, "label": PRESETS[preset_id]}
                        for preset_id in world_presets(world_id)
                    ],
                    "moods": [
                        {"id": mood_id, "label": label}
                        for mood_id, label in world_moods(world_id).items()
                    ],
                }
                for world_id, meta in WORLDS.items()
            ],
            "duration": {
                "min": MIN_DURATION_S,
                "max": MAX_DURATION_S,
                "default": DEFAULT_DURATION_S,
            },
        }
    )


@router.post("/papercraft/renders")
def api_v1_create_papercraft_render(
    request: Request,
    body: PapercraftRenderCreateBody,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths

    # 1. Resolve and verify active workspace
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)

    # 2. Enforce full_ai policy
    ws = require_workspace(paths.db_file, ws_id)
    if str(ws.get("content_policy") or "") != "full_ai":
        raise HTTPException(
            status_code=400,
            detail="Cảnh giấy chỉ dùng cho workspace chế độ AI hoàn toàn (full_ai).",
        )

    # 3. Validate parameters before probing Chrome GPU
    if body.world not in WORLDS:
        raise HTTPException(
            status_code=400,
            detail=f"Thế giới giấy không hợp lệ: '{body.world}'. Giá trị hợp lệ: {', '.join(WORLDS)}.",
        )
    allowed_presets = world_presets(body.world)
    if body.preset not in allowed_presets:
        raise HTTPException(
            status_code=400,
            detail=f"Kiểu quay không hợp lệ: '{body.preset}'. Giá trị hợp lệ: {', '.join(allowed_presets)}.",
        )
    allowed_moods = world_moods(body.world)
    if body.mood not in allowed_moods:
        raise HTTPException(
            status_code=400,
            detail=f"Bầu không khí không hợp lệ: '{body.mood}'. Giá trị hợp lệ: {', '.join(allowed_moods)}.",
        )
    duration_s = float(body.duration_s)
    if not math.isfinite(duration_s) or duration_s < MIN_DURATION_S or duration_s > MAX_DURATION_S:
        raise HTTPException(
            status_code=400,
            detail=f"Thời lượng không hợp lệ: {body.duration_s}. Giá trị hợp lệ từ {MIN_DURATION_S} đến {MAX_DURATION_S} giây.",
        )

    # 4. Probe GPU availability
    gpu = probe_papercraft_gpu()
    if not gpu.get("available"):
        raise HTTPException(
            status_code=400,
            detail=str(gpu.get("reason") or "Không có GPU dùng được cho cảnh giấy."),
        )

    # 5. Persist render row and enqueue compute job
    row = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world=body.world,
        preset=body.preset,
        mood=body.mood,
        duration_s=duration_s,
    )
    job_id = enqueue_job(
        paths.db_file,
        PAPERCRAFT_JOB_KIND,
        ref_id=int(row["id"]),
        workspace_id=ws_id,
        dedupe_active=True,
    )
    return JSONResponse({**row, "video_url": None, "job_id": job_id}, status_code=201)


@router.get("/papercraft/renders")
def api_v1_list_papercraft_renders(
    request: Request,
    workspace_id: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    items = list_papercraft_renders(paths.db_file, ws_id, limit=limit)
    return JSONResponse({"items": items})
