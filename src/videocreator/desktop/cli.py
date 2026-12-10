"""CLI argument parsing and desktop / headless launch entry point."""
from __future__ import annotations

import argparse
import json
import os
import secrets as _secrets
import sys
import webbrowser
from pathlib import Path

import uvicorn

from videocreator.app import create_app
from videocreator.config import load_settings
from videocreator.desktop import wait_for_health
from videocreator.desktop.children import (
    kill_children_with_this_process,
    reclaim_zombie_desktop_instance,
)
from videocreator.desktop.nextjs import verify_videocreator_ui
from videocreator.desktop.single_instance import SingleInstanceLock
from videocreator.desktop.window import (
    focus_existing_desktop_window,
    notify_windows_error,
    run_desktop_window,
)
from videocreator.paths import get_paths, is_port_available, pick_available_port
from videocreator.secrets_store import SecretsStore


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


def _handle_existing_instance(
    args: argparse.Namespace,
    instance_info_path: Path,
    lock: SingleInstanceLock,
    *,
    url_host: str,
    port: int,
) -> bool:
    """Focuses or opens an already-running instance. Returns False only when a zombie was reclaimed."""
    if not args.headless and focus_existing_desktop_window("Video Creator V2"):
        print("Video Creator V2 desktop window is already open; focused existing window.")
        return True
    if not args.headless and reclaim_zombie_desktop_instance(instance_info_path, lock):
        print("Recovered stuck background instance; launching fresh desktop window...")
        return False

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
        open_url = cand_ui if verify_videocreator_ui(cand_ui, timeout_s=1.5) else fallback_url
    print(f"Video Creator V2 is already running. Opening {open_url} ...")
    if not args.headless:
        webbrowser.open(open_url)
    return True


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
        if _handle_existing_instance(
            args, instance_info_path, lock, url_host=url_host, port=port
        ):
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
        kill_children_with_this_process()
        app = create_app(paths.data_dir, bind_host=host, api_token=per_launch_token)
        if args.headless:
            uvicorn.run(app, host=host, port=port, log_level="info")
            return 0

        return run_desktop_window(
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
            notify_windows_error(f"Lỗi khởi động Video Creator: {exc}\nLog: {boot_log_path}")
        raise
    finally:
        lock.release()


__all__ = ["main", "parse_args"]
