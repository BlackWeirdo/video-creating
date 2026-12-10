"""Multipart CSV preview and import endpoints for `/api/v1/conversions` (WP-2.3)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.api.v1.uploads import parse_csv_mapping_form, read_csv_upload_bytes
from videocreator.paths import AppPaths
from videocreator.tracking.conversions import (
    MAX_CONVERSION_CSV_BYTES,
    ConversionPeriodOverlapError,
    import_conversions_csv,
    preview_csv,
)

router = APIRouter()
_INVALID_CSV_EXT_MSG = "Chỉ chấp nhận file báo cáo định dạng .csv"


@router.post("/conversions/preview")
async def api_v1_preview_conversions_csv(
    file: UploadFile = File(...),
) -> JSONResponse:
    raw_bytes = await read_csv_upload_bytes(
        file,
        max_bytes=MAX_CONVERSION_CSV_BYTES,
        invalid_ext_message=_INVALID_CSV_EXT_MSG,
    )
    try:
        preview = await asyncio.to_thread(preview_csv, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(preview)


@router.post("/conversions/import")
async def api_v1_import_conversions_csv(
    request: Request,
    file: UploadFile = File(...),
    workspace_id: int | None = Form(default=None),
    source: str = Form(...),
    mapping: str = Form(...),
    period_start: str | None = Form(default=None),
    period_end: str | None = Form(default=None),
    each_row_is_order: bool = Form(default=False),
    replace_overlapping: bool = Form(default=False),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id, require_active=True)
    raw_bytes = await read_csv_upload_bytes(
        file,
        max_bytes=MAX_CONVERSION_CSV_BYTES,
        invalid_ext_message=_INVALID_CSV_EXT_MSG,
    )
    mapping_obj = parse_csv_mapping_form(mapping)

    try:
        result = await asyncio.to_thread(
            import_conversions_csv,
            paths,
            ws_id,
            raw_bytes,
            source=source,
            mapping=mapping_obj,
            period_start=period_start,
            period_end=period_end,
            each_row_is_order=each_row_is_order,
            replace_overlapping=replace_overlapping,
        )
    except ConversionPeriodOverlapError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(result)
