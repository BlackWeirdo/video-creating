"""Direct FastAPI static UI serving for exported Next.js (`web-next/out`) and legacy URL redirects."""
from __future__ import annotations

import mimetypes
import os
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from videocreator.editor_bridge import find_freecut_dist_dir
from videocreator.paths import REPO_ROOT
from videocreator.safe_paths import UnsafePathError, resolve_within

router = APIRouter()

_FREECUT_SPA_PREFIXES: tuple[str, ...] = ("projects", "changelog", "docs")


def find_static_ui_dir() -> Path | None:
    """Locates the exported Next.js static directory (`VIDEOCREATOR_UI_DIR` or `{app}/web-next/out`)."""
    env_override = (os.environ.get("VIDEOCREATOR_UI_DIR") or "").strip()
    if env_override:
        cand = Path(env_override).expanduser()
        return cand.resolve() if (cand / "index.html").is_file() else None
    default_dir = REPO_ROOT / "web-next" / "out"
    return default_dir if (default_dir / "index.html").is_file() else None


@router.get("/videos/{video_id:int}")
def redirect_legacy_video_detail(video_id: int) -> RedirectResponse:
    """Redirects legacy `/videos/{id}` links (e.g. from Telegram notifications) to `/videos/view?id={id}`."""
    return RedirectResponse(url=f"/videos/view?id={video_id}", status_code=303)


def _file_response(target: Path, *, status_code: int = 200, immutable: bool = False) -> Response:
    if status_code != 200:
        body = target.read_bytes()
        media_type, _ = mimetypes.guess_type(str(target))
        return Response(
            content=body,
            status_code=status_code,
            media_type=media_type or "text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )
    media_type, _ = mimetypes.guess_type(str(target))
    cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
    return FileResponse(
        path=str(target),
        media_type=media_type or "application/octet-stream",
        headers={"Cache-Control": cache},
    )


def _resolve_nextjs_export_file(ui_dir: Path, rel_path: str) -> Path | None:
    if not rel_path:
        idx = ui_dir / "index.html"
        return idx if idx.is_file() else None
    try:
        exact = resolve_within(ui_dir, rel_path)
    except UnsafePathError:
        return None
    if exact.is_file():
        return exact
    html_cand = exact.with_suffix(".html") if not exact.suffix else None
    if html_cand is not None:
        try:
            resolved_html = resolve_within(ui_dir, str(html_cand.relative_to(ui_dir)))
            if resolved_html.is_file():
                return resolved_html
        except (UnsafePathError, ValueError):
            pass
    dir_idx = exact / "index.html"
    if dir_idx.is_file():
        return dir_idx
    return None


def _resolve_freecut_fallback(rel_path: str) -> Path | None:
    first_seg = rel_path.split("/", 1)[0] if rel_path else ""
    is_freecut_spa = first_seg in _FREECUT_SPA_PREFIXES or (
        first_seg == "editor" and "/" in rel_path
    )
    is_freecut_root_asset = rel_path in ("manifest.webmanifest", "favicon.svg")
    if not (is_freecut_spa or is_freecut_root_asset):
        return None
    dist_dir = find_freecut_dist_dir()
    if dist_dir is None:
        return None
    try:
        cand = resolve_within(dist_dir, rel_path)
        if cand.is_file():
            return cand
    except UnsafePathError:
        return None
    if is_freecut_spa and (dist_dir / "index.html").is_file():
        return dist_dir / "index.html"
    return None


class StaticUIApp:
    """ASGI mount serving exported `web-next/out` pages/assets and embedded FreeCut SPA routes."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            resp: ASGIApp = PlainTextResponse("Not Found", status_code=404)
            await resp(scope, receive, send)
            return

        method = str(scope.get("method") or "GET").upper()
        if method not in ("GET", "HEAD"):
            resp = PlainTextResponse("Method Not Allowed", status_code=405)
            await resp(scope, receive, send)
            return

        raw_path = str(scope.get("path") or "/")
        if "\x00" in raw_path or ".." in raw_path.split("/"):
            resp = PlainTextResponse("Forbidden", status_code=403)
            await resp(scope, receive, send)
            return

        rel = raw_path.strip("/")
        if rel.startswith("campaigns/"):
            rest = rel.split("/", 1)[1]
            if rest.isdigit():
                resp = RedirectResponse(url=f"/campaigns/view?id={rest}", status_code=303)
                await resp(scope, receive, send)
                return

        ui_dir = find_static_ui_dir()
        if ui_dir is not None:
            matched = _resolve_nextjs_export_file(ui_dir, rel)
            if matched is not None:
                resp = _file_response(matched, immutable=rel.startswith("_next/static/"))
                await resp(scope, receive, send)
                return

        freecut_file = _resolve_freecut_fallback(rel)
        if freecut_file is not None:
            resp = _file_response(freecut_file)
            await resp(scope, receive, send)
            return

        if ui_dir is None and rel == "":
            resp = RedirectResponse(url="/ui-unavailable", status_code=307)
            await resp(scope, receive, send)
            return

        if ui_dir is not None and (ui_dir / "404.html").is_file():
            resp = _file_response(ui_dir / "404.html", status_code=404)
            await resp(scope, receive, send)
            return

        resp = PlainTextResponse("Not Found", status_code=404)
        await resp(scope, receive, send)


__all__ = ["StaticUIApp", "find_static_ui_dir", "router"]
