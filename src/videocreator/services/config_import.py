"""Shared encrypted `.vcx` configuration bundle import helper pausing background workers."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from videocreator.config import load_settings
from videocreator.paths import AppPaths
from videocreator.transfer import import_config_bundle


async def import_bundle_pausing_worker(
    app: Any,
    paths: AppPaths,
    vcx_path: Path,
    password: str,
    *,
    as_server: bool,
) -> None:
    """Pauses `app.state.worker`, imports `vcx_path`, resumes on failure, and stops background services in `client` mode."""
    worker = getattr(app.state, "worker", None)
    was_paused = bool(worker.is_paused) if worker is not None else False
    if worker is not None and not was_paused:
        worker.pause()
        await worker.wait_until_idle(timeout_s=10.0)
    try:
        await asyncio.to_thread(
            import_config_bundle,
            paths,
            vcx_path,
            password,
            as_server=as_server,
            secrets_store=app.state.secrets,
        )
    except Exception:
        if worker is not None and not was_paused:
            worker.resume()
        raise
    new_role = load_settings(paths.config_file).role
    if new_role == "client":
        for svc_attr in ("scheduler", "tg_service", "worker"):
            svc = getattr(app.state, svc_attr, None)
            if svc is not None:
                stop_fn = getattr(svc, "stop", None)
                if callable(stop_fn):
                    res = stop_fn()
                    if asyncio.iscoroutine(res):
                        await res
