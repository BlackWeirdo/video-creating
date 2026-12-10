"""Dashboard KPIs, Settings CRUD, masked Secrets management & AI Usage endpoints for `/api/v1`."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from videocreator.ai.budget import get_daily_api_spend
from videocreator.localday import budget_day
from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.services.secret_keys import KNOWN_SECRET_KEYS
from videocreator.config import Settings, load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.job_store import get_queue_summary
from videocreator.jobs import JobWorker
from videocreator.muse_gateway.errors import MuseGatewayError
from videocreator.muse_gateway.security import validate_gateway_base_url
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.readiness import clear_apify_usage_cache
from videocreator.trends.youtube import validate_youtube_api_key_format
from videocreator.workspaces import get_workspace

router = APIRouter()


class SecretsUpdateBody(BaseModel):
    secrets: dict[str, str] = Field(default_factory=dict)
    delete_keys: list[str] = Field(default_factory=list)


def _validate_api_endpoint_url(url: str, label: str) -> str:
    clean = (url or "").strip()
    if not clean:
        return ""
    parsed = urlsplit(clean)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https" and host:
        return clean
    if scheme == "http" and host in ("127.0.0.1", "localhost", "::1"):
        return clean
    raise HTTPException(
        status_code=400,
        detail=f"{label} phải dùng https:// (hoặc http://127.0.0.1 cho môi trường cục bộ).",
    )


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        elif v is not None:
            out[k] = v
    return out


@router.get("/dashboard")
def api_v1_dashboard(
    request: Request,
    workspace_id: int | None = Query(default=None),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    ws_id = resolve_workspace_id(paths.db_file, workspace_id)
    cfg = load_settings(paths.config_file)
    ws = get_workspace(paths.db_file, ws_id)

    def _cnt(sql: str, params: tuple[Any, ...]) -> int:
        r = query_one(paths.db_file, sql, params)
        return int(r["c"]) if r else 0

    vid_status_rows = query_all(
        paths.db_file,
        "SELECT status, COUNT(*) AS c FROM videos WHERE workspace_id = ? GROUP BY status",
        (ws_id,),
    )
    videos_by_status = {str(r["status"]): int(r["c"]) for r in vid_status_rows}

    counts = {
        "products": _cnt(
            "SELECT COUNT(*) AS c FROM products WHERE workspace_id = ? AND hidden = 0",
            (ws_id,),
        ),
        "footage": _cnt(
            "SELECT COUNT(*) AS c FROM footage WHERE workspace_id = ?", (ws_id,)
        ),
        "shots": _cnt(
            """
            SELECT COUNT(*) AS c FROM shots s
            LEFT JOIN footage f ON s.footage_id = f.id
            LEFT JOIN assets a ON s.asset_id = a.id
            WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
            """,
            (ws_id,),
        ),
        "trends": _cnt(
            "SELECT COUNT(*) AS c FROM trend_items WHERE workspace_id = ?", (ws_id,)
        ),
        "suggestions_new": _cnt(
            "SELECT COUNT(*) AS c FROM suggestions WHERE workspace_id = ? AND status IN ('new', 'sent')",
            (ws_id,),
        ),
        "videos_total": sum(videos_by_status.values()),
        "videos_by_status": videos_by_status,
        "accounts": _cnt(
            "SELECT COUNT(*) AS c FROM accounts WHERE workspace_id = ? AND enabled = 1",
            (ws_id,),
        ),
        "posts_scheduled": _cnt(
            """
            SELECT COUNT(*) AS c FROM posts p
            JOIN videos v ON p.video_id = v.id
            WHERE v.workspace_id = ? AND p.status = 'scheduled'
            """,
            (ws_id,),
        ),
        "posts_posted": _cnt(
            """
            SELECT COUNT(*) AS c FROM posts p
            JOIN videos v ON p.video_id = v.id
            WHERE v.workspace_id = ? AND p.status = 'posted'
            """,
            (ws_id,),
        ),
    }

    today = budget_day(paths.db_file)
    return JSONResponse(
        {
            "workspace_id": ws_id,
            "workspace": ws,
            "counts": counts,
            "queue": get_queue_summary(paths.db_file, workspace_id=ws_id),
            "ai_budget": {
                "day": today,
                "spent_usd": get_daily_api_spend(paths.db_file, bucket="daily", day=today),
                "limit_usd": cfg.budget.daily_usd,
            },
        }
    )


@router.get("/settings")
def api_v1_get_settings(request: Request) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    cfg = load_settings(paths.config_file)
    return JSONResponse(
        {"settings": cfg.model_dump(mode="json"), "data_dir": str(paths.data_dir)}
    )


@router.put("/settings")
async def api_v1_update_settings(
    request: Request, payload: dict[str, Any]
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    cur = load_settings(paths.config_file).model_dump(mode="json")
    incoming = payload.get("settings") if isinstance(payload.get("settings"), dict) else payload
    merged = _deep_merge(cur, incoming)
    try:
        validated = Settings.model_validate(merged)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    try:
        ZoneInfo(validated.schedule.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid timezone: {validated.schedule.timezone}"
        ) from exc

    try:
        validated.muse_gateway.base_url = validate_gateway_base_url(
            validated.muse_gateway.base_url, validated.muse_gateway.mode
        )
    except MuseGatewayError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cur_gateway_entry = str(((cur.get("muse_gateway") or {}).get("sidecar") or {}).get("gateway_entry") or "").strip()
    new_gateway_entry = validated.muse_gateway.sidecar.gateway_entry.strip()
    if new_gateway_entry and new_gateway_entry != cur_gateway_entry:
        raise HTTPException(
            status_code=403,
            detail="Không cho phép đổi muse_gateway.sidecar.gateway_entry qua HTTP API (hãy chỉnh trực tiếp trong config.toml).",
        )
    validated.ai.claude_base_url = _validate_api_endpoint_url(
        validated.ai.claude_base_url, "ai.claude_base_url"
    )
    if validated.ai.claude_provider_mode == "third_party" and not validated.ai.claude_base_url:
        raise HTTPException(
            status_code=400,
            detail="Khi chọn Anthropic bên thứ 3, cần nhập Base URL (https://... hoặc http://127.0.0.1...).",
        )
    validated.videogen.gateway_base_url = _validate_api_endpoint_url(
        validated.videogen.gateway_base_url, "videogen.gateway_base_url"
    )
    validated.r2.bucket = validated.r2.bucket.strip()
    validated.r2.public_base = _validate_api_endpoint_url(
        validated.r2.public_base, "r2.public_base"
    ).rstrip("/")

    prev_remote_ack = bool((cur.get("muse_gateway") or {}).get("remote_hardened_confirmed"))
    save_settings(paths.config_file, validated)
    worker: JobWorker | None = getattr(request.app.state, "worker", None)
    if worker is not None:
        await worker.reconfigure(
            io_concurrency=int(validated.worker.io_concurrency),
            compute_concurrency=int(validated.worker.compute_concurrency),
        )

    clear_apify_usage_cache()

    with get_conn(paths.db_file) as conn:
        record_audit(
            conn,
            actor="api",
            action="settings.updated",
            object_type="config",
            detail=f"io={validated.worker.io_concurrency}, compute={validated.worker.compute_concurrency}",
        )
        if validated.muse_gateway.remote_hardened_confirmed and not prev_remote_ack:
            record_audit(
                conn,
                actor="api",
                action="muse.remote_hardened_confirmed",
                object_type="muse_gateway",
                detail=f"base_url={validated.muse_gateway.base_url}",
            )
    return JSONResponse({"settings": validated.model_dump(mode="json")})


def _mask_secret_hint(raw_val: str | None) -> str:
    val = (raw_val or "").strip()
    if not val:
        return ""
    n = len(val)
    if n >= 12:
        return f"{val[:5]}••••{val[-3:]} ({n} ký tự)"
    if n >= 5:
        return f"{val[:2]}•••• ({n} ký tự)"
    return f"•••• ({n} ký tự)"


def _secret_format_warning(key_name: str, raw_val: str | None) -> str | None:
    if not raw_val:
        return None
    if key_name == "YOUTUBE_API_KEY":
        return validate_youtube_api_key_format(raw_val)
    return None


@router.get("/secrets")
def api_v1_list_secrets(request: Request) -> JSONResponse:
    """Lists secret metadata (`configured`, `masked_hint`, `warning`) without EVER exposing full secret values."""
    secrets: SecretsStore = request.app.state.secrets
    stored_keys = set(secrets.list_keys())
    known_names = {k for k, _ in KNOWN_SECRET_KEYS}
    items: list[dict[str, Any]] = []
    for key_name, label in KNOWN_SECRET_KEYS:
        has_val = secrets.has(key_name)
        raw_val = secrets.get(key_name) if has_val else None
        items.append(
            {
                "name": key_name,
                "label": label,
                "configured": has_val,
                "masked_hint": _mask_secret_hint(raw_val) if has_val else "",
                "warning": _secret_format_warning(key_name, raw_val) if has_val else None,
            }
        )
    for extra in sorted(stored_keys - known_names):
        if extra.startswith("ACCOUNT_TOKEN_"):
            continue
        has_val = secrets.has(extra)
        raw_val = secrets.get(extra) if has_val else None
        items.append(
            {
                "name": extra,
                "label": "Khóa tùy chỉnh",
                "configured": has_val,
                "masked_hint": _mask_secret_hint(raw_val) if has_val else "",
                "warning": None,
            }
        )
    return JSONResponse({"secrets": items})


@router.put("/secrets")
def api_v1_update_secrets(
    request: Request, body: SecretsUpdateBody
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    changed_keys: list[str] = []

    for raw_key, raw_val in body.secrets.items():
        clean_k = raw_key.strip()
        if not clean_k:
            continue
        clean_v = str(raw_val).strip()
        if clean_v:
            secrets.set(clean_k, clean_v)
            changed_keys.append(clean_k)

    deleted_keys: list[str] = []
    for raw_del in body.delete_keys:
        clean_d = raw_del.strip()
        if clean_d and secrets.has(clean_d):
            secrets.delete(clean_d)
            deleted_keys.append(clean_d)

    if changed_keys or deleted_keys:
        clear_apify_usage_cache()

    with get_conn(paths.db_file) as conn:
        record_audit(
            conn,
            actor="api",
            action="secrets.updated",
            object_type="secrets",
            detail=f"set={changed_keys}, deleted={deleted_keys}",
        )
    return JSONResponse(
        {
            "updated": changed_keys,
            "deleted": deleted_keys,
        }
    )


@router.get("/ai/usage")
def api_v1_ai_usage(
    request: Request,
    days: int = Query(default=30, ge=1, le=90),
) -> JSONResponse:
    paths: AppPaths = request.app.state.paths
    cfg = load_settings(paths.config_file)
    today = budget_day(paths.db_file)
    try:
        cutoff_day = (date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()
    except ValueError:
        cutoff_day = today
    rows = query_all(
        paths.db_file,
        """
        SELECT day, role, provider, model, route, kind,
               SUM(input_units) AS input_units,
               SUM(output_units) AS output_units,
               ROUND(SUM(cost_usd), 6) AS cost_usd,
               COUNT(*) AS calls
        FROM ai_usage
        WHERE day >= ?
        GROUP BY day, role, provider, model, route, kind
        ORDER BY day DESC, cost_usd DESC
        LIMIT ?
        """,
        (cutoff_day, days * 20),
    )
    return JSONResponse(
        {
            "day": today,
            "daily_budget_usd": cfg.budget.daily_usd,
            "spent_today_usd": get_daily_api_spend(paths.db_file, bucket="daily", day=today),
            "generative_spent_today_usd": get_daily_api_spend(
                paths.db_file, bucket="generative", day=today
            ),
            "studio_spent_today_usd": get_daily_api_spend(
                paths.db_file, bucket="studio", day=today
            ),
            "entries": rows,
        }
    )
