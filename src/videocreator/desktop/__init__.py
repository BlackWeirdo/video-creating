"""Desktop launcher package: shared constants and HTTP health polling."""
from __future__ import annotations

import http.client
import subprocess
import threading
import time
import urllib.request
from typing import Any

ERROR_ALREADY_EXISTS = 183
DESKTOP_SHUTDOWN_WAIT_S = 20.0
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000


def wait_for_health(
    url: str,
    timeout_s: float = 30.0,
    server_thread: threading.Thread | None = None,
    process: subprocess.Popen[Any] | None = None,
) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if server_thread is not None and not server_thread.is_alive():
            return False
        if process is not None and process.poll() is not None:
            return False
        try:
            with opener.open(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except (OSError, ValueError, http.client.HTTPException):
            time.sleep(0.15)
    return False


__all__ = [
    "DESKTOP_SHUTDOWN_WAIT_S",
    "ERROR_ALREADY_EXISTS",
    "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE",
    "wait_for_health",
]
