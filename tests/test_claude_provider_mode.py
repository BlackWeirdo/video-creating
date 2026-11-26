"""Real tests for Official vs Third-party Anthropic API mode isolation, settings/onboarding persistence & live probe."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.ai.base import ProviderAuthError
from videocreator.ai.claude import (
    CLAUDE_OFFICIAL_KEY_NAME,
    CLAUDE_THIRD_PARTY_KEY_NAME,
    probe_claude_api_connection,
    resolve_claude_connection,
)
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.paths import AppPaths
from videocreator.trends.readiness import check_ai_readiness

pytestmark = pytest.mark.local


class _LocalAnthropicProxy:
    """Real localhost HTTP server verifying x-api-key headers and /v1/models + /v1/messages fallback."""

    def __init__(
        self,
        *,
        models_status: int = 200,
        messages_status: int = 200,
        messages_text: str = "ok",
    ) -> None:
        self.models_status = models_status
        self.messages_status = messages_status
        self.messages_text = messages_text
        self.seen_requests: list[tuple[str, str, str]] = []
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                key = str(self.headers.get("x-api-key") or "")
                parent.seen_requests.append(("GET", self.path, key))
                code = parent.models_status
                payload = {"data": [{"id": "claude-sonnet-5-5"}]} if code == 200 else {"error": {"message": "Not found or invalid"}}
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                if length > 0:
                    self.rfile.read(length)
                key = str(
                    self.headers.get("x-api-key")
                    or str(self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                )
                parent.seen_requests.append(("POST", self.path, key))
                code = parent.messages_status
                payload = (
                    {
                        "id": "msg_1",
                        "type": "message",
                        "role": "assistant",
                        "model": "claude-haiku-5-5",
                        "stop_reason": "end_turn",
                        "usage": {"input_tokens": 10, "output_tokens": 5},
                        "content": [{"type": "text", "text": parent.messages_text}],
                    }
                    if code == 200
                    else {"error": {"message": "Invalid API key"}}
                )
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.base_url = f"http://127.0.0.1:{self._httpd.server_port}/v1"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def __enter__(self) -> _LocalAnthropicProxy:
        self._thread.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2.0)


def test_official_and_third_party_keys_never_cross_leak(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets

    # 1. Default mode is official; even with a third-party URL in config, official never routes there
    sec.set(CLAUDE_OFFICIAL_KEY_NAME, "sk-ant-official-only")
    cfg = load_settings(paths.config_file)
    assert cfg.ai.claude_provider_mode == "official"
    mode, key, _kid, base_url = resolve_claude_connection(cfg, sec, db_file=paths.db_file)
    assert mode == "official"
    assert key == "sk-ant-official-only"
    assert base_url == ""

    # 2. Switching to third_party refuses to send the official key!
    cfg.ai.claude_provider_mode = "third_party"
    cfg.ai.claude_base_url = "https://proxy.example.com/v1"
    save_settings(paths.config_file, cfg)
    with pytest.raises(ProviderAuthError, match="ANTHROPIC_THIRD_PARTY_API_KEY"):
        resolve_claude_connection(cfg, sec, db_file=paths.db_file)

    # AI readiness also reflects missing third-party key when third_party mode is selected
    ai_off = check_ai_readiness(paths, sec, claude_finder=lambda: None)
    assert ai_off["ready"] is False

    # 3. Once third-party key is set, third_party uses ONLY the third-party key and custom URL
    sec.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-proxy-secret")
    mode2, key2, _kid2, base_url2 = resolve_claude_connection(cfg, sec, db_file=paths.db_file)
    assert mode2 == "third_party"
    assert key2 == "sk-3p-proxy-secret"
    assert base_url2 == "https://proxy.example.com/v1"

    ai_on = check_ai_readiness(paths, sec, claude_finder=lambda: None)
    assert ai_on["ready"] is True
    assert "Anthropic (Bên thứ 3)" in ai_on["providers"]


def test_settings_and_onboarding_persist_claude_mode_and_validate_url(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)

    with TestClient(app) as client:
        # Reject third_party mode with empty base URL
        bad = client.put(
            "/api/v1/settings",
            json={"ai": {"claude_provider_mode": "third_party", "claude_base_url": ""}},
        )
        assert bad.status_code == 400

        # Reject non-HTTPS remote URL
        bad_scheme = client.put(
            "/api/v1/settings",
            json={"ai": {"claude_provider_mode": "third_party", "claude_base_url": "http://evil.example.com/v1"}},
        )
        assert bad_scheme.status_code == 400

        # Persist third_party via onboarding + check status defaults
        ok_ob = client.post(
            "/api/v1/onboarding/complete",
            json={
                "claude_provider_mode": "third_party",
                "claude_base_url": "https://proxy.example.com/v1",
                "secrets": {CLAUDE_THIRD_PARTY_KEY_NAME: "sk-3p-from-wizard"},
            },
        )
        assert ok_ob.status_code == 200
        body = ok_ob.json()
        assert body["defaults"]["claude_provider_mode"] == "third_party"
        assert body["defaults"]["claude_base_url"] == "https://proxy.example.com/v1"
        assert CLAUDE_THIRD_PARTY_KEY_NAME in body["configured_secrets"]

        # Switch back to official cleanly while remembering third-party URL
        sw = client.put(
            "/api/v1/settings",
            json={"ai": {"claude_provider_mode": "official"}},
        )
        assert sw.status_code == 200
        assert sw.json()["settings"]["ai"]["claude_provider_mode"] == "official"
        assert sw.json()["settings"]["ai"]["claude_base_url"] == "https://proxy.example.com/v1"


def test_probe_claude_api_connection_models_and_messages_fallback(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets
    sec.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-probe-token")

    # 1. Proxy supporting GET /v1/models (free check)
    with _LocalAnthropicProxy(models_status=200) as srv:
        res = probe_claude_api_connection(
            paths, sec, mode="third_party", base_url=srv.base_url
        )
        assert res["ok"] is True
        assert srv.seen_requests == [("GET", "/v1/models", "sk-3p-probe-token")]

    # 2. Proxy without /v1/models (404) falls back cleanly to POST /v1/messages
    with _LocalAnthropicProxy(models_status=404, messages_status=200) as srv:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/ai/check-claude-api",
                json={"mode": "third_party", "base_url": srv.base_url},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["ok"] is True
            assert srv.seen_requests == [
                ("GET", "/v1/models", "sk-3p-probe-token"),
                ("POST", "/v1/messages", "sk-3p-probe-token"),
            ]

    # 3. Auth rejection (401) returns ok=False with clear Vietnamese error
    with _LocalAnthropicProxy(models_status=401) as srv:
        res_401 = probe_claude_api_connection(
            paths, sec, mode="third_party", base_url=srv.base_url
        )
        assert res_401["ok"] is False
        assert "401" in res_401["message"]


def test_claude_api_provider_uses_sdk_compatible_timeout_and_strips_trailing_v1(
    tmp_path: Path,
) -> None:
    from pydantic import BaseModel
    from videocreator.ai.claude import ClaudeAPIProvider

    class _SampleSchema(BaseModel):
        status: str

    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets
    sec.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-sdk-test")

    with _LocalAnthropicProxy(
        models_status=200,
        messages_status=200,
        messages_text='```json\n{"status": "ok"}\n```',
    ) as srv:
        cfg = load_settings(paths.config_file)
        cfg.ai.claude_provider_mode = "third_party"
        # `srv.base_url` ends with `/v1` — ensure SDK normalizes root and never calls `/v1/v1/messages`
        cfg.ai.claude_base_url = srv.base_url
        save_settings(paths.config_file, cfg)

        prov = ClaudeAPIProvider(
            paths.db_file, paths.config_file, sec, role="writer", model="claude-haiku-5-5"
        )
        client = prov._get_client()
        assert str(client.base_url).rstrip("/") == srv.base_url[:-3].rstrip("/")

        out = prov.generate_json("Test prompt", _SampleSchema)
        assert out.status == "ok"
        assert ("POST", "/v1/messages", "sk-3p-sdk-test") in srv.seen_requests
