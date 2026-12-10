"""Desktop pywebview window hosting, Win32 foreground activation, and Uvicorn lifecycle."""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import uvicorn

from videocreator.api.mounts import find_static_ui_dir
from videocreator.auth import (
    LAUNCH_PATH,
    get_trusted_ui_origins,
    mint_launch_code,
    register_trusted_ui_origin,
    unregister_trusted_ui_origin,
)
from videocreator.desktop import DESKTOP_SHUTDOWN_WAIT_S, wait_for_health
from videocreator.paths import get_paths


def notify_windows_error(message: str) -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.MessageBoxW(0, message, "Video Creator - Lỗi khởi động", 0x10)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


def focus_existing_desktop_window(title: str = "Video Creator V2") -> bool:
    """Restores and brings an existing Video Creator desktop window to the foreground on Windows."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
            user32.EnumWindows.restype = wintypes.BOOL
            matched: list[int] = []

            @WNDENUMPROC
            def _cb(h: int, _lp: int) -> bool:
                buf = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(h, buf, 256)
                if buf.value and title.lower() in buf.value.lower():
                    matched.append(int(h))
                    return False
                return True

            user32.EnumWindows(_cb, 0)
            hwnd = matched[0] if matched else 0
        if not hwnd:
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _show_window_or_browser(open_url: str, server_thread: threading.Thread) -> None:
    """Opens the pywebview window; without it, the default browser, then waits for the server thread."""
    try:
        import webview

        storage_dir = get_paths().data_dir / "webview_storage"
        storage_dir.mkdir(parents=True, exist_ok=True)

        if os.name == "nt":
            try:
                from webview.platforms import winforms as _wf

                _wf._sigint_received = False
            except Exception:
                pass

        win = webview.create_window(
            "Video Creator V2",
            open_url,
            width=1280,
            height=840,
            min_size=(960, 640),
        )

        def _on_shown() -> None:
            focus_existing_desktop_window("Video Creator V2")

        def _on_closed() -> None:
            # Workaround for pywebview WinForms bug where FormClosed self.Invoke(_shutdown)
            # fails on an already-disposed handle and leaves Application.Run() hanging forever.
            if os.name == "nt":
                try:
                    from webview.platforms import winforms as _wf

                    _wf._sigint_received = True
                except Exception:
                    pass

        win.events.shown += _on_shown
        win.events.closed += _on_closed
        webview.start(
            gui="edgechromium" if os.name == "nt" else None,
            private_mode=False,
            storage_path=str(storage_dir),
        )
    except Exception as exc:
        print(
            f"Warning: Could not open pywebview window ({exc}). Falling back to default browser.",
            file=sys.stderr,
        )
        webbrowser.open(open_url)
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass


def _stop_backend(app: Any, server: uvicorn.Server, thread: threading.Thread) -> None:
    """Signals the embedded Uvicorn server to exit and waits for lifespan teardown."""
    server.should_exit = True
    shutdown_complete = getattr(getattr(app, "state", None), "shutdown_complete", None)
    if shutdown_complete is not None:
        shutdown_complete.wait(timeout=DESKTOP_SHUTDOWN_WAIT_S)
    else:
        thread.join(timeout=5.0)


def run_desktop_window(
    app: Any,
    host: str,
    port: int,
    base_url: str,
    boot_log_path: Path,
    *,
    instance_info_path: Path | None = None,
) -> int:
    """Runs the FastAPI server (serving the exported static UI directly) and opens the desktop window."""
    server_cfg = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(server_cfg)
    thread = threading.Thread(target=server.run, daemon=True, name="uvicorn-thread")
    thread.start()

    if not wait_for_health(f"{base_url}/health", timeout_s=30.0, server_thread=thread):
        msg = f"Không khởi động được máy chủ nội bộ tại {base_url}.\nXem chi tiết tại: {boot_log_path}"
        print(f"Error: {msg}", file=sys.stderr)
        notify_windows_error(msg)
        return 1

    prior_origins = get_trusted_ui_origins()
    newly_registered = {
        register_trusted_ui_origin(f"http://127.0.0.1:{port}"),
        register_trusted_ui_origin(f"http://localhost:{port}"),
        register_trusted_ui_origin(base_url),
    } - prior_origins

    ui_dir = find_static_ui_dir()
    if ui_dir is None:
        display_url = f"{base_url}/ui-unavailable"
        open_url = display_url
        print(
            f"Warning: Static UI directory web-next/out unavailable; opening diagnostic page at {display_url} (see {boot_log_path}).",
            file=sys.stderr,
        )
    else:
        display_url = base_url
        if getattr(getattr(app, "state", None), "api_token", None):
            code = mint_launch_code(app)
            open_url = f"{base_url}{LAUNCH_PATH}?code={code}"
        else:
            open_url = base_url

    if instance_info_path is not None:
        try:
            instance_info_path.write_text(
                json.dumps(
                    {
                        "display_url": display_url,
                        "api_url": base_url,
                        "pid": os.getpid(),
                        "mode": "desktop",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    print(f"Video Creator V2 ready at {display_url}", flush=True)
    try:
        _show_window_or_browser(open_url, thread)
    finally:
        if instance_info_path is not None:
            instance_info_path.unlink(missing_ok=True)
        for origin in newly_registered:
            if origin:
                unregister_trusted_ui_origin(origin)
        _stop_backend(app, server, thread)
    return 0


__all__ = [
    "focus_existing_desktop_window",
    "notify_windows_error",
    "run_desktop_window",
]
