"""Real SQLite + local HTTP server tests for Claude API prompt-cache token accounting (no mocks)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from videocreator.ai.budget import (
    CACHE_READ_PRICE_FACTOR,
    CACHE_WRITE_PRICE_FACTOR,
    estimate_token_cost,
)
from videocreator.ai.claude import CLAUDE_THIRD_PARTY_KEY_NAME, ClaudeAPIProvider
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import query_all

pytestmark = pytest.mark.local


class _SampleAnswer(BaseModel):
    status: str


class _LocalCacheUsageProxy:
    """Real localhost HTTP server returning configurable `/v1/messages` usage payloads."""

    def __init__(self, usage_payload: dict[str, int], *, answer_text: str = '{"status": "ok"}') -> None:
        self.usage_payload = usage_payload
        self.answer_text = answer_text
        self.seen_paths: list[str] = []
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                if length > 0:
                    self.rfile.read(length)
                parent.seen_paths.append(self.path)
                payload = {
                    "id": "msg_cache_1",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-opus-5-5",
                    "stop_reason": "end_turn",
                    "usage": parent.usage_payload,
                    "content": [{"type": "text", "text": parent.answer_text}],
                }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.base_url = f"http://127.0.0.1:{self._httpd.server_port}/v1"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def __enter__(self) -> _LocalCacheUsageProxy:
        self._thread.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2.0)


def test_estimate_token_cost_with_cache_read_and_write_factors(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_est", start_worker=False)
    settings = load_settings(app.state.paths.config_file)
    # Default config prices for claude-opus-5-5: input=4.0, output=20.0 USD/million
    assert settings.prices["claude-opus-5-5"].input_per_million_usd == 4.0
    assert settings.prices["claude-opus-5-5"].output_per_million_usd == 20.0
    assert CACHE_READ_PRICE_FACTOR == 0.1
    assert CACHE_WRITE_PRICE_FACTOR == 1.25

    assert estimate_token_cost(settings, "claude-opus-5-5", 1000, 500) == 0.014
    expected_read = round((1 * 4.0 + 7424 * 4.0 * 0.1 + 500 * 20.0) / 1_000_000.0, 6)
    assert estimate_token_cost(settings, "claude-opus-5-5", 1, 500, cache_read_in=7424) == expected_read
    expected_write = round((1000 * 4.0 * 1.25) / 1_000_000.0, 6)
    assert estimate_token_cost(settings, "claude-opus-5-5", 0, 0, cache_write_in=1000) == expected_write
    assert estimate_token_cost(settings, "unknown-model-xyz", 1000, 500, cache_read_in=500) == 0.0


def test_claude_api_provider_counts_cached_input_tokens_from_local_proxy(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_cached", start_worker=False)
    paths = app.state.paths
    sec = app.state.secrets
    sec.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-cache-test")

    usage = {
        "input_tokens": 1,
        "output_tokens": 50,
        "cache_read_input_tokens": 7424,
        "cache_creation_input_tokens": 0,
    }
    with _LocalCacheUsageProxy(usage) as srv:
        cfg = load_settings(paths.config_file)
        cfg.ai.claude_provider_mode = "third_party"
        cfg.ai.claude_base_url = srv.base_url
        save_settings(paths.config_file, cfg)

        prov = ClaudeAPIProvider(
            paths.db_file, paths.config_file, sec, role="writer", model="claude-opus-5-5"
        )
        out = prov.generate_json("Kiểm tra cache token", _SampleAnswer)
        assert out.status == "ok"
        assert srv.seen_paths == ["/v1/messages"]

    rows = query_all(paths.db_file, "SELECT input_units, output_units, cost_usd FROM ai_usage")
    assert len(rows) == 1
    assert rows[0]["input_units"] == 7425
    assert rows[0]["output_units"] == 50
    expected_cost = estimate_token_cost(
        cfg, "claude-opus-5-5", 1, 50, cache_read_in=7424, cache_write_in=0
    )
    assert rows[0]["cost_usd"] == expected_cost


def test_claude_api_provider_handles_proxy_usage_without_cache_fields(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_nocache", start_worker=False)
    paths = app.state.paths
    sec = app.state.secrets
    sec.set(CLAUDE_THIRD_PARTY_KEY_NAME, "sk-3p-nocache-test")

    usage = {"input_tokens": 120, "output_tokens": 30}
    with _LocalCacheUsageProxy(usage) as srv:
        cfg = load_settings(paths.config_file)
        cfg.ai.claude_provider_mode = "third_party"
        cfg.ai.claude_base_url = srv.base_url
        save_settings(paths.config_file, cfg)

        prov = ClaudeAPIProvider(
            paths.db_file, paths.config_file, sec, role="writer", model="claude-opus-5-5"
        )
        out = prov.generate_json("Proxy không trả trường cache", _SampleAnswer)
        assert out.status == "ok"

    rows = query_all(paths.db_file, "SELECT input_units, output_units, cost_usd FROM ai_usage")
    assert len(rows) == 1
    assert rows[0]["input_units"] == 120
    assert rows[0]["output_units"] == 30
    assert rows[0]["cost_usd"] == estimate_token_cost(cfg, "claude-opus-5-5", 120, 30)
