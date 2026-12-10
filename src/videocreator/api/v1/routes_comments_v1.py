"""REST endpoints for `/api/v1/comments` draft review, sending, dismissal, and refresh (WP-4.5)."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from videocreator.ai.base import BudgetExceeded
from videocreator.db import query_all
from videocreator.jobs import QuotaWaitRequested
from videocreator.network.comments import CommentSendError
from videocreator.network.comments.drafts import draft_comment_replies
from videocreator.network.comments.fetch import fetch_new_comments
from videocreator.network.comments.queries import (
    list_comment_fetch_errors,
    list_comments,
)
from videocreator.network.comments.send import (
    dismiss_comment,
    send_comment_reply,
)
from videocreator.paths import AppPaths

router = APIRouter()


class CommentReplySendBody(BaseModel):
    text: str


class CommentRefreshBody(BaseModel):
    workspace_id: int | None = None


@router.get("/comments")
def api_v1_list_comments(
    request: Request,
    workspace_id: int | None = Query(default=None),
    status: str = Query(default="drafted"),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        comments = list_comments(
            paths.db_file, workspace_id=workspace_id, status=status
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    fetch_errors = list_comment_fetch_errors(
        paths.db_file, workspace_id=workspace_id
    )
    return JSONResponse({"comments": comments, "fetch_errors": fetch_errors})


@router.post("/comments/{comment_id}/send")
async def api_v1_send_comment_reply(
    request: Request,
    comment_id: int,
    body: CommentReplySendBody,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    sender = getattr(request.app.state, "comment_sender", None)
    try:
        updated = await asyncio.to_thread(
            send_comment_reply,
            paths,
            comment_id,
            text=body.text,
            sender=sender,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CommentSendError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return JSONResponse({"comment": updated})


@router.post("/comments/{comment_id}/dismiss")
def api_v1_dismiss_comment(request: Request, comment_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        updated = dismiss_comment(paths.db_file, comment_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"comment": updated})


@router.post("/comments/refresh")
async def api_v1_refresh_comments(
    request: Request,
    workspace_id: int | None = Query(default=None),
    body: CommentRefreshBody | None = Body(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    target_ws = workspace_id if workspace_id is not None else (body.workspace_id if body else None)
    fetcher = getattr(request.app.state, "comment_fetcher", None)
    writer = getattr(request.app.state, "comment_writer", None)

    fetched = await asyncio.to_thread(
        fetch_new_comments,
        paths,
        fetcher=fetcher,
        workspace_id=target_ws,
    )

    ws_sql = "SELECT DISTINCT workspace_id FROM comment_replies WHERE status = 'new'"
    ws_params: list[Any] = []
    if target_ws is not None:
        ws_sql += " AND workspace_id = ?"
        ws_params.append(int(target_ws))
    ws_sql += " ORDER BY workspace_id ASC"
    ws_rows = await asyncio.to_thread(query_all, paths.db_file, ws_sql, tuple(ws_params))

    drafted = 0
    for ws_row in ws_rows:
        ws_id = int(ws_row["workspace_id"])
        try:
            drafted += await asyncio.to_thread(
                draft_comment_replies,
                paths,
                workspace_id=ws_id,
                writer_provider=writer,
            )
        except (QuotaWaitRequested, BudgetExceeded) as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc

    fetch_errors = list_comment_fetch_errors(paths.db_file, workspace_id=target_ws)
    return JSONResponse(
        {
            "fetched": fetched,
            "drafted": drafted,
            "fetch_errors": fetch_errors,
        }
    )
