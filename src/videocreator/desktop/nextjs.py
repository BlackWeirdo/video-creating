"""Next.js standalone UI server subprocess lifecycle (removed in Phase R6)."""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from videocreator.auth import register_trusted_ui_origin, unregister_trusted_ui_origin
from videocreator.desktop import wait_for_health
from videocreator.paths import REPO_ROOT, find_node_runtime

_PROC_TRUSTED_ORIGINS: dict[int, list[str]] = {}


def verify_videocreator_ui(ui_base_url: str, timeout_s: float = 5.0) -> bool:
    """Verify the UI server proxies to Video Creator V2's `/api/v1/health` (never a foreign app)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    probe_url = f"{ui_base_url.rstrip('/')}/api/v1/health"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with opener.open(probe_url, timeout=1.5) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if payload.get("status") == "ok" and payload.get("api_version") == "v1":
                        return True
        except (OSError, ValueError, http.client.HTTPException):
            time.sleep(0.15)
    return False


def stop_nextjs_standalone(proc: subprocess.Popen[Any] | None) -> None:
    """Terminate the Next.js standalone UI subprocess cleanly."""
    if proc is not None:
        for origin in _PROC_TRUSTED_ORIGINS.pop(id(proc), []):
            unregister_trusted_ui_origin(origin)
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=3.0)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
            proc.wait(timeout=2.0)
        except (OSError, subprocess.SubprocessError):
            pass


def start_nextjs_standalone(
    ui_port: int,
    backend_url: str,
    boot_log_path: Path | None = None,
    *,
    host: str = "127.0.0.1",
    server_path: Path | None = None,
    timeout_s: float = 20.0,
    api_token: str | None = None,
) -> subprocess.Popen[Any] | None:
    """Launch the built Next.js standalone server and wait until it serves HTTP 200."""
    target_server = server_path or (REPO_ROOT / "web-next" / ".next" / "standalone" / "server.js")
    if not target_server.is_file():
        return None
    node_bin = find_node_runtime()
    if not node_bin:
        return None

    bind_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    probe_host = f"[{bind_host}]" if ":" in bind_host and not bind_host.startswith("[") else bind_host
    env = os.environ.copy()
    env["PORT"] = str(ui_port)
    env["HOSTNAME"] = bind_host
    env["VIDEOCREATOR_API_URL"] = backend_url
    env["NEXT_TELEMETRY_DISABLED"] = "1"
    if api_token:
        env["VIDEOCREATOR_API_TOKEN"] = api_token
    else:
        env.pop("VIDEOCREATOR_API_TOKEN", None)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    if boot_log_path is not None:
        boot_log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(boot_log_path, "a", encoding="utf-8") as log_file:
            proc = subprocess.Popen(
                [node_bin, str(target_server)],
                cwd=str(target_server.parent),
                env=env,
                stdout=log_file,
                stderr=log_file,
                creationflags=creationflags,
            )
    else:
        proc = subprocess.Popen(
            [node_bin, str(target_server)],
            cwd=str(target_server.parent),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )

    if not wait_for_health(f"http://{probe_host}:{ui_port}/", timeout_s=timeout_s, process=proc):
        stop_nextjs_standalone(proc)
        return None
    if proc.poll() is not None or not verify_videocreator_ui(f"http://{probe_host}:{ui_port}"):
        stop_nextjs_standalone(proc)
        return None
    registered = [register_trusted_ui_origin(f"http://{probe_host}:{ui_port}")]
    if bind_host == "127.0.0.1":
        registered.append(register_trusted_ui_origin(f"http://localhost:{ui_port}"))
    _PROC_TRUSTED_ORIGINS[id(proc)] = registered
    return proc


__all__ = [
    "start_nextjs_standalone",
    "stop_nextjs_standalone",
    "verify_videocreator_ui",
]
