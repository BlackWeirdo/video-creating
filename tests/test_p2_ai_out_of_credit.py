"""Real localhost HTTP server + real SQLite tests for HTTP 402 paid-provider cooldown (no mocks)."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from videocreator.ai.base import AIError, ProviderQuotaExhausted
from videocreator.ai.claude import CLAUDE_THIRD_PARTY_KEY_NAME, ClaudeAPIProvider
from videocreator.ai.quota import is_provider_resting
from videocreator.ai.retry import PAYMENT_REST_S
from videocreator.ai.router import RoutedProvider
from videocreator.config import load_settings, save_settings
from videocreator.db import migrate, query_one
from videocreator.paths import AppPaths, get_paths
from videocreator.secrets_store import SecretsStore

pytestmark = pytest.mark.local


class _SampleSchema(BaseModel):
    status: str


class _LocalAnthropicStatusServer:
    """Real loopback HTTP server returning a configured HTTP status and JSON payload on POST /v1/messages."""

    def __init__(self, *, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self.payload = payload
        self.seen_posts: list[tuple[str, str]] = []
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                if length > 0:
                    self.rfile.read(length)
                key = str(
                    self.headers.get("x-api-key")
                    or str(self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                )
                parent.seen_posts.append((self.path, key))
                body = json.dumps(parent.payload).encode("utf-8")
                self.send_response(parent.status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.base_url = f"http://127.0.0.1:{self._httpd.server_port}/v1"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def __enter__(self) -> _LocalAnthropicStatusServer:
        self._thread.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2.0)


def _configure_third_party_claude(tmp_path: Path, base_url: str) -> tuple[AppPaths, SecretsStore]:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    secrets = SecretsStore(paths.secrets_file)
    secrets.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-out-of-credit-test")

    cfg = load_settings(paths.config_file)
    cfg.ai.claude_provider_mode = "third_party"
    cfg.ai.claude_base_url = base_url
    cfg.ai.routes.vision = ["claude_api"]
    save_settings(paths.config_file, cfg)
    return paths, secrets


def test_claude_api_402_raises_quota_exhausted_without_retry(tmp_path: Path) -> None:
    payload_402 = {
        "type": "error",
        "error": {
            "type": "insufficient_balance",
            "message": "insufficient balance",
        },
    }
    with _LocalAnthropicStatusServer(status_code=402, payload=payload_402) as srv:
        paths, secrets = _configure_third_party_claude(tmp_path, srv.base_url)
        prov = ClaudeAPIProvider(
            paths.db_file,
            paths.config_file,
            secrets,
            role="vision",
            model="claude-opus-5-5",
        )
        with pytest.raises(ProviderQuotaExhausted) as exc_info:
            prov.generate_json("Analyse short video", _SampleSchema)

        assert exc_info.value.provider == "claude_api"
        assert exc_info.value.retry_after_s == PAYMENT_REST_S
        assert srv.seen_posts == [("/v1/messages", "sk-3p-out-of-credit-test")]


def test_routed_vision_provider_marks_claude_api_resting_two_hours_on_402(tmp_path: Path) -> None:
    payload_402 = {
        "type": "error",
        "error": {
            "type": "insufficient_balance",
            "message": "insufficient balance",
        },
    }
    with _LocalAnthropicStatusServer(status_code=402, payload=payload_402) as srv:
        paths, _secrets = _configure_third_party_claude(tmp_path, srv.base_url)
        router = RoutedProvider(paths, "vision")

        now_before = int(time.time())
        with pytest.raises(ProviderQuotaExhausted):
            router.generate_json("Analyse short video", _SampleSchema)
        now_after = int(time.time())

        resting, until_ts = is_provider_resting(paths.db_file, "claude_api")
        assert resting is True
        assert until_ts is not None
        expected_mid = (now_before + now_after) // 2 + PAYMENT_REST_S
        assert abs(until_ts - expected_mid) <= 60

        state_row = query_one(
            paths.db_file,
            "SELECT resting_until, last_error FROM provider_state WHERE name = 'claude_api'",
        )
        assert state_row is not None
        assert int(state_row["resting_until"]) == until_ts
        assert "insufficient balance" in str(state_row["last_error"]).lower()
        assert len(srv.seen_posts) == 1


def test_http_413_with_402_inside_request_id_does_not_rest_provider(tmp_path: Path) -> None:
    payload_413 = {
        "type": "error",
        "error": {
            "type": "invalid_request_error",
            "message": "Payload exceeds maximum size (request_id=ab402cd)",
        },
    }
    with _LocalAnthropicStatusServer(status_code=413, payload=payload_413) as srv:
        paths, _secrets = _configure_third_party_claude(tmp_path, srv.base_url)
        router = RoutedProvider(paths, "vision")

        with pytest.raises(AIError) as exc_info:
            router.generate_json("Analyse short video", _SampleSchema)

        assert not isinstance(exc_info.value, ProviderQuotaExhausted)
        resting, until_ts = is_provider_resting(paths.db_file, "claude_api")
        assert resting is False
        assert until_ts is None
        assert len(srv.seen_posts) == 1
