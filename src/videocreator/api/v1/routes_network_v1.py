"""REST endpoints for `/api/v1/network` channel health overview & refresh (WP-3.1)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from videocreator.network.health import collect_channel_stats, network_overview
from videocreator.paths import AppPaths

router = APIRouter()


@router.get("/network")
def api_v1_network_overview(request: Request) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    channels = network_overview(paths.db_file)
    return JSONResponse({"channels": channels})


@router.post("/network/refresh")
async def api_v1_network_refresh(request: Request) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    accounts = await asyncio.to_thread(collect_channel_stats, paths)
    return JSONResponse({"accounts": accounts})
