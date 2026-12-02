"""Workspace-scoped Watchlist, Trends, rea-video analysis & Suggestions endpoints for `/api/v1`."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.api.v1.routes_system import clear_nav_counts_cache
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.jobs import enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.asset_resolver import (
    RESOLVE_ASSETS_JOB_KIND,
    list_suggestion_asset_requests,
    summarize_asset_requests_by_suggestion,
)
from videocreator.secrets_store import SecretsStore
from videocreator.trends.analyse_queue import (
    enqueue_trend_analysis,
    retry_failed_analyses,
)
from videocreator.trends.apify import APIFY_SOURCE_CLASSES
from videocreator.trends.apify_watch import normalize_apify_watch
from videocreator.trends.auto_hunter import (
    acknowledge_hot_trends,
    get_auto_hunter_config,
    get_auto_hunter_status,
    is_trend_item_hot,
    update_auto_hunter_config,
)
from videocreator.trends.facebook import normalize_facebook_source
from videocreator.trends.links import add_pasted_link
from videocreator.trends.readiness import (
    evaluate_source_statuses,
    evaluate_trends_readiness,
    probe_source_connection,
)
from videocreator.trends.scan import build_trend_sources
from videocreator.trends.suggestion_actions import accept_suggestion, dismiss_suggestion

router = APIRouter()


class WatchItemCreateBody(BaseModel):
    workspace_id: int | None = None
    source: str = "youtube"
    kind: str = "keyword"
    value: str


class WatchItemPatchBody(BaseModel):
    enabled: bool


class TrendScanBody(BaseModel):
    workspace_id: int | None = None


class TrendRetryFailedBody(BaseModel):
    workspace_id: int | None = None


class AutoHunterUpdateBody(BaseModel):
    workspace_id: int | None = None
    enabled: bool | None = None
    interval_hours: int | None = None
    daily_auto_scan_cap: int | None = None
    quota_reserve_pct: int | None = None
    min_views: int | None = None
    min_outlier_mult: float | None = None
    hot_filter_mode: str | None = None
    notify_telegram: bool | None = None


class AutoHunterAckBody(BaseModel):
    workspace_id: int | None = None


class TrendLinkBody(BaseModel):
    workspace_id: int | None = None
    url: str


class SuggestionAcceptBody(BaseModel):
    workspace_id: int | None = None
    count: int = 1
    auto_render: bool = False
    render_mode: str | None = None


# ---------- Watchlist ----------


@router.get("/watchlist")
async def api_v1_list_watchlist(
    request: Request,
    workspace_id: int | None = Query(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    readiness = await asyncio.to_thread(
        evaluate_trends_readiness, paths, secrets, ws_id, check_apify_live=True
    )
    auto_hunter = await asyncio.to_thread(
        get_auto_hunter_status, paths, secrets, ws_id, check_apify_live=False
    )
    return JSONResponse(
        {
            "watchlist": readiness["watchlist"],
            "sources": readiness["sources"],
            "scan_readiness": readiness["scan_readiness"],
            "ai_readiness": readiness["ai_readiness"],
            "link_readiness": readiness["link_readiness"],
            "auto_hunter": auto_hunter,
            "workspace_id": ws_id,
        }
    )


@router.post("/watchlist", status_code=201)
def api_v1_create_watch_item(
    request: Request, body: WatchItemCreateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)
    src_name = body.source.strip()
    kind_name = body.kind.strip()
    clean_val = body.value.strip()
    if not clean_val:
        raise HTTPException(status_code=400, detail="Giá trị theo dõi không được rỗng")
    if kind_name in ("keyword", "hashtag") and "," in clean_val:
        raise HTTPException(
            status_code=400,
            detail="Mỗi mục theo dõi chỉ chứa một từ khóa hoặc hashtag; hãy tách thành nhiều mục.",
        )

    adapter = build_trend_sources(paths, secrets, include_all=True).get(src_name)
    if adapter is None:
        raise HTTPException(status_code=400, detail=f"Nguồn '{src_name}' không tồn tại")

    statuses = evaluate_source_statuses(paths, secrets, check_apify_live=False)
    src_status = next((s for s in statuses if s["name"] == src_name), None)
    if src_status is not None and src_status["state"] == "locked":
        raise HTTPException(
            status_code=400,
            detail=f"Nguồn {src_status['label']} đang bị khóa: {src_status['reason']}",
        )

    if kind_name not in adapter.kinds:
        raise HTTPException(
            status_code=400,
            detail=f"Nguồn {src_name} chỉ nhận loại: {', '.join(adapter.kinds)}",
        )
    try:
        if isinstance(adapter, APIFY_SOURCE_CLASSES):
            clean_val = normalize_apify_watch(src_name, kind_name, clean_val)
        elif src_name == "facebook":
            clean_val = normalize_facebook_source(clean_val)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO watch_items (source, kind, value, enabled, workspace_id)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(workspace_id, source, kind, value) DO UPDATE SET
                enabled = 1
            """,
            (src_name, kind_name, clean_val, ws_id),
        )
        row = conn.execute(
            """
            SELECT * FROM watch_items
            WHERE workspace_id = ? AND source = ? AND kind = ? AND value = ?
            """,
            (ws_id, src_name, kind_name, clean_val),
        ).fetchone()
        item_dict = dict(row) if row is not None else {}
        record_audit(
            conn,
            actor="api",
            action="watchlist.upserted",
            object_type="watch_item",
            object_id=int(item_dict.get("id") or 0),
            detail=f"ws={ws_id}, {src_name}/{kind_name}={clean_val}",
        )
    return JSONResponse({"item": item_dict}, status_code=201)


@router.patch("/watchlist/{item_id}")
def api_v1_patch_watch_item(
    request: Request, item_id: int, body: WatchItemPatchBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    existing = query_one(paths.db_file, "SELECT * FROM watch_items WHERE id = ?", (item_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Watch item #{item_id} not found")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE watch_items SET enabled = ? WHERE id = ?",
            (1 if body.enabled else 0, item_id),
        )
    updated = query_one(paths.db_file, "SELECT * FROM watch_items WHERE id = ?", (item_id,))
    return JSONResponse({"item": updated})


@router.delete("/watchlist/{item_id}")
def api_v1_delete_watch_item(request: Request, item_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    existing = query_one(paths.db_file, "SELECT id FROM watch_items WHERE id = ?", (item_id,))
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Watch item #{item_id} not found")
    with get_conn(paths.db_file) as conn:
        conn.execute("DELETE FROM watch_items WHERE id = ?", (item_id,))
    return JSONResponse({"deleted": True, "item_id": item_id})


# ---------- Trends, Auto Hunter & Pasted Links ----------


def _serialize_trend_item(
    row: dict[str, Any], auto_cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    metrics = loads_or(row.get("metrics_json"), {})
    source = str(row.get("source") or "")
    caption = str(row.get("caption") or "").strip()
    title = str(row.get("title") or "").strip() or caption[:120]
    is_hot = (
        is_trend_item_hot(
            source,
            metrics,
            min_views=int(auto_cfg["min_views"]),
            min_outlier_mult=float(auto_cfg["min_outlier_mult"]),
            hot_filter_mode=str(auto_cfg["hot_filter_mode"]),
        )
        if auto_cfg is not None
        else False
    )
    return {
        "id": int(row["id"]),
        "workspace_id": int(row.get("workspace_id") or 1),
        "source": source,
        "external_id": str(row.get("external_id") or ""),
        "url": str(row.get("url") or ""),
        "author": str(row.get("author") or ""),
        "title": title,
        "score": float(row.get("score") or 0.0),
        "metrics": metrics,
        "is_hot": is_hot,
        "analysis": loads_or(row.get("analysis_json"), None),
        "analysis_status": str(row.get("analysis_status") or "pending"),
        "analysis_error": row.get("analysis_error"),
        "analysis_attempts": int(row.get("analysis_attempts") or 0),
        "analysis_retry_at": row.get("analysis_retry_at"),
        "fetched_at": str(row.get("fetched_at") or ""),
    }


@router.get("/trends/auto-hunter")
async def api_v1_get_auto_hunter(
    request: Request,
    workspace_id: int | None = Query(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    status = await asyncio.to_thread(
        get_auto_hunter_status, paths, secrets, ws_id, check_apify_live=True
    )
    return JSONResponse({"auto_hunter": status, "workspace_id": ws_id})


@router.put("/trends/auto-hunter")
async def api_v1_update_auto_hunter(
    request: Request,
    body: AutoHunterUpdateBody,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)
    try:
        await asyncio.to_thread(
            update_auto_hunter_config,
            paths.db_file,
            ws_id,
            enabled=body.enabled,
            interval_hours=body.interval_hours,
            daily_auto_scan_cap=body.daily_auto_scan_cap,
            quota_reserve_pct=body.quota_reserve_pct,
            min_views=body.min_views,
            min_outlier_mult=body.min_outlier_mult,
            hot_filter_mode=body.hot_filter_mode,
            notify_telegram=body.notify_telegram,
            actor="api",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    clear_nav_counts_cache()
    status = await asyncio.to_thread(
        get_auto_hunter_status, paths, secrets, ws_id, check_apify_live=False
    )
    return JSONResponse({"auto_hunter": status, "workspace_id": ws_id})


@router.post("/trends/auto-hunter/ack-hot")
async def api_v1_ack_hot_trends(
    request: Request,
    body: AutoHunterAckBody | None = None,
    workspace_id: int | None = Query(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    eff_ws = body.workspace_id if body and body.workspace_id is not None else workspace_id
    ws_id = resolve_workspace_id(paths.db_file, eff_ws)
    await asyncio.to_thread(acknowledge_hot_trends, paths.db_file, ws_id)
    clear_nav_counts_cache()
    return JSONResponse({"acknowledged": True, "unseen_hot_count": 0, "workspace_id": ws_id})


@router.get("/trends")
def api_v1_list_trends(
    request: Request,
    workspace_id: int | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    auto_cfg = get_auto_hunter_config(paths.db_file, ws_id)
    sql = "SELECT * FROM trend_items WHERE workspace_id = ?"
    params: list[Any] = [ws_id]
    if source and source.strip():
        sql += " AND source = ?"
        params.append(source.strip())
    sql += " ORDER BY score DESC, id DESC LIMIT ?"
    params.append(limit)
    rows = query_all(paths.db_file, sql, params)
    return JSONResponse(
        {
            "trends": [_serialize_trend_item(r, auto_cfg) for r in rows],
            "workspace_id": ws_id,
        }
    )


@router.post("/trends/scan")
async def api_v1_scan_trends(
    request: Request,
    body: TrendScanBody | None = None,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    ws_id = resolve_workspace_id(
        paths.db_file, body.workspace_id if body else None, require_active=True
    )
    readiness = await asyncio.to_thread(
        evaluate_trends_readiness, paths, secrets, ws_id, check_apify_live=True
    )
    scan_info = readiness["scan_readiness"]
    if not scan_info["can_scan"]:
        raise HTTPException(status_code=400, detail=scan_info["reason"])
    existing_auto = query_one(
        paths.db_file,
        """
        SELECT id FROM jobs
        WHERE workspace_id = ?
          AND kind = 'auto_scan_trends'
          AND status IN ('queued', 'running', 'waiting_quota')
        ORDER BY id DESC LIMIT 1
        """,
        (ws_id,),
    )
    if existing_auto is not None:
        return JSONResponse(
            {
                "queued": True,
                "job_id": int(existing_auto["id"]),
                "workspace_id": ws_id,
                "scan_readiness": scan_info,
                "ai_readiness": readiness["ai_readiness"],
            }
        )
    job_id = enqueue_job(
        paths.db_file,
        "scan_trends",
        ref_id=ws_id,
        lane="io",
        workspace_id=ws_id,
        dedupe_active=True,
    )
    return JSONResponse(
        {
            "queued": True,
            "job_id": job_id,
            "workspace_id": ws_id,
            "scan_readiness": scan_info,
            "ai_readiness": readiness["ai_readiness"],
        }
    )


@router.post("/trends/retry-failed")
def api_v1_retry_failed_trends(
    request: Request,
    body: TrendRetryFailedBody | None = None,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(
        paths.db_file, body.workspace_id if body else None, require_active=True
    )
    result = retry_failed_analyses(paths, ws_id, actor="api")
    return JSONResponse(result)


@router.post("/trends/sources/{source}/test")
async def api_v1_test_trend_source(
    request: Request,
    source: str,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    try:
        result = await asyncio.to_thread(probe_source_connection, paths, secrets, source)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sources = await asyncio.to_thread(
        evaluate_source_statuses, paths, secrets, check_apify_live=False
    )
    return JSONResponse({"result": result, "sources": sources})


@router.post("/trends/link", status_code=201)
async def api_v1_add_trend_link(
    request: Request, body: TrendLinkBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id, require_active=True)
    try:
        trend_id, _item = await asyncio.to_thread(
            add_pasted_link, paths, body.url, workspace_id=ws_id, actor="api"
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = query_one(paths.db_file, "SELECT * FROM trend_items WHERE id = ?", (trend_id,))
    assert row is not None
    return JSONResponse({"trend": _serialize_trend_item(row)}, status_code=201)


@router.post("/trends/{item_id}/analyse")
def api_v1_analyse_trend(request: Request, item_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    row = query_one(paths.db_file, "SELECT id FROM trend_items WHERE id = ?", (item_id,))
    if row is None:
        raise HTTPException(status_code=404, detail=f"Trend item #{item_id} not found")
    queued = enqueue_trend_analysis(paths, item_id, allow_reanalyse=True)
    return JSONResponse({"queued": queued, "item_id": item_id})


# ---------- Suggestions ----------


@router.get("/suggestions")
def api_v1_list_suggestions(
    request: Request,
    workspace_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    sql = "SELECT * FROM suggestions WHERE workspace_id = ?"
    params: list[Any] = [ws_id]
    if status:
        sql += " AND status = ?"
        params.append(status.strip())
    sql += " ORDER BY id DESC LIMIT 100"
    rows = query_all(paths.db_file, sql, params)
    summaries = summarize_asset_requests_by_suggestion(
        paths.db_file, [int(r["id"]) for r in rows]
    )
    items = [
        {
            **r,
            "formula": loads_or(r.get("formula_json"), {}),
            "asset_summary": summaries.get(int(r["id"])),
        }
        for r in rows
    ]
    return JSONResponse({"suggestions": items, "workspace_id": ws_id})


@router.get("/suggestions/{suggestion_id}/assets")
def api_v1_list_suggestion_assets(
    request: Request,
    suggestion_id: int,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    sug_row = query_one(
        paths.db_file,
        "SELECT id, workspace_id FROM suggestions WHERE id = ?",
        (suggestion_id,),
    )
    if sug_row is None:
        raise HTTPException(status_code=404, detail=f"Suggestion #{suggestion_id} not found")
    assets = list_suggestion_asset_requests(paths.db_file, suggestion_id)
    summary = summarize_asset_requests_by_suggestion(paths.db_file, [suggestion_id]).get(
        suggestion_id
    ) or {"total": 0, "ready": 0, "generating": 0, "rejected": 0, "failed": 0}
    return JSONResponse(
        {
            "suggestion_id": suggestion_id,
            "workspace_id": int(sug_row.get("workspace_id") or 1),
            "assets": assets,
            "summary": summary,
        }
    )


@router.post("/suggestions/{suggestion_id}/accept")
def api_v1_accept_suggestion(
    request: Request,
    suggestion_id: int,
    body: SuggestionAcceptBody | None = None,
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    sug_row = query_one(
        paths.db_file, "SELECT workspace_id FROM suggestions WHERE id = ?", (suggestion_id,)
    )
    if sug_row is None:
        raise HTTPException(status_code=404, detail=f"Suggestion #{suggestion_id} not found")
    ws_id = int((body.workspace_id if body and body.workspace_id is not None else None) or sug_row.get("workspace_id") or 1)
    try:
        job_id = accept_suggestion(
            paths,
            suggestion_id,
            count=body.count if body else 1,
            auto_render=body.auto_render if body else False,
            actor="api",
            render_mode=body.render_mode if body else None,
            workspace_id=ws_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job_kind: str | None = None
    if job_id is not None:
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE jobs SET workspace_id = ? WHERE id = ?",
                (ws_id, int(job_id)),
            )
            conn.execute(
                "UPDATE videos SET workspace_id = ? WHERE suggestion_id = ?",
                (ws_id, suggestion_id),
            )
        jrow = query_one(paths.db_file, "SELECT kind FROM jobs WHERE id = ?", (int(job_id),))
        job_kind = str(jrow["kind"]) if jrow and jrow.get("kind") else None
    return JSONResponse(
        {
            "accepted": job_id is not None,
            "job_id": job_id,
            "job_kind": job_kind,
            "producing_assets": job_kind == RESOLVE_ASSETS_JOB_KIND,
            "suggestion_id": suggestion_id,
        }
    )


class TrendSendBatchBody(BaseModel):
    workspace_id: int | None = None
    title: str = ""
    trend_ids: list[int]
    ab_count: int = 2
    style_presets: list[str] = ["tiktok_karaoke", "neon_glow"]
    aspect_ratio: str = "9:16"
    target_lang: str = "vi"
    sync: bool = False


class TrendSendLocalizeBody(BaseModel):
    workspace_id: int | None = None
    mode: str = "reup_vi"
    target_lang: str = "vi"
    hardsub_mode: str = "blur_bar"
    style_preset: str = "tiktok_karaoke"
    aspect_ratio: str = "9:16"
    sync_extract: bool = False


@router.post("/suggestions/{suggestion_id}/dismiss")
def api_v1_dismiss_suggestion(request: Request, suggestion_id: int) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    try:
        ok = dismiss_suggestion(paths.db_file, suggestion_id, actor="api")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse({"dismissed": ok, "suggestion_id": suggestion_id})


@router.post("/trends/{trend_id}/send-to-localize", status_code=201)
async def api_v1_trend_send_to_localize(
    request: Request,
    trend_id: int,
    body: TrendSendLocalizeBody | None = None,
) -> JSONResponse:
    from videocreator.pipeline.localize import create_localize_project, run_localize_extract

    paths: AppPaths = request.app.state.paths
    trend_row = query_one(paths.db_file, "SELECT * FROM trend_items WHERE id = ?", (trend_id,))
    if trend_row is None:
        raise HTTPException(status_code=404, detail=f"Trend #{trend_id} not found")

    payload = body or TrendSendLocalizeBody()
    ws_id = resolve_workspace_id(
        paths.db_file,
        payload.workspace_id if payload.workspace_id is not None else int(trend_row.get("workspace_id") or 1),
    )
    title = (str(trend_row.get("caption") or "").strip()[:60]) or f"Trend #{trend_id}"
    try:
        proj = create_localize_project(
            paths,
            workspace_id=ws_id,
            title=title,
            mode=payload.mode,
            source_url=str(trend_row.get("url") or ""),
            source_trend_id=trend_id,
            target_lang=payload.target_lang,
            hardsub_mode=payload.hardsub_mode,
            style_preset=payload.style_preset,
            aspect_ratio=payload.aspect_ratio,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id: int | None = None
    if payload.sync_extract:
        try:
            proj = await asyncio.to_thread(run_localize_extract, paths, int(proj["id"]))
        except Exception:
            pass
    else:
        job_id = enqueue_job(
            paths.db_file,
            "localize_extract",
            ref_id=int(proj["id"]),
            lane="compute",
            workspace_id=ws_id,
        )
    return JSONResponse({"project": proj, "job_id": job_id}, status_code=201)


@router.post("/trends/send-to-batch", status_code=201)
async def api_v1_trends_send_to_batch(
    request: Request,
    body: TrendSendBatchBody,
) -> JSONResponse:
    from videocreator.pipeline.batch_studio import create_batch_run, run_batch_run

    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, body.workspace_id)
    try:
        batch = create_batch_run(
            paths,
            workspace_id=ws_id,
            title=body.title or f"Trend Batch ({len(body.trend_ids)} items)",
            source_kind="trends",
            items=body.trend_ids,
            ab_count=body.ab_count,
            style_presets=body.style_presets,
            aspect_ratio=body.aspect_ratio,
            target_lang=body.target_lang,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id: int | None = None
    if body.sync:
        batch = await asyncio.to_thread(run_batch_run, paths, int(batch["id"]))
    else:
        job_id = enqueue_job(
            paths.db_file,
            "batch_run",
            ref_id=int(batch["id"]),
            lane="io",
            workspace_id=ws_id,
        )
    return JSONResponse({"batch": batch, "job_id": job_id}, status_code=201)


# ---------- Format Library ----------


class FormatPatchBody(BaseModel):
    name: str | None = None
    status: str | None = None


@router.get("/formats")
async def api_v1_list_formats(
    request: Request,
    workspace_id: int | None = Query(default=None),
) -> JSONResponse:
    from videocreator.trends.formats import list_formats

    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    formats = await asyncio.to_thread(list_formats, paths.db_file, ws_id)
    return JSONResponse({"formats": formats, "workspace_id": ws_id})


@router.patch("/formats/{format_id}")
async def api_v1_patch_format(
    request: Request,
    format_id: int,
    body: FormatPatchBody,
) -> JSONResponse:
    from videocreator.trends.formats import update_format

    paths: AppPaths = request.app.state.paths
    patch = body.model_dump(exclude_unset=True)
    try:
        updated = await asyncio.to_thread(
            update_format,
            paths.db_file,
            format_id,
            patch,
            actor="api",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"format": updated})
