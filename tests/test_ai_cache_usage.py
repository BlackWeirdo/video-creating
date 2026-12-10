"""Real SQLite + local HTTP server tests for Claude API prompt-cache token accounting (no mocks)."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from support.db import make_client, make_paths
from support.http import LoopbackRequest, loopback_server
from videocreator.ai.budget import (
    CACHE_READ_PRICE_FACTOR,
    CACHE_WRITE_PRICE_FACTOR,
    estimate_token_cost,
)
from videocreator.ai.claude import CLAUDE_THIRD_PARTY_KEY_NAME, ClaudeAPIProvider
from videocreator.config import load_settings, save_settings
from videocreator.db import query_all

pytestmark = pytest.mark.local


class _SampleAnswer(BaseModel):
    status: str


@dataclass
class _CacheProxyView:
    base_url: str
    seen_paths: list[str]


@contextmanager
def _LocalCacheUsageProxy(
    usage_payload: dict[str, int], *, answer_text: str = '{"status": "ok"}'
) -> Iterator[_CacheProxyView]:
    seen_paths: list[str] = []

    def _on_post(req: LoopbackRequest) -> dict[str, Any]:
        seen_paths.append(req.raw_path)
        return {
            "id": "msg_cache_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "stop_reason": "end_turn",
            "usage": usage_payload,
            "content": [{"type": "text", "text": answer_text}],
        }

    with loopback_server({("POST", "/v1/*"): _on_post}) as (root_url, _):
        yield _CacheProxyView(base_url=f"{root_url}/v1", seen_paths=seen_paths)


def test_estimate_token_cost_with_cache_read_and_write_factors(tmp_path: Path) -> None:
    settings = load_settings(make_paths(tmp_path / "data_est").config_file)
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
    app, _ = make_client(tmp_path / "data_cached")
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
    app, _ = make_client(tmp_path / "data_nocache")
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
