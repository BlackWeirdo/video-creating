"""Desktop pywebview window hosting, Win32 foreground activation, and Uvicorn lifecycle."""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import uvicorn

from videocreator.desktop import DESKTOP_SHUTDOWN_WAIT_S, wait_for_health
from videocreator.desktop.nextjs import start_nextjs_standalone, stop_nextjs_standalone
from videocreator.paths import get_paths, pick_available_port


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


def _show_window_or_browser(base_url: str, server_thread: threading.Thread) -> None:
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
            base_url,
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
        webbrowser.open(base_url)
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
    ui_port: int = 3200,
    classic_ui: bool = False,
    local_host: str = "127.0.0.1",
    url_host: str = "127.0.0.1",
    instance_info_path: Path | None = None,
    api_token: str | None = None,
) -> int:
    """Runs the FastAPI backend + Next.js standalone UI and opens the desktop window."""
    server_cfg = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(server_cfg)
    thread = threading.Thread(target=server.run, daemon=True, name="uvicorn-thread")
    thread.start()

    if not wait_for_health(f"{base_url}/health", timeout_s=30.0, server_thread=thread):
        msg = f"Không khởi động được máy chủ nội bộ tại {base_url}.\nXem chi tiết tại: {boot_log_path}"
        print(f"Error: {msg}", file=sys.stderr)
        notify_windows_error(msg)
        return 1

    ui_proc: subprocess.Popen[Any] | None = None
    display_url = base_url
    if classic_ui:
        print(
            "DeprecationWarning: --classic-ui is deprecated and will be removed in a future release.",
            file=sys.stderr,
        )
    else:
        chosen_ui_port = pick_available_port(local_host, ui_port, exclude_ports={port})
        if chosen_ui_port != ui_port:
            print(
                f"Notice: UI port {ui_port} is in use; starting Video Creator V2 Studio UI on port {chosen_ui_port}.",
                file=sys.stderr,
            )
        ui_proc = start_nextjs_standalone(
            chosen_ui_port,
            base_url,
            boot_log_path=boot_log_path,
            host=local_host,
            api_token=api_token,
        )
        if ui_proc is not None:
            display_url = f"http://{url_host}:{chosen_ui_port}"
        else:
            display_url = f"{base_url}/ui-unavailable"
            print(
                f"Warning: Next.js standalone UI unavailable; opening diagnostic page at {display_url} (see {boot_log_path}).",
                file=sys.stderr,
            )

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

    print(f"Video Creator V2 ready at {display_url} (API: {base_url})", flush=True)
    try:
        _show_window_or_browser(display_url, thread)
    finally:
        if instance_info_path is not None:
            instance_info_path.unlink(missing_ok=True)
        stop_nextjs_standalone(ui_proc)
        _stop_backend(app, server, thread)
    return 0


__all__ = [
    "focus_existing_desktop_window",
    "notify_windows_error",
    "run_desktop_window",
]
