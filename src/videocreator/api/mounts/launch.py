"""Single-use desktop launch route exchanging a short-lived launch code for a session cookie."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from videocreator.auth import (
    LAUNCH_PATH,
    LAUNCH_SESSION_COOKIE,
    consume_launch_code,
)

router = APIRouter()

_EXPIRED_LAUNCH_HTML = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Video Creator V2 — Phiên mở app đã hết hạn</title>
  <style>
    body {
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      background: #0b0f19;
      color: #e2e8f0;
      display: flex;
      min-height: 100vh;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }
    .panel {
      max-width: 560px;
      width: 100%;
      background: #111827;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 28px;
      box-shadow: 0 20px 45px rgba(0, 0, 0, 0.45);
    }
    h1 { margin: 0 0 10px; font-size: 20px; color: #f8fafc; }
    p { margin: 0; line-height: 1.6; color: #cbd5e1; font-size: 14px; }
  </style>
</head>
<body>
  <main class="panel" role="alert">
    <h1>Phiên mở app đã hết hạn — hãy mở lại app</h1>
    <p>Mã khởi động chỉ dùng một lần trong vòng 60 giây để bảo vệ phiên làm việc cục bộ. Hãy đóng cửa sổ này và mở lại biểu tượng Video Creator V2.</p>
  </main>
</body>
</html>
"""


@router.get(LAUNCH_PATH)
def exchange_launch_code(
    request: Request,
    code: str = Query(default=""),
) -> Response:
    """Exchanges a valid single-use launch code for an HttpOnly SameSite=Strict session cookie."""
    api_token: str | None = getattr(request.app.state, "api_token", None)
    if consume_launch_code(request.app, code):
        resp = RedirectResponse(
            url="/",
            status_code=303,
            headers={"Cache-Control": "no-store"},
        )
        if api_token:
            resp.set_cookie(
                key=LAUNCH_SESSION_COOKIE,
                value=api_token,
                httponly=True,
                samesite="strict",
                path="/",
            )
        return resp
    return HTMLResponse(
        content=_EXPIRED_LAUNCH_HTML,
        status_code=403,
        headers={"Cache-Control": "no-store"},
    )
