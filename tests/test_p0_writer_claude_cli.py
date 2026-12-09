"""Real SQLite, FastAPI TestClient, and AI router tests for WP-0.2 writer subscription routing (no mocks)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import ProviderQuotaExhausted, RouteKind, T
from videocreator.ai.quota import clear_provider_rest, is_provider_resting, mark_provider_resting
from videocreator.ai.router import RoutedProvider
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.config_ai import AIRoutesConfig
from videocreator.db import migrate, query_all
from videocreator.paths import get_paths

pytestmark = pytest.mark.local


class _WriterReply(BaseModel):
    script: str


class _DeterministicWriterProvider:
    """In-process AIProvider implementation for testing router priority and quota fallback."""

    def __init__(
        self,
        name: str,
        route_kind: RouteKind,
        tag: str,
        *,
        exhaust_first_call: bool = False,
    ) -> None:
        self.name = name
        self.route_kind: RouteKind = route_kind
        self.tag = tag
        self.exhaust_first_call = exhaust_first_call
        self.calls = 0

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[T],
        *,
        thumbnails: list[Path] | None = None,
    ) -> T:
        return self.generate_json(prompt, schema)

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.calls += 1
        if self.exhaust_first_call and self.calls == 1:
            raise ProviderQuotaExhausted(self.name, "subscription 5h window full", retry_after_s=120)
        return schema.model_validate({"script": f"{self.tag}:{self.calls}"})


def test_default_writer_route_prioritizes_claude_cli_and_preserves_vision(
    tmp_path: Path,
) -> None:
    routes = AIRoutesConfig()
    assert routes.writer == ["claude_cli", "claude_api", "gemini_api"]
    assert routes.vision == ["claude_cli", "claude_api"]

    cfg_file = tmp_path / "config.toml"
    cfg = load_settings(cfg_file)
    assert cfg.ai.routes.writer == ["claude_cli", "claude_api", "gemini_api"]
    assert cfg.ai.routes.vision == ["claude_cli", "claude_api"]


def test_writer_router_uses_default_claude_cli_then_falls_back_to_claude_api_on_quota(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    # Load fresh default config (relying on default `writer = ["claude_cli", "claude_api", "gemini_api"]`)
    cfg = load_settings(paths.config_file)
    assert cfg.ai.routes.writer == ["claude_cli", "claude_api", "gemini_api"]
    cfg.ai.policy.api_fallback = "auto"
    save_settings(paths.config_file, cfg)

    p_cli = _DeterministicWriterProvider("claude_cli", "subscription", "cli")
    p_api = _DeterministicWriterProvider("claude_api", "api", "anthropic_api")
    p_gem = _DeterministicWriterProvider("gemini_api", "api", "gemini_api")
    overrides = {
        "claude_cli": p_cli,
        "claude_api": p_api,
        "gemini_api": p_gem,
    }
    router = RoutedProvider(paths, "writer", provider_overrides=overrides)

    # 1. claude_cli available -> chosen first, zero paid API calls
    out1 = router.generate_json("write hook", _WriterReply)
    assert out1.script == "cli:1"
    assert router.last_used_provider == "claude_cli"
    assert router.route_kind == "subscription"
    assert (p_cli.calls, p_api.calls, p_gem.calls) == (1, 0, 0)

    # 2. claude_cli resting in SQLite -> falls back to claude_api (ahead of gemini_api)
    mark_provider_resting(paths.db_file, "claude_cli", duration_s=600, error_msg="quota")
    out2 = router.generate_json("write hook", _WriterReply)
    assert out2.script == "anthropic_api:1"
    assert router.last_used_provider == "claude_api"
    assert router.route_kind == "api"
    assert (p_cli.calls, p_api.calls, p_gem.calls) == (1, 1, 0)

    # 3. claude_cli wakes up, then hits ProviderQuotaExhausted mid-call -> marks resting and falls back to claude_api
    clear_provider_rest(paths.db_file, "claude_cli")
    p_cli_exhaust = _DeterministicWriterProvider(
        "claude_cli", "subscription", "cli2", exhaust_first_call=True
    )
    router2 = RoutedProvider(
        paths,
        "writer",
        provider_overrides={
            "claude_cli": p_cli_exhaust,
            "claude_api": p_api,
            "gemini_api": p_gem,
        },
    )
    out3 = router2.generate_json("write hook", _WriterReply)
    assert out3.script == "anthropic_api:2"
    assert router2.last_used_provider == "claude_api"
    resting, _ = is_provider_resting(paths.db_file, "claude_cli")
    assert resting is True
    assert p_gem.calls == 0


def test_put_settings_applies_claude_subscription_writer_route_to_existing_config(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path)
    # Simulate existing user config.toml that still had legacy writer = ["claude_api"]
    legacy = load_settings(paths.config_file)
    legacy.ai.routes.writer = ["claude_api"]
    legacy.ai.routes.vision = ["claude_api"]
    legacy.budget.daily_usd = 8.5
    save_settings(paths.config_file, legacy)

    app = create_app(data_dir=tmp_path, start_worker=False)
    with TestClient(app) as client:
        before = client.get("/api/v1/settings")
        assert before.status_code == 200
        assert before.json()["settings"]["ai"]["routes"]["writer"] == ["claude_api"]

        # Exact payload sent by the Settings UI "Áp dụng" button
        put_resp = client.put(
            "/api/v1/settings",
            json={
                "ai": {
                    "routes": {
                        "writer": ["claude_cli", "claude_api", "gemini_api"],
                    }
                }
            },
        )
        assert put_resp.status_code == 200
        updated_ai = put_resp.json()["settings"]["ai"]
        assert updated_ai["routes"]["writer"] == ["claude_cli", "claude_api", "gemini_api"]
        assert updated_ai["routes"]["vision"] == ["claude_api"]

    persisted = load_settings(paths.config_file)
    assert persisted.ai.routes.writer == ["claude_cli", "claude_api", "gemini_api"]
    assert persisted.ai.routes.vision == ["claude_api"]
    assert persisted.budget.daily_usd == 8.5

    audits = query_all(
        paths.db_file,
        "SELECT action FROM audit_log WHERE action = 'settings.updated'",
    )
    assert len(audits) == 1
