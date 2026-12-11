"""OAuth 2.0 callback & redirect mounts (`GET /oauth/{platform}/start`, `/callback`, `POST /code`)."""
from __future__ import annotations

import asyncio
import html
from typing import Literal
from urllib.parse import quote, urlparse

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from videocreator.logging_setup import redact_text
from videocreator.paths import AppPaths
from videocreator.posting.oauth import build_authorize_url
from videocreator.posting.oauth_exchange import exchange_code_for_account
from videocreator.secrets_store import SecretsStore

router = APIRouter()


def _validate_oauth_platform(platform: str) -> Literal["threads", "tiktok", "youtube"]:
    if platform not in ("threads", "tiktok", "youtube"):
        raise HTTPException(
            status_code=400,
            detail=f"Nền tảng OAuth không hỗ trợ: {platform} (chỉ hỗ trợ threads, tiktok, youtube)",
        )
    return platform  # type: ignore[return-value]


_OAUTH_PLATFORM_NAMES: dict[str, str] = {
    "youtube": "YouTube",
    "tiktok": "TikTok",
    "threads": "Threads",
}


def _redact_err_text(exc: Exception, secrets: SecretsStore) -> str:
    raw_vals: list[str] = []
    for key in secrets.list_keys():
        val = secrets.get(key)
        if val and len(val) >= 6:
            raw_vals.append(val)
    vals = sorted(raw_vals, key=len, reverse=True)
    return redact_text(str(exc), vals)[:240]


def _safe_err(exc: Exception, secrets: SecretsStore) -> str:
    return quote(_redact_err_text(exc, secrets))


def _oauth_result_page(title: str, detail: str, status_code: int) -> HTMLResponse:
    safe_title = html.escape(title)
    safe_detail = html.escape(detail)
    role_attr = ' role="alert"' if status_code >= 400 else ' role="status"'
    body = f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Video Creator V2 — {safe_title}</title>
  <style>
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      background: #0b0f19;
      color: #e2e8f0;
      display: flex;
      min-height: 100vh;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }}
    .panel {{
      max-width: 560px;
      width: 100%;
      background: #111827;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 28px;
      box-shadow: 0 20px 45px rgba(0, 0, 0, 0.45);
    }}
    h1 {{ margin: 0 0 10px; font-size: 20px; color: #f8fafc; }}
    p {{ margin: 0; line-height: 1.6; color: #cbd5e1; font-size: 14px; }}
  </style>
</head>
<body>
  <main class="panel"{role_attr}>
    <h1>{safe_title}</h1>
    <p>{safe_detail}</p>
  </main>
</body>
</html>
"""
    return HTMLResponse(
        content=body,
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/oauth/{platform}/start")
def oauth_start_route(
    request: Request,
    platform: str,
    lang: str = "vi",
    redirect_uri: str | None = None,
) -> RedirectResponse:
    plat = _validate_oauth_platform(platform)
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    clean_lang: Literal["vi", "en"] = "en" if lang == "en" else "vi"
    expected_path = f"/oauth/{plat}/callback"
    default_cb = str(request.base_url).rstrip("/") + expected_path
    cb_uri = (redirect_uri or default_cb).strip()
    if redirect_uri:
        parsed_cb = urlparse(cb_uri)
        parsed_base = urlparse(default_cb)
        if (
            parsed_cb.scheme not in ("http", "https")
            or parsed_cb.netloc.lower() != parsed_base.netloc.lower()
            or parsed_cb.path != expected_path
        ):
            raise HTTPException(
                status_code=400,
                detail="redirect_uri không hợp lệ (phải cùng host ứng dụng)",
            )

    try:
        auth_url, _ = build_authorize_url(
            paths,
            plat,
            redirect_uri=cb_uri,
            lang=clean_lang,
            secrets_store=secrets,
        )
    except ValueError as exc:
        return RedirectResponse(
            url=f"/accounts?err={_safe_err(exc, secrets)}", status_code=303
        )

    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/oauth/{platform}/callback")
async def oauth_callback_route(
    request: Request,
    platform: str,
    code: str = "",
    state: str = "",
    error: str = "",
) -> HTMLResponse:
    plat = _validate_oauth_platform(platform)
    if error:
        return _oauth_result_page(
            "Chưa nối được kênh",
            f"OAuth {plat} từ chối: {error[:160]}",
            400,
        )
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    try:
        await asyncio.to_thread(
            exchange_code_for_account,
            paths,
            plat,
            code=code,
            state=state,
            secrets_store=secrets,
        )
    except Exception as exc:
        return _oauth_result_page(
            "Chưa nối được kênh",
            _redact_err_text(exc, secrets),
            400,
        )
    label = _OAUTH_PLATFORM_NAMES.get(plat, plat)
    return _oauth_result_page(
        f"Đã nối kênh {label}",
        "Quay lại cửa sổ Video Creator V2 và tải lại trang Duyệt & Kênh để thấy kênh mới.",
        200,
    )


@router.post("/oauth/{platform}/code")
async def oauth_paste_code_route(
    request: Request,
    platform: str,
    code: str = Form(...),
    state: str = Form(...),
) -> RedirectResponse:
    plat = _validate_oauth_platform(platform)
    paths: AppPaths = request.app.state.paths
    secrets: SecretsStore = request.app.state.secrets
    try:
        await asyncio.to_thread(
            exchange_code_for_account,
            paths,
            plat,
            code=code,
            state=state,
            secrets_store=secrets,
        )
    except Exception as exc:
        return RedirectResponse(
            url=f"/accounts?err={_safe_err(exc, secrets)}",
            status_code=303,
        )
    return RedirectResponse(url=f"/accounts?msg=oauth_{plat}", status_code=303)
