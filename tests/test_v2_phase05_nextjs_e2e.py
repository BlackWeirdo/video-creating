"""End-to-end tests for exported Next.js 15 static Studio UI served directly by FastAPI (Phase R6)."""
from __future__ import annotations

import json
import re
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from videocreator.app import create_app
from videocreator.auth import (
     mint_launch_code,
    register_trusted_ui_origin,
    unregister_trusted_ui_origin,
)
from videocreator.db import query_one
from videocreator.desktop import wait_for_health
from videocreator.desktop.cli import parse_args
from videocreator.paths import (
    APP_NAME,
    REPO_ROOT,
    find_node_runtime,
    get_paths,
    is_port_available,
    pick_available_port,
)

pytestmark = [pytest.mark.local, pytest.mark.slow]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_request(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    follow_redirects: bool = True,
) -> tuple[int, dict[str, str], bytes]:
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):  # type: ignore[no-untyped-def]
            return None

    handlers: list[urllib.request.BaseHandler] = [urllib.request.ProxyHandler({})]
    if not follow_redirects:
        handlers.append(_NoRedirect())
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with opener.open(req, timeout=15.0) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in exc.headers.items()}
        return int(exc.code), hdrs, exc.read()


def test_cli_flags_and_node_runtime() -> None:
    default_args = parse_args([])
    assert default_args.headless is False
    assert not hasattr(default_args, "ui_port")
    assert APP_NAME == "VideoCreatorV2"

    args = parse_args(["--headless", "--port", "8799"])
    assert args.headless is True
    assert args.port == 8799

    node_bin = find_node_runtime()
    assert node_bin is not None
    assert Path(node_bin).is_file()

    # Occupied listener port must be detected and skipped by pick_available_port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        busy_port = int(occupied.getsockname()[1])
        assert is_port_available("127.0.0.1", busy_port) is False
        chosen = pick_available_port("127.0.0.1", busy_port)
        assert chosen != busy_port
        assert is_port_available("127.0.0.1", chosen) is True


def test_nextjs_static_routes_and_same_origin_api_e2e(tmp_path: Path) -> None:
    static_index = REPO_ROOT / "web-next" / "out" / "index.html"
    assert static_index.is_file(), f"Missing exported static UI at {static_index}"

    paths = get_paths(tmp_path / "data")
    api_port = _free_port()
    assert api_port != 8765
    ui_base = f"http://127.0.0.1:{api_port}"
    token = "vc-phase05-static-e2e-token"

    app = create_app(paths.data_dir, bind_host="127.0.0.1", api_token=token)
    registered = register_trusted_ui_origin(ui_base)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=api_port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True, name="e2e-uvicorn")
    thread.start()
    try:
        assert wait_for_health(f"{ui_base}/health", timeout_s=20.0, server_thread=thread)

        code = mint_launch_code(app)
        st_launch, launch_hdrs, _ = _http_request(
            f"{ui_base}/__launch?code={code}",
            follow_redirects=False,
        )
        assert st_launch == 303
        cookie_pair = launch_hdrs["set-cookie"].split(";", 1)[0].strip()
        auth_headers = {"Cookie": cookie_pair}

        # Legacy /videos/1 redirects 303 to /videos/view?id=1
        st_legacy, legacy_hdrs, _ = _http_request(
            f"{ui_base}/videos/1",
            headers=auth_headers,
            follow_redirects=False,
        )
        assert st_legacy == 303
        assert legacy_hdrs.get("location") == "/videos/view?id=1"

        routes = [
            "/",
            "/trends",
            "/products",
            "/footage",
            "/videos",
            "/videos/view?id=1",
            "/campaigns",
            "/campaigns/view?id=1",
            "/video-style",
            "/approval",
            "/studio",
            "/settings",
        ]
        home_html = ""
        for route in routes:
            status, _, raw = _http_request(f"{ui_base}{route}", headers=auth_headers)
            assert status == 200, f"Unexpected status {status} on static UI route {route}"
            text = raw.decode("utf-8", errors="replace")
            assert len(text) > 200
            if route == "/":
                home_html = text

        static_match = re.search(r'"(/_next/static/[^"]+\.(?:js|css))"', home_html)
        assert static_match is not None, "No /_next/static asset found in rendered HTML"
        asset_status, _, asset_bytes = _http_request(
            f"{ui_base}{static_match.group(1)}",
            headers=auth_headers,
        )
        assert asset_status == 200
        assert len(asset_bytes) > 50

        h_status, _, h_raw = _http_request(f"{ui_base}/api/v1/health")
        assert h_status == 200
        health_payload = json.loads(h_raw.decode("utf-8"))
        assert health_payload["status"] == "ok"
        assert health_payload["api_version"] == "v1"

        create_payload = json.dumps(
            {
                "name": "Studio Static E2E",
                "niche": "jewelry",
                "content_policy": "hybrid_remix",
                "approval_mode": "bulk",
                "default_aspect_ratio": "16:9",
            }
        ).encode("utf-8")
        c_status, _, c_raw = _http_request(
            f"{ui_base}/api/v1/workspaces",
            method="POST",
            body=create_payload,
            headers={
                **auth_headers,
                "Content-Type": "application/json",
                "Origin": ui_base,
            },
        )
        assert c_status == 201
        created = json.loads(c_raw.decode("utf-8"))["workspace"]
        assert created["name"] == "Studio Static E2E"
        assert created["content_policy"] == "hybrid_remix"

        list_status, _, list_raw = _http_request(
            f"{ui_base}/api/v1/workspaces",
            headers=auth_headers,
        )
        assert list_status == 200
        ws_list = json.loads(list_raw.decode("utf-8"))["workspaces"]
        assert any(int(w["id"]) == int(created["id"]) for w in ws_list)

        db_row = query_one(
            paths.db_file,
            "SELECT id, name, content_policy FROM workspaces WHERE id = ?",
            (created["id"],),
        )
        assert db_row is not None
        assert db_row["name"] == "Studio Static E2E"

        probe_file = paths.media_dir / "probe.txt"
        probe_file.parent.mkdir(parents=True, exist_ok=True)
        probe_file.write_text("hello-v2-files-static", encoding="utf-8")
        f_status, _, f_raw = _http_request(
            f"{ui_base}/files/probe.txt",
            headers=auth_headers,
        )
        assert f_status == 200
        assert f_raw.decode("utf-8") == "hello-v2-files-static"
    finally:
        unregister_trusted_ui_origin(registered)
        server.should_exit = True
        thread.join(timeout=5.0)
