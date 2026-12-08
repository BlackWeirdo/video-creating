"""CLI entry point for Video Creator (desktop pywebview window or headless server)."""
from __future__ import annotations

import argparse
import ctypes
import http.client
import json
import os
import secrets as _secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

import uvicorn

from videocreator.app import create_app
from videocreator.auth import register_trusted_ui_origin, unregister_trusted_ui_origin
from videocreator.config import load_settings
from videocreator.paths import (
    REPO_ROOT,
    find_node_runtime,
    get_paths,
    is_port_available,
    pick_available_port,
)
from videocreator.secrets_store import SecretsStore

ERROR_ALREADY_EXISTS = 183
DESKTOP_SHUTDOWN_WAIT_S = 20.0
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_WINDOWS_JOB_HANDLE: Any = None


def _kill_children_with_this_process() -> None:
    """Binds this process to a Windows Job Object with KILL_ON_JOB_CLOSE so child processes end with it."""
    global _WINDOWS_JOB_HANDLE
    if os.name != "nt" or _WINDOWS_JOB_HANDLE is not None:
        return
    try:
        from ctypes import wintypes

        class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", _IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: CreateJobObjectW failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: SetInformationJobObject failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: AssignProcessToJobObject failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        _WINDOWS_JOB_HANDLE = job
    except Exception as exc:
        print(
            f"Warning: Could not attach Windows Job Object ({exc}); child processes may outlive exit.",
            file=sys.stderr,
        )


class SingleInstanceLock:
    """Ensures only one Video Creator instance runs per data directory (FR-OPS-08)."""

    def __init__(self, lock_file: Path, mutex_name: str | None = None) -> None:
        import hashlib

        self.lock_file = lock_file
        if mutex_name is None:
            digest = hashlib.sha256(str(lock_file.resolve()).lower().encode("utf-8")).hexdigest()[:16]
            self.mutex_name = f"Local\\VideoCreatorAppMutex_{digest}"
        else:
            self.mutex_name = mutex_name
        self._mutex_handle: int | None = None
        self._fd: int | None = None

    def acquire(self) -> bool:
        if os.name == "nt":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_bool
            handle = kernel32.CreateMutexW(None, False, self.mutex_name)
            if not handle:
                return False
            last_err = ctypes.get_last_error()  # type: ignore[attr-defined]
            if last_err == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(ctypes.c_void_p(handle))
                return False
            self._mutex_handle = int(handle)
            return True

        import fcntl

        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.lock_file), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if os.name == "nt" and self._mutex_handle is not None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_bool
            kernel32.CloseHandle(ctypes.c_void_p(self._mutex_handle))
            self._mutex_handle = None
        elif self._fd is not None:
            try:
                import fcntl

                fcntl.flock(self._fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(self._fd)
            self._fd = None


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


# `find_node_runtime`, `is_port_available`, and `pick_available_port` live in `videocreator.paths`.


def _verify_videocreator_ui(ui_base_url: str, timeout_s: float = 5.0) -> bool:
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


_PROC_TRUSTED_ORIGINS: dict[int, list[str]] = {}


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
    if proc.poll() is not None or not _verify_videocreator_ui(f"http://{probe_host}:{ui_port}"):
        stop_nextjs_standalone(proc)
        return None
    registered = [register_trusted_ui_origin(f"http://{probe_host}:{ui_port}")]
    if bind_host == "127.0.0.1":
        registered.append(register_trusted_ui_origin(f"http://localhost:{ui_port}"))
    _PROC_TRUSTED_ORIGINS[id(proc)] = registered
    return proc


def _notify_windows_error(message: str) -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.MessageBoxW(0, message, "Video Creator - Lỗi khởi động", 0x10)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Video Creator")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run FastAPI server without opening a desktop window",
    )
    parser.add_argument(
        "--host",
        type=str,
        default=None,
        help="Override bind host from config.toml",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Override bind port from config.toml",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Override data directory (or set VIDEOCREATOR_DATA)",
    )
    parser.add_argument(
        "--ui-port",
        type=int,
        default=3200,
        help="Port for the Next.js standalone Studio UI (default: 3200)",
    )
    parser.add_argument(
        "--classic-ui",
        action="store_true",
        help="Open the classic Jinja2/HTMX UI instead of Next.js Studio UI",
    )
    return parser.parse_args(argv)


def _focus_existing_desktop_window(title: str = "Video Creator V2") -> bool:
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


def _pid_runs_this_python(pid: int) -> bool:
    """True only if `pid` is a python(w).exe from the same interpreter folder as this process."""
    if os.name != "nt" or pid <= 0:
        return False
    try:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return False
            image = Path(buf.value)
        finally:
            kernel32.CloseHandle(handle)
        # A venv's Scripts\python.exe is a launcher; the process that runs is the base interpreter.
        own_dirs = {
            Path(exe).resolve().parent
            for exe in (sys.executable, getattr(sys, "_base_executable", None))
            if exe
        }
        return (
            image.name.lower() in ("python.exe", "pythonw.exe")
            and image.resolve().parent in own_dirs
        )
    except Exception:
        return False


def _reclaim_zombie_desktop_instance(
    instance_info_path: Path, lock: SingleInstanceLock
) -> bool:
    """If a previous desktop `pythonw.exe` lost its window (pywebview WinForms close hang)
    but still holds the mutex, terminate it and acquire the lock for a fresh desktop window."""
    if os.name != "nt" or not instance_info_path.is_file():
        return False
    try:
        saved = json.loads(instance_info_path.read_text(encoding="utf-8"))
        if str(saved.get("mode") or "desktop") != "desktop":
            return False
        old_pid = int(saved.get("pid") or 0)
    except (OSError, ValueError, TypeError):
        return False
    # A stale file may name a PID that now belongs to an unrelated program; never kill that.
    if old_pid <= 0 or old_pid == os.getpid() or not _pid_runs_this_python(old_pid):
        return False
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["taskkill", "/PID", str(old_pid), "/T", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
        check=False,
    )
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if lock.acquire():
            instance_info_path.unlink(missing_ok=True)
            return True
        time.sleep(0.15)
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
            _focus_existing_desktop_window("Video Creator V2")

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


def _run_desktop_window(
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
        _notify_windows_error(msg)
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


def main(argv: list[str] | None = None) -> int:
    windowless = sys.stdout is None or sys.stderr is None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    args = parse_args(argv)
    paths = get_paths(args.data_dir)
    boot_log_path = paths.logs_dir / "desktop_boot.log"
    if windowless:
        boot_log = open(boot_log_path, "a", encoding="utf-8", buffering=1)
        sys.stdout = boot_log
        sys.stderr = boot_log
    settings = load_settings(paths.config_file)

    host = (args.host or settings.host).strip()
    port = args.port or settings.port
    local_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url_host = f"[{local_host}]" if ":" in local_host and not local_host.startswith("[") else local_host

    if host.lower() not in ("127.0.0.1", "localhost", "::1"):
        secrets = SecretsStore(paths.secrets_file)
        if not secrets.has("UI_PASSWORD"):
            print(
                "Error: Binding outside 127.0.0.1 requires UI_PASSWORD to be set in Secrets Store (NFR-SEC-02).",
                file=sys.stderr,
            )
            return 2

    instance_info_path = paths.data_dir / "instance_url.json"
    lock = SingleInstanceLock(paths.lock_file)
    if not lock.acquire():
        if not args.headless and _focus_existing_desktop_window("Video Creator V2"):
            print("Video Creator V2 desktop window is already open; focused existing window.")
            return 0
        if not args.headless and _reclaim_zombie_desktop_instance(instance_info_path, lock):
            print("Recovered stuck background instance; launching fresh desktop window...")
        else:
            open_url = ""
            if instance_info_path.is_file():
                try:
                    saved = json.loads(instance_info_path.read_text(encoding="utf-8"))
                    cand_api = str(saved.get("api_url") or "")
                    cand_ui = str(saved.get("display_url") or "")
                    if cand_ui and cand_api and wait_for_health(f"{cand_api}/health", timeout_s=2.0):
                        open_url = cand_ui
                except (OSError, ValueError, TypeError):
                    open_url = ""
            if not open_url:
                cand_ui = f"http://{url_host}:{args.ui_port}"
                fallback_url = (
                    f"http://{url_host}:{port}"
                    if args.classic_ui
                    else f"http://{url_host}:{port}/ui-unavailable"
                )
                open_url = cand_ui if _verify_videocreator_ui(cand_ui, timeout_s=1.5) else fallback_url
            print(f"Video Creator V2 is already running. Opening {open_url} ...")
            if not args.headless:
                webbrowser.open(open_url)
            return 0

    if args.port is None and not is_port_available(local_host, port):
        alt_port = pick_available_port(local_host, port)
        print(
            f"Notice: Backend port {port} is in use; starting Video Creator V2 API on port {alt_port}.",
            file=sys.stderr,
        )
        port = alt_port
    base_url = f"http://{url_host}:{port}"

    try:
        per_launch_token: str | None = None
        if (
            not args.headless
            and not args.classic_ui
            and host.lower() in ("127.0.0.1", "localhost", "::1")
        ):
            per_launch_token = _secrets.token_urlsafe(32)
        _kill_children_with_this_process()
        app = create_app(paths.data_dir, bind_host=host, api_token=per_launch_token)
        if args.headless:
            uvicorn.run(app, host=host, port=port, log_level="info")
            return 0

        return _run_desktop_window(
            app,
            host,
            port,
            base_url,
            boot_log_path,
            ui_port=args.ui_port,
            classic_ui=args.classic_ui,
            local_host=local_host,
            url_host=url_host,
            instance_info_path=instance_info_path,
            api_token=per_launch_token,
        )
    except Exception as exc:
        import traceback

        traceback.print_exc()
        if windowless and not args.headless:
            _notify_windows_error(f"Lỗi khởi động Video Creator: {exc}\nLog: {boot_log_path}")
        raise
    finally:
        lock.release()


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
