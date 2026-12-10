"""Essential non-UI mounts shared by V2 Next.js Studio UI (`/files`, `/freecut`, `/oauth`, `/ui-unavailable`)."""
from __future__ import annotations

from fastapi import FastAPI

from videocreator.api.mounts.config_bundle import (
    MAX_IMPORT_VCX_BYTES,
    router as config_bundle_router,
)
from videocreator.api.mounts.freecut_bridge import (
    HeartbeatBody,
    router as freecut_router,
)
from videocreator.api.mounts.health import router as health_router
from videocreator.api.mounts.launch import router as launch_router
from videocreator.api.mounts.media import router as media_router
from videocreator.api.mounts.oauth import router as oauth_router
from videocreator.api.mounts.static_ui import (
    StaticUIApp,
    find_static_ui_dir,
    router as static_ui_router,
)
from videocreator.api.mounts.ui_fallback import router as ui_fallback_router


def include_core_mounts_only(app: FastAPI) -> None:
    """Register root mounts (`health`, `config_bundle`, `media`, `oauth`) in snapshot order."""
    app.include_router(health_router)
    app.include_router(config_bundle_router)
    app.include_router(media_router)
    app.include_router(oauth_router)


__all__ = [
    "HeartbeatBody",
    "MAX_IMPORT_VCX_BYTES",
    "StaticUIApp",
    "config_bundle_router",
    "find_static_ui_dir",
    "freecut_router",
    "health_router",
    "include_core_mounts_only",
    "launch_router",
    "media_router",
    "oauth_router",
    "static_ui_router",
    "ui_fallback_router",
]
