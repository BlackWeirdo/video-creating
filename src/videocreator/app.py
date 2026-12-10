"""FastAPI application factory and lifespan management."""
from __future__ import annotations

import logging
import os
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from videocreator import __version__
from videocreator.api.mounts import (
    StaticUIApp,
    freecut_router,
    include_core_mounts_only,
    launch_router,
    static_ui_router,
    ui_fallback_router,
)
from videocreator.api.v1 import v1_router
from videocreator.auth import (
    NonLocalhostBasicAuthMiddleware,
    register_trusted_ui_origin,
)
from videocreator.config import load_settings
from videocreator.db import migrate
from videocreator.job_handlers import register_job_handlers
from videocreator.job_store import recover_interrupted_jobs
from videocreator.jobs import JobRegistry, JobWorker, default_registry
from videocreator.logging_setup import setup_logging
from videocreator.muse_gateway.store import recover_interrupted_muse_imports
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.assets.muse_hooks import (
    list_stale_asset_request_task_ids,
    reconcile_stale_asset_requests,
)
from videocreator.pipeline.assets.papercraft_hooks import (
    list_stale_papercraft_render_ids,
    reconcile_stale_papercraft_requests,
)
from videocreator.scheduler import AppScheduler
from videocreator.secrets_store import SecretsStore
from videocreator.studio.session import recover_stuck_studio_sessions
from videocreator.tg.bot_service import TelegramBotService

logger = logging.getLogger("videocreator.app")


def create_app(
    data_dir: Path | str | None = None,
    *,
    start_worker: bool = True,
    job_registry: JobRegistry = default_registry,
    bind_host: str | None = None,
    api_token: str | None = None,
) -> FastAPI:
    paths: AppPaths = get_paths(data_dir)
    migrate(paths.db_file)
    secrets = SecretsStore(paths.secrets_file)
    setup_logging(paths.log_file, secrets_store=secrets)
    initial_settings = load_settings(paths.config_file)  # writes config.toml with defaults on first run

    register_job_handlers(job_registry, paths)

    worker = JobWorker(
        paths.db_file,
        registry=job_registry,
        io_concurrency=initial_settings.worker.io_concurrency,
        compute_concurrency=initial_settings.worker.compute_concurrency,
    )
    tg_service = TelegramBotService(paths, secrets)
    scheduler = AppScheduler(paths)
    shutdown_complete = threading.Event()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        recover_interrupted_jobs(paths.db_file)
        recover_stuck_studio_sessions(paths.db_file)
        recovered_muse_imports = recover_interrupted_muse_imports(paths.db_file)
        if recovered_muse_imports:
            logger.warning(
                "Recovered %d interrupted Muse import task(s) back to submitted",
                recovered_muse_imports,
            )
        current_settings = load_settings(paths.config_file)
        logger.info(
            "Starting Video Creator v%s (role=%s, data_dir=%s)",
            __version__,
            current_settings.role,
            paths.data_dir,
        )
        tg_task = None
        sidecar_task = None
        trend_catchup_task = None
        reconcile_task = None
        if current_settings.role == "server" and start_worker:
            import asyncio

            stale_ids = list_stale_asset_request_task_ids(paths.db_file)
            stale_paper_ids = list_stale_papercraft_render_ids(paths.db_file)
            if (
                current_settings.muse_gateway.enabled
                and current_settings.muse_gateway.mode == "local_sidecar"
                and current_settings.muse_gateway.sidecar.auto_start
            ):
                from videocreator.muse_gateway.errors import MuseGatewayError
                from videocreator.muse_gateway.sidecar import ensure_muse_sidecar_running

                async def _start_sidecar_bg() -> None:
                    try:
                        await asyncio.to_thread(ensure_muse_sidecar_running, paths)
                    except (MuseGatewayError, OSError) as exc:
                        logger.warning("Muse Gateway auto-start skipped: %s", exc)

                sidecar_task = asyncio.create_task(_start_sidecar_bg(), name="muse-sidecar-autostart")

            worker.start()
            scheduler.start()
            if stale_ids or stale_paper_ids:
                async def _reconcile_stale_assets_bg() -> None:
                    if stale_ids:
                        done = await asyncio.to_thread(
                            reconcile_stale_asset_requests, paths, stale_ids
                        )
                        logger.info(
                            "Reconciled %d stale Muse asset request task(s) on startup",
                            done,
                        )
                    if stale_paper_ids:
                        done_paper = await asyncio.to_thread(
                            reconcile_stale_papercraft_requests, paths, stale_paper_ids
                        )
                        logger.info(
                            "Reconciled %d stale papercraft asset request render(s) on startup",
                            done_paper,
                        )

                reconcile_task = asyncio.create_task(
                    _reconcile_stale_assets_bg(),
                    name="muse-asset-reconcile",
                )
            trend_catchup_task = asyncio.create_task(
                scheduler.run_startup_trend_catchup(), name="trend-startup-catchup"
            )
            tg_task = asyncio.create_task(tg_service.start())
        try:
            yield
        finally:
            try:
                if reconcile_task is not None and not reconcile_task.done():
                    reconcile_task.cancel()
                    try:
                        await reconcile_task
                    except BaseException:
                        pass
                if trend_catchup_task is not None and not trend_catchup_task.done():
                    trend_catchup_task.cancel()
                    try:
                        await trend_catchup_task
                    except BaseException:
                        pass
                if sidecar_task is not None and not sidecar_task.done():
                    sidecar_task.cancel()
                    try:
                        await sidecar_task
                    except BaseException:
                        pass
                if tg_task is not None and not tg_task.done():
                    tg_task.cancel()
                    try:
                        await tg_task
                    except BaseException:
                        pass
                scheduler.stop()
                await tg_service.stop()
                await worker.stop()
                from videocreator.muse_gateway.sidecar import stop_muse_sidecar

                stop_muse_sidecar(paths, only_if_owned=True)
                logger.info("Stopped Video Creator")
            finally:
                shutdown_complete.set()

    app = FastAPI(
        title="Video Creator",
        version=__version__,
        lifespan=lifespan,
    )
    eff_token = (
        api_token
        if api_token is not None
        else (os.environ.get("VIDEOCREATOR_API_TOKEN") or "").strip() or None
    )
    register_trusted_ui_origin(f"http://127.0.0.1:{initial_settings.port}")
    register_trusted_ui_origin(f"http://localhost:{initial_settings.port}")
    app.state.paths = paths
    app.state.secrets = secrets
    app.state.worker = worker
    app.state.scheduler = scheduler
    app.state.tg_service = tg_service
    app.state.api_token = eff_token
    app.state.shutdown_complete = shutdown_complete
    app.add_middleware(
        NonLocalhostBasicAuthMiddleware,
        config_file=paths.config_file,
        secrets_store=secrets,
        bind_host=bind_host,
        api_token=eff_token,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=initial_settings.web_ui.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    include_core_mounts_only(app)
    app.include_router(v1_router)
    app.include_router(freecut_router)
    app.include_router(ui_fallback_router)
    app.include_router(launch_router)
    app.include_router(static_ui_router)
    app.mount("/", StaticUIApp(), name="static_ui")

    return app
