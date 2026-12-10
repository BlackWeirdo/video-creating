"""AI provider readiness check for post-scan video analysis and script suggestions."""
from __future__ import annotations

from typing import Any, Callable

from videocreator.ai.cli_base import find_claude_binary
from videocreator.ai.key_pool import list_pooled_keys
from videocreator.config import load_settings
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore


def check_ai_readiness(
    paths: AppPaths,
    secrets: SecretsStore,
    *,
    claude_finder: Callable[[], str | None] = find_claude_binary,
) -> dict[str, Any]:
    """Checks whether at least one AI provider is available for post-scan analysis & suggestions."""
    providers: list[str] = []
    try:
        if claude_finder():
            providers.append("Claude CLI")
    except Exception:
        pass
    if secrets.has("GEMINI_API_KEY"):
        providers.append("Gemini API")
    cfg = load_settings(paths.config_file)
    claude_mode = getattr(cfg.ai, "claude_provider_mode", "official")
    if claude_mode == "third_party":
        if cfg.ai.claude_base_url.strip() and secrets.has("ANTHROPIC_THIRD_PARTY_API_KEY"):
            providers.append("Anthropic (Bên thứ 3)")
    elif secrets.has("ANTHROPIC_API_KEY"):
        providers.append("Anthropic (Chính hãng)")
    if secrets.has("MUSE_API_KEY"):
        providers.append("Muse API")
    try:
        pooled = list_pooled_keys(paths, secrets_store=secrets)
        for pk in pooled:
            if pk.get("enabled") and pk.get("configured") and pk.get("provider") in (
                "gemini",
                "claude",
                "openai_compat",
                "muse",
            ):
                label = f"Bể khóa ({pk['provider']})"
                if label not in providers:
                    providers.append(label)
    except Exception:
        pass

    ready = len(providers) > 0
    return {
        "ready": ready,
        "providers": providers,
        "warning": (
            None
            if ready
            else "Chưa có AI (Claude CLI hoặc GEMINI_API_KEY / ANTHROPIC_API_KEY) — vẫn quét được xu hướng & điểm số, nhưng sẽ không tự phân tích video hay đề xuất kịch bản."
        ),
        "setup_href": "/settings?tab=keys",
    }


__all__ = ["check_ai_readiness"]
