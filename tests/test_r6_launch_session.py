"""Phase R6 launch-code session cookie and security boundary tests (HANDOFF §5 A1-A7)."""
from __future__ import annotations

import base64
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from support.db import make_paths
from videocreator.app import create_app
from videocreator.auth import (
    LAUNCH_SESSION_COOKIE,
    get_trusted_ui_origins,
    mint_launch_code,
)
from videocreator.desktop import wait_for_health
from videocreator.job_store import is_queue_paused
from videocreator.logging_setup import redact_text
from videocreator.secrets_store import SecretsStore

pytestmark = pytest.mark.local


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _raw_http(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):  # type: ignore[no-untyped-def]
            return None

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirect(),
    )
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with opener.open(req, timeout=15.0) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in exc.headers.items()}
        return int(exc.code), hdrs, exc.read()


def test_1_valid_launch_code_sets_strict_httponly_session_cookie_and_authenticates_api(
    tmp_path: Path,
) -> None:
    """Scenario 1: Valid launch code returns 303 to `/` with HttpOnly; SameSite=Strict session cookie (no Max-Age);
    API calls with cookie return 200, without cookie and without header return 401 (over real HTTP server)."""
    paths = make_paths(tmp_path / "data")
    port = _free_port()
    token = "vc-launch-token-r6-scenario-1"
    app = create_app(paths.data_dir, start_worker=False, bind_host="127.0.0.1", api_token=token)
    code = mint_launch_code(app)
    assert len(code) >= 32
    assert code not in redact_text(f"GET http://127.0.0.1:{port}/__launch?code={code}")

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        assert wait_for_health(f"{base}/health", timeout_s=15.0, server_thread=thread)

        # Without cookie and without x-vc-token -> 401 on API and root UI
        st_no_auth, _, _ = _raw_http(f"{base}/api/v1/workspaces")
        assert st_no_auth == 401
        st_root_unauth, _, _ = _raw_http(f"{base}/")
        assert st_root_unauth == 401

        # Exchange one-time launch code -> 303 to `/` + session cookie
        st_launch, hdrs_launch, _ = _raw_http(f"{base}/__launch?code={code}")
        assert st_launch == 303
        assert hdrs_launch.get("location") == "/"
        set_cookie = hdrs_launch.get("set-cookie", "")
        set_cookie_lower = set_cookie.lower()
        assert f"{LAUNCH_SESSION_COOKIE}={token}" in set_cookie
        assert "httponly" in set_cookie_lower
        assert "samesite=strict" in set_cookie_lower
        assert "path=/" in set_cookie_lower
        assert "max-age" not in set_cookie_lower
        assert "expires=" not in set_cookie_lower

        cookie_pair = set_cookie.split(";", 1)[0].strip()
        st_with_cookie, _, body_ws = _raw_http(
            f"{base}/api/v1/workspaces",
            headers={"Cookie": cookie_pair},
        )
        assert st_with_cookie == 200
        assert b"workspaces" in body_ws
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_2_reused_or_expired_launch_code_returns_403_vietnamese_page(tmp_path: Path) -> None:
    """Scenario 2: Reusing a consumed launch code returns 403; a code older than 60s (via injected clock) also returns 403."""
    paths = make_paths(tmp_path / "data")
    app = create_app(
        paths.data_dir,
        start_worker=False,
        bind_host="127.0.0.1",
        api_token="vc-launch-token-r6-scenario-2",
    )
    now_box = [1000.0]
    clock = lambda: now_box[0]  # noqa: E731

    with TestClient(app) as client:
        # 2a. First use succeeds (303), second use of the same code returns 403
        code1 = mint_launch_code(app, clock=clock)
        r_ok = client.get(f"/__launch?code={code1}", follow_redirects=False)
        assert r_ok.status_code == 303

        r_reuse = client.get(f"/__launch?code={code1}", follow_redirects=False)
        assert r_reuse.status_code == 403
        assert "Phiên mở app đã hết hạn — hãy mở lại app" in r_reuse.text

        # 2b. Expired code (> 60s on fixed clock) returns 403
        code2 = mint_launch_code(app, clock=clock)
        now_box[0] = 1060.1
        r_expired = client.get(f"/__launch?code={code2}", follow_redirects=False)
        assert r_expired.status_code == 403
        assert "Phiên mở app đã hết hạn — hãy mở lại app" in r_expired.text

        # 2c. Wrong code also returns 403 with the Vietnamese message
        r_wrong = client.get("/__launch?code=wrong-code", follow_redirects=False)
        assert r_wrong.status_code == 403
        assert "Phiên mở app đã hết hạn — hãy mở lại app" in r_wrong.text


def test_3_cross_origin_post_with_valid_session_cookie_is_blocked_403(tmp_path: Path) -> None:
    """Scenario 3: POST carrying valid vc_session cookie + Origin: https://evil.example returns 403,
    while same-origin FastAPI Origin succeeds."""
    paths = make_paths(tmp_path / "data")
    token = "vc-launch-token-r6-scenario-3"
    app = create_app(paths.data_dir, start_worker=False, bind_host="127.0.0.1", api_token=token)
    assert any(o.startswith("http://127.0.0.1:") for o in get_trusted_ui_origins())

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        code = mint_launch_code(app)
        r_launch = client.get(f"/__launch?code={code}", follow_redirects=False)
        assert r_launch.status_code == 303
        assert client.cookies.get(LAUNCH_SESSION_COOKIE) == token

        r_evil = client.post(
            "/api/v1/queue/pause",
            headers={"Origin": "https://evil.example"},
        )
        assert r_evil.status_code == 403

        r_same_origin = client.post(
            "/api/v1/queue/pause",
            headers={"Origin": "http://127.0.0.1:8765"},
        )
        assert r_same_origin.status_code == 200


def test_4_evil_host_header_blocked_403(tmp_path: Path) -> None:
    """Scenario 4: Host: evil.example returns 403 (DNS rebinding guard) even with valid cookie or on /__launch."""
    paths = make_paths(tmp_path / "data")
    token = "vc-launch-token-r6-scenario-4"
    app = create_app(paths.data_dir, start_worker=False, bind_host="127.0.0.1", api_token=token)
    code = mint_launch_code(app)

    with TestClient(app) as client:
        client.cookies.set(LAUNCH_SESSION_COOKIE, token)
        assert client.get("/api/v1/workspaces", headers={"Host": "evil.example"}).status_code == 403
        assert client.get(f"/__launch?code={code}", headers={"Host": "evil.example"}).status_code == 403
        assert client.get("/health", headers={"Host": "evil.example"}).status_code == 403


def test_5_x_vc_token_header_still_works_without_cookie(tmp_path: Path) -> None:
    """Scenario 5: x-vc-token header continues to authenticate script, test, and Muse Gateway calls without cookies."""
    paths = make_paths(tmp_path / "data")
    token = "vc-launch-token-r6-scenario-5"
    app = create_app(paths.data_dir, start_worker=False, bind_host="127.0.0.1", api_token=token)

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/v1/workspaces").status_code == 401
        assert client.get("/api/v1/workspaces", headers={"x-vc-token": "wrong"}).status_code == 401

        r_get = client.get("/api/v1/workspaces", headers={"x-vc-token": token})
        assert r_get.status_code == 200

        r_post = client.post("/api/v1/queue/pause", headers={"x-vc-token": token})
        assert r_post.status_code == 200


def test_6_non_localhost_bind_does_not_accept_vc_session_cookie_in_place_of_basic_auth(
    tmp_path: Path,
) -> None:
    """Scenario 6: When bound to bind_host='0.0.0.0', vc_session cookie NEVER bypasses HTTP Basic Auth (UI_PASSWORD)."""
    paths = make_paths(tmp_path / "data")
    token = "vc-launch-token-r6-scenario-6"
    app = create_app(paths.data_dir, start_worker=False, bind_host="0.0.0.0", api_token=token)
    secrets: SecretsStore = app.state.secrets
    secrets.set("UI_PASSWORD", "LanOnlyPass2026")
    basic_hdr = "Basic " + base64.b64encode(b"admin:LanOnlyPass2026").decode("ascii")

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        assert wait_for_health(f"{base}/health", timeout_s=15.0, server_thread=thread)

        # Sending a valid vc_session cookie WITHOUT Basic Auth MUST still return 401 Basic challenge
        st_cookie_only, hdrs_401, _ = _raw_http(
            f"{base}/api/v1/workspaces",
            headers={"Cookie": f"{LAUNCH_SESSION_COOKIE}={token}"},
        )
        assert st_cookie_only == 401
        assert "basic" in hdrs_401.get("www-authenticate", "").lower()

        # Sending valid Basic Auth succeeds (200)
        st_basic, _, _ = _raw_http(
            f"{base}/api/v1/workspaces",
            headers={"Authorization": basic_hdr},
        )
        assert st_basic == 200
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_7_session_cookie_is_rejected_from_sibling_localhost_port(tmp_path: Path) -> None:
    """Scenario 7 (K1): vc_session cookie is rejected when sent from a sibling localhost port
    (`Sec-Fetch-Site: same-site`), while `same-origin`, `none`, missing `Sec-Fetch-Site`,
    and `x-vc-token` header continue to work."""
    paths = make_paths(tmp_path / "data")
    token = "vc-launch-token-r6-scenario-7"
    app = create_app(paths.data_dir, start_worker=False, bind_host="127.0.0.1", api_token=token)

    sibling = {
        "Origin": "http://127.0.0.1:3000",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Cookie": f"vc_session={token}",
    }

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        r_sib_get = client.get("/api/v1/workspaces", headers=sibling)
        assert r_sib_get.status_code == 401

        r_sib_post = client.post("/api/v1/queue/pause", json={}, headers=sibling)
        assert r_sib_post.status_code == 401
        assert is_queue_paused(paths.db_file) is False

        r_same_origin = client.get(
            "/api/v1/workspaces",
            headers={"Sec-Fetch-Site": "same-origin", "Cookie": f"vc_session={token}"},
        )
        assert r_same_origin.status_code == 200

        r_nav_none = client.get(
            "/",
            headers={"Sec-Fetch-Site": "none", "Cookie": f"vc_session={token}"},
        )
        assert r_nav_none.status_code != 401

        r_no_fetch_site = client.get(
            "/api/v1/workspaces",
            headers={"Cookie": f"vc_session={token}"},
        )
        assert r_no_fetch_site.status_code == 200

        r_header_same_site = client.get(
            "/api/v1/workspaces",
            headers={
                "x-vc-token": token,
                "Origin": "http://127.0.0.1:3000",
                "Sec-Fetch-Site": "same-site",
            },
        )
        assert r_header_same_site.status_code == 200

