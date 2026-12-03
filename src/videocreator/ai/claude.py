"""Anthropic Claude API adapter (`claude_api`) using the official `anthropic` SDK (Phase 04)."""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from videocreator.ai.base import (
    AIError,
    ProviderAuthError,
    ProviderQuotaExhausted,
    RouteKind,
    SchemaValidationError,
    T,
)
from videocreator.ai.budget import check_budget, estimate_token_cost, record_usage
from videocreator.ai.key_pool import (
    acquire_api_key,
    mark_pooled_key_cooldown,
    mark_pooled_key_ok,
)
from videocreator.ai.retry import call_api_with_retry
from videocreator.config import Settings, load_settings
from videocreator.paths import AppPaths
from videocreator.pipeline.probe import probe_video
from videocreator.pipeline.thumbs import extract_thumbnail
from videocreator.secrets_store import SecretsStore

OFFICIAL_ANTHROPIC_BASE_URL = "https://api.anthropic.com"
CLAUDE_OFFICIAL_KEY_NAME = "ANTHROPIC_API_KEY"
CLAUDE_THIRD_PARTY_KEY_NAME = "ANTHROPIC_THIRD_PARTY_API_KEY"


def _normalize_anthropic_api_root(base_url: str) -> str:
    clean = (base_url or "").strip().rstrip("/")
    if not clean:
        return OFFICIAL_ANTHROPIC_BASE_URL
    if clean.endswith("/v1"):
        return clean[:-3].rstrip("/")
    return clean


def _validate_probe_url(url: str) -> str:
    clean = (url or "").strip().rstrip("/")
    if not clean:
        raise ValueError("Chưa nhập Base URL bên thứ 3 (https://...).")
    parsed = urlsplit(clean)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https" and host:
        return clean
    if scheme == "http" and host in ("127.0.0.1", "localhost", "::1"):
        return clean
    raise ValueError("Base URL bên thứ 3 phải bắt đầu bằng https:// (hoặc http://127.0.0.1).")


def resolve_claude_connection(
    settings: Settings,
    secrets_store: SecretsStore,
    *,
    db_file: Path | None = None,
) -> tuple[str, str, int | None, str]:
    """Resolves `(mode, api_key, pooled_key_id, sdk_base_url)` without ever cross-leaking official & third-party keys."""
    mode = str(getattr(settings.ai, "claude_provider_mode", "official") or "official").strip().lower()
    if mode == "third_party":
        base_url = settings.ai.claude_base_url.strip().rstrip("/")
        if not base_url:
            raise ProviderAuthError(
                "claude_api",
                "Chế độ Anthropic bên thứ 3 chưa có Base URL. Hãy nhập URL (https://...) trong Cài đặt → Kho Khóa API.",
            )
        api_key = (secrets_store.get(CLAUDE_THIRD_PARTY_KEY_NAME) or "").strip()
        if not api_key:
            raise ProviderAuthError(
                "claude_api",
                "Chưa nhập ANTHROPIC_THIRD_PARTY_API_KEY cho chế độ Anthropic bên thứ 3 trong Cài đặt → Kho Khóa API.",
            )
        return "third_party", api_key, None, base_url

    if db_file is not None:
        api_key, key_id = acquire_api_key(
            db_file,
            "claude",
            legacy_secret_name=CLAUDE_OFFICIAL_KEY_NAME,
            secrets_store=secrets_store,
        )
    else:
        api_key, key_id = (secrets_store.get(CLAUDE_OFFICIAL_KEY_NAME) or "").strip(), None
    if not api_key:
        raise ProviderAuthError(
            "claude_api",
            "Chưa nhập ANTHROPIC_API_KEY chính hãng trong Cài đặt → Kho Khóa API.",
        )
    return "official", api_key, key_id, ""


def probe_claude_api_connection(
    paths: AppPaths,
    secrets_store: SecretsStore,
    *,
    mode: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Tests connectivity for Official Anthropic or Third-party Anthropic-compatible proxy with 1 minimal call."""
    cfg = load_settings(paths.config_file)
    eff_mode = (mode or cfg.ai.claude_provider_mode or "official").strip().lower()
    if eff_mode not in ("official", "third_party"):
        eff_mode = "official"

    if eff_mode == "official":
        eff_root = OFFICIAL_ANTHROPIC_BASE_URL
        eff_key = (api_key or "").strip() or (secrets_store.get(CLAUDE_OFFICIAL_KEY_NAME) or "").strip()
        if not eff_key:
            return {
                "ok": False,
                "mode": "official",
                "endpoint": eff_root,
                "status_code": 0,
                "message": "Chưa nhập khóa Anthropic chính hãng (ANTHROPIC_API_KEY).",
            }
    else:
        raw_url = (base_url if base_url is not None else cfg.ai.claude_base_url).strip()
        try:
            validated_url = _validate_probe_url(raw_url)
        except ValueError as exc:
            return {
                "ok": False,
                "mode": "third_party",
                "endpoint": raw_url,
                "status_code": 0,
                "message": str(exc),
            }
        eff_root = _normalize_anthropic_api_root(validated_url)
        eff_key = (api_key or "").strip() or (secrets_store.get(CLAUDE_THIRD_PARTY_KEY_NAME) or "").strip()
        if not eff_key:
            return {
                "ok": False,
                "mode": "third_party",
                "endpoint": eff_root,
                "status_code": 0,
                "message": "Chưa nhập khóa Anthropic bên thứ 3 (ANTHROPIC_THIRD_PARTY_API_KEY).",
            }

    eff_model = (model or cfg.ai.claude_checker_model or cfg.ai.claude_writer_model or "claude-haiku-5-5").strip()
    headers = {
        "x-api-key": eff_key,
        "Authorization": f"Bearer {eff_key}",
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    mode_label = "Anthropic chính hãng" if eff_mode == "official" else f"Bên thứ 3 ({eff_root})"

    own = http_client is None
    client = http_client or httpx.Client(timeout=12.0)
    try:
        resp = client.get(f"{eff_root}/v1/models", headers=headers)
        if resp.status_code == 200:
            return {
                "ok": True,
                "mode": eff_mode,
                "endpoint": eff_root,
                "status_code": 200,
                "message": f"Kết nối {mode_label} thành công (khóa hợp lệ, không tốn token).",
            }
        if resp.status_code in (404, 405):
            # Some third-party proxies do not implement GET /v1/models; fall back to 1-token /v1/messages check.
            resp = client.post(
                f"{eff_root}/v1/messages",
                headers=headers,
                json={
                    "model": eff_model,
                    "max_tokens": 1,
                    "messages": [{"role": "user", "content": "ok"}],
                },
            )
            if resp.status_code == 200:
                return {
                    "ok": True,
                    "mode": eff_mode,
                    "endpoint": eff_root,
                    "status_code": 200,
                    "message": f"Kết nối {mode_label} thành công (model {eff_model}).",
                }
        err_detail = ""
        try:
            body = resp.json()
            if isinstance(body, dict):
                err_obj = body.get("error")
                if isinstance(err_obj, dict):
                    err_detail = str(err_obj.get("message") or "")[:140]
                elif isinstance(err_obj, str):
                    err_detail = err_obj[:140]
        except Exception:
            pass
        if resp.status_code in (401, 403):
            msg = f"Khóa API bị từ chối tại {mode_label} (HTTP {resp.status_code}{': ' + err_detail if err_detail else ''})."
        else:
            msg = f"{mode_label} trả về HTTP {resp.status_code}{': ' + err_detail if err_detail else ''}."
        return {
            "ok": False,
            "mode": eff_mode,
            "endpoint": eff_root,
            "status_code": resp.status_code,
            "message": msg,
        }
    except Exception as exc:
        return {
            "ok": False,
            "mode": eff_mode,
            "endpoint": eff_root,
            "status_code": 0,
            "message": f"Không kết nối được tới {mode_label} ({exc.__class__.__name__}). Kiểm tra lại URL hoặc mạng.",
        }
    finally:
        if own:
            client.close()


def _read_timeout_for_role(role: str) -> float:
    """Returns read timeout in seconds (`vision` gets 240s for multi-image Opus calls; others 120s)."""
    return 240.0 if str(role or "").strip().lower() == "vision" else 120.0


class ClaudeAPIProvider:
    """Implements `AIProvider` using `anthropic` SDK with structured output and budget guard."""

    name: str = "claude_api"
    route_kind: RouteKind = "api"

    def __init__(
        self,
        db_file: Path,
        config_file: Path,
        secrets_store: SecretsStore,
        *,
        role: str = "writer",
        model: str = "claude-sonnet-5-5",
    ) -> None:
        self.db_file = db_file
        self.config_file = config_file
        self.secrets_store = secrets_store
        self.role = role
        self.model = model
        self._last_key_id: int | None = None
        self._client_cache: dict[tuple[str, str], Any] = {}

    def _get_client(self):  # type: ignore[no-untyped-def]
        settings = load_settings(self.config_file)
        _mode, api_key, key_id, base_url = resolve_claude_connection(
            settings,
            self.secrets_store,
            db_file=self.db_file,
        )
        self._last_key_id = key_id
        cache_key = (api_key, base_url)
        cached = self._client_cache.get(cache_key)
        if cached is not None:
            return cached
        import anthropic

        read_timeout = _read_timeout_for_role(self.role)
        timeout_cfg: Any = (
            anthropic.Timeout(read_timeout, connect=10.0)
            if hasattr(anthropic, "Timeout")
            else read_timeout
        )
        client_kwargs: dict[str, Any] = {
            "api_key": api_key,
            "auth_token": None,
            "max_retries": 0,
            "timeout": timeout_cfg,
        }
        if base_url:
            client_kwargs["base_url"] = _normalize_anthropic_api_root(base_url)
        client = anthropic.Anthropic(**client_kwargs)
        self._client_cache[cache_key] = client
        return client

    def _send_messages(self, client: Any, content_blocks: list[dict[str, Any]], schema: type[T]) -> Any:
        if hasattr(client.messages, "parse"):
            try:
                return client.messages.parse(
                    model=self.model,
                    max_tokens=4096,
                    messages=[{"role": "user", "content": content_blocks}],
                    output_format=schema,
                )
            except Exception as exc:
                # Some third-party Anthropic-compatible proxies reject `output_config`; fall back to plain messages.create
                err_name = exc.__class__.__name__
                err_txt = str(exc).lower()
                if err_name == "BadRequestError" and (
                    "output_config" in err_txt or "output_format" in err_txt or "extra inputs" in err_txt
                ):
                    return client.messages.create(
                        model=self.model,
                        max_tokens=4096,
                        messages=[{"role": "user", "content": content_blocks}],
                    )
                if isinstance(exc, ValidationError):
                    return client.messages.create(
                        model=self.model,
                        max_tokens=4096,
                        messages=[{"role": "user", "content": content_blocks}],
                    )
                raise
        return client.messages.create(
            model=self.model,
            max_tokens=4096,
            messages=[{"role": "user", "content": content_blocks}],
        )

    def _call_messages(self, content_blocks: list[dict[str, Any]], schema: type[T]) -> T:
        settings = load_settings(self.config_file)
        check_budget(self.db_file, settings, kind=self.role, model=self.model)

        last_val_err: Exception | None = None
        for key_attempt in range(2):
            client = self._get_client()
            key_id = self._last_key_id
            try:
                for val_attempt in range(2):
                    resp = call_api_with_retry(
                        lambda: self._send_messages(client, content_blocks, schema),
                        provider=self.name,
                        label="Claude API",
                        auth_markers=("401", "403", "authentication"),
                        quota_markers=("429", "rate_limit", "overloaded"),
                        quota_label="rate limit",
                        server_codes=("500", "502", "503", "529"),
                    )
                    if resp is None:
                        raise AIError("Claude API returned no response")

                    mark_pooled_key_ok(self.db_file, key_id)
                    stop_reason = getattr(resp, "stop_reason", None)
                    if stop_reason == "refusal":
                        raise AIError("Claude API refused the request (stop_reason='refusal')")

                    usage = getattr(resp, "usage", None)
                    units_in = max(0, int(getattr(usage, "input_tokens", 0) or 0))
                    cache_read_in = max(
                        0, int(getattr(usage, "cache_read_input_tokens", 0) or 0)
                    )
                    cache_write_in = max(
                        0, int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
                    )
                    units_out = max(0, int(getattr(usage, "output_tokens", 0) or 0))
                    cost_usd = estimate_token_cost(
                        settings,
                        self.model,
                        units_in,
                        units_out,
                        cache_read_in=cache_read_in,
                        cache_write_in=cache_write_in,
                    )
                    total_in = units_in + cache_read_in + cache_write_in

                    record_usage(
                        self.db_file,
                        provider=self.name,
                        model=self.model,
                        kind=self.role,
                        route="api",
                        units_in=total_in,
                        units_out=units_out,
                        cost_usd=cost_usd,
                    )

                    try:
                        parsed = getattr(resp, "parsed_output", None)
                        if isinstance(parsed, schema):
                            return parsed
                        text_parts = [
                            getattr(b, "text", "")
                            for b in getattr(resp, "content", [])
                            if getattr(b, "type", "") == "text"
                        ]
                        raw_text = "\n".join(text_parts).strip()
                        if raw_text.startswith("```"):
                            lines = raw_text.splitlines()
                            if lines and lines[0].startswith("```"):
                                lines = lines[1:]
                            if lines and lines[-1].strip() == "```":
                                lines = lines[:-1]
                            raw_text = "\n".join(lines).strip()
                        return schema.model_validate_json(raw_text)
                    except ValidationError as val_exc:
                        last_val_err = val_exc
                        if val_attempt == 0:
                            check_budget(
                                self.db_file, settings, kind=self.role, model=self.model
                            )
                            continue
                        raise SchemaValidationError(
                            f"Claude API output failed schema validation after 2 attempts: {val_exc}"
                        ) from val_exc
            except (ProviderQuotaExhausted, ProviderAuthError) as exc:
                mark_pooled_key_cooldown(self.db_file, key_id, str(exc))
                if key_id is not None and key_attempt == 0:
                    continue
                raise

        raise SchemaValidationError(f"Claude API validation failed: {last_val_err}")

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[T],
        *,
        thumbnails: list[Path] | None = None,
    ) -> T:
        blocks: list[dict[str, Any]] = []
        thumb_paths = list(thumbnails or [])
        temp_thumb: Path | None = None
        try:
            if not thumb_paths and video.exists():
                info = probe_video(video)
                temp_thumb = video.parent / f".tmp_thumb_{video.stem}.jpg"
                extract_thumbnail(video, max(0.0, info.duration_s / 2.0), temp_thumb)
                thumb_paths = [temp_thumb]

            for idx, tpath in enumerate(thumb_paths, start=1):
                if not tpath.exists():
                    continue
                b64_data = base64.standard_b64encode(tpath.read_bytes()).decode("ascii")
                blocks.append(
                    {
                        "type": "text",
                        "text": f"Shot #{idx} ({tpath.name}):",
                    }
                )
                blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": b64_data,
                        },
                    }
                )
            blocks.append(
                {
                    "type": "text",
                    "text": f"{prompt}\nTrả về duy nhất 1 JSON object khớp schema: {schema.model_json_schema()}",
                }
            )
            return self._call_messages(blocks, schema)
        finally:
            if temp_thumb is not None:
                temp_thumb.unlink(missing_ok=True)

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        blocks = [
            {
                "type": "text",
                "text": f"{prompt}\nTrả về duy nhất 1 JSON object khớp schema: {schema.model_json_schema()}",
            }
        ]
        return self._call_messages(blocks, schema)
