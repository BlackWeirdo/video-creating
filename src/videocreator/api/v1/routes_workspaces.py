"""Workspace CRUD and active-workspace switching endpoints for `/api/v1`."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from videocreator.ai.base import AIError
from videocreator.channels.bootstrap import apply_bootstrap, bootstrap_channel
from videocreator.channels.profiles import get_channel_profile, update_channel_profile
from videocreator.channels.stages import confirm_stage_suggestion
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import AppPaths
from videocreator.posting.base import PermanentPostError, TransientPostError
from videocreator.tracking.bio_page import publish_bio_page
from videocreator.workspaces import (
    archive_workspace,
    create_workspace,
    get_active_workspace_id,
    get_workspace,
    list_workspaces,
    set_active_workspace_id,
    update_workspace,
)

router = APIRouter()


class WorkspaceCreateBody(BaseModel):
    name: str
    slug: str = ""
    niche: str = "general"
    content_policy: str = "strict_footage"
    approval_mode: str = "single"
    default_aspect_ratio: str = "9:16"
    style_preset: str = "tiktok_karaoke"
    tg_chat_id: str = ""
    tg_bot_secret_key: str = ""
    settings: dict[str, Any] = Field(default_factory=dict)


class WorkspaceUpdateBody(BaseModel):
    name: str | None = None
    niche: str | None = None
    content_policy: str | None = None
    approval_mode: str | None = None
    default_aspect_ratio: str | None = None
    style_preset: str | None = None
    tg_chat_id: str | None = None
    tg_bot_secret_key: str | None = None
    settings: dict[str, Any] | None = None


@router.get("/workspaces")
def api_list_workspaces(
    request: Request,
    include_archived: bool = Query(default=False),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    items = list_workspaces(paths.db_file, include_archived=include_archived)
    return JSONResponse(
        {
            "workspaces": items,
            "active_workspace_id": get_active_workspace_id(paths.db_file),
        }
    )


@router.post("/workspaces", status_code=201)
def api_create_workspace(
    request: Request, body: WorkspaceCreateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        new_id = create_workspace(
            paths.db_file,
            name=body.name,
            slug=body.slug,
            niche=body.niche,
            content_policy=body.content_policy,
            approval_mode=body.approval_mode,
            default_aspect_ratio=body.default_aspect_ratio,
            style_preset=body.style_preset,
            tg_chat_id=body.tg_chat_id,
            tg_bot_secret_key=body.tg_bot_secret_key,
            settings=body.settings,
            actor="api",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    ws = get_workspace(paths.db_file, new_id)
    assert ws is not None
    return JSONResponse({"workspace": ws}, status_code=201)


@router.get("/workspaces/{workspace_id}")
def api_get_workspace(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws = get_workspace(paths.db_file, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail=f"Workspace {workspace_id} not found")
    return JSONResponse({"workspace": ws})


@router.patch("/workspaces/{workspace_id}")
def api_update_workspace(
    request: Request, workspace_id: int, body: WorkspaceUpdateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        ws = update_workspace(
            paths.db_file,
            workspace_id,
            name=body.name,
            niche=body.niche,
            content_policy=body.content_policy,
            approval_mode=body.approval_mode,
            default_aspect_ratio=body.default_aspect_ratio,
            style_preset=body.style_preset,
            tg_chat_id=body.tg_chat_id,
            tg_bot_secret_key=body.tg_bot_secret_key,
            settings=body.settings,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"workspace": ws})


@router.post("/workspaces/{workspace_id}/activate")
def api_activate_workspace(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        active_id = set_active_workspace_id(paths.db_file, workspace_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    ws = get_workspace(paths.db_file, active_id)
    return JSONResponse({"active_workspace_id": active_id, "workspace": ws})


@router.delete("/workspaces/{workspace_id}")
def api_archive_workspace(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        ws = archive_workspace(paths.db_file, workspace_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(
        {
            "workspace": ws,
            "active_workspace_id": get_active_workspace_id(paths.db_file),
        }
    )


@router.get("/workspaces/{workspace_id}/channel-profile")
def api_get_channel_profile(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        profile = get_channel_profile(paths.db_file, workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"profile": profile})


@router.put("/workspaces/{workspace_id}/channel-profile")
def api_put_channel_profile(
    request: Request,
    workspace_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        profile = update_channel_profile(
            paths.db_file, workspace_id, body, actor="api"
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"profile": profile})


@router.post("/workspaces/{workspace_id}/channel-profile/confirm-stage")
def api_confirm_channel_stage(request: Request, workspace_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        profile = confirm_stage_suggestion(paths.db_file, workspace_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"profile": profile})


@router.post("/workspaces/{workspace_id}/bio-page/publish")
def api_publish_workspace_bio_page(
    request: Request, workspace_id: int
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    uploader = getattr(request.app.state, "bio_uploader", None)
    try:
        result = publish_bio_page(
            paths,
            workspace_id,
            uploader=uploader,
            force=True,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermanentPostError as exc:
        raise HTTPException(
            status_code=400,
            detail=(
                "Chưa cấu hình đầy đủ Cloudflare R2 (cần R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, "
                "R2_SECRET_ACCESS_KEY, r2.bucket và r2.public_base) để đăng trang bio công khai."
            ),
        ) from exc
    except TransientPostError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Không thể tải trang bio lên Cloudflare R2: {exc}",
        ) from exc
    profile = get_channel_profile(paths.db_file, workspace_id)
    return JSONResponse({**result, "profile": profile})


@router.post("/workspaces/{workspace_id}/bootstrap")
def api_bootstrap_channel(
    request: Request,
    workspace_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    unknown = sorted(str(k) for k in body.keys() if k not in {"niche", "offer_id"})
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi tạo nháp khởi tạo kênh: {', '.join(unknown)}",
        )
    raw_offer_id = body.get("offer_id")
    if raw_offer_id is not None and (
        isinstance(raw_offer_id, bool) or not isinstance(raw_offer_id, int)
    ):
        raise HTTPException(status_code=400, detail="offer_id phải là số nguyên hoặc null.")

    try:
        draft = bootstrap_channel(
            paths,
            workspace_id,
            niche=str(body.get("niche") or ""),
            offer_id=raw_offer_id,
            secrets=request.app.state.secrets,
            writer_provider=getattr(request.app.state, "writer_provider", None),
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
    return JSONResponse({"draft": draft})


@router.post("/workspaces/{workspace_id}/bootstrap/apply")
def api_apply_bootstrap_channel(
    request: Request,
    workspace_id: int,
    body: dict[str, Any] = Body(...),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Body phải là object JSON.")
    unknown = sorted(
        str(k) for k in body.keys() if k not in {"draft", "selected_watch_items"}
    )
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Trường không hợp lệ khi áp dụng khởi tạo kênh: {', '.join(unknown)}",
        )

    try:
        result = apply_bootstrap(
            paths,
            workspace_id,
            body.get("draft"),  # type: ignore[arg-type]
            selected_watch_items=body.get("selected_watch_items"),
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(result)


