"""Real localhost HTTP server + real SQLite tests for HTTP 402 paid-provider cooldown and vision precheck (no mocks)."""
from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from support.db import make_paths
from support.http import LoopbackRequest, loopback_server
from support.media import copy_rea_clip1, sample_clip
from videocreator.ai.base import AIError, ProviderQuotaExhausted
from videocreator.ai.claude import CLAUDE_THIRD_PARTY_KEY_NAME, ClaudeAPIProvider
from videocreator.ai.quota import clear_provider_rest, is_provider_resting, mark_provider_resting
from videocreator.ai.retry import PAYMENT_REST_S
from videocreator.ai.router import RoutedProvider
from videocreator.config import load_settings, save_settings
from videocreator.db import query_one
from videocreator.jobs import JobRegistry, QuotaWaitRequested, enqueue_job, run_one_job
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.analyse import analyse_trend_item
from videocreator.trends.base import TrendItem
from videocreator.trends.links import run_analyse_trend_job
from videocreator.trends.scan import upsert_trend_item

pytestmark = pytest.mark.local

CLIP_SHORT_6S = sample_clip("clip1")


class _SampleSchema(BaseModel):
    status: str


@contextmanager
def _anthropic_status_server(
    *, status_code: int, payload: dict[str, Any]
) -> Iterator[tuple[str, list[tuple[str, str]]]]:
    seen_posts: list[tuple[str, str]] = []

    def _handle_messages(req: LoopbackRequest) -> tuple[int, dict[str, Any]]:
        hdrs = {k.lower(): v for k, v in req.headers.items()}
        key = str(
            hdrs.get("x-api-key")
            or str(hdrs.get("authorization") or "").removeprefix("Bearer ").strip()
        )
        seen_posts.append((req.raw_path, key))
        return status_code, payload

    with loopback_server({("POST", "/v1/messages"): _handle_messages}) as (base_url, _counts):
        yield f"{base_url}/v1", seen_posts


def _configure_third_party_claude(tmp_path: Path, base_url: str) -> tuple[AppPaths, SecretsStore]:
    paths = make_paths(tmp_path)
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
    with _anthropic_status_server(status_code=402, payload=payload_402) as (base_url, seen_posts):
        paths, secrets = _configure_third_party_claude(tmp_path, base_url)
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
        assert seen_posts == [("/v1/messages", "sk-3p-out-of-credit-test")]


def test_routed_vision_provider_marks_claude_api_resting_two_hours_on_402(tmp_path: Path) -> None:
    payload_402 = {
        "type": "error",
        "error": {
            "type": "insufficient_balance",
            "message": "insufficient balance",
        },
    }
    with _anthropic_status_server(status_code=402, payload=payload_402) as (base_url, seen_posts):
        paths, _secrets = _configure_third_party_claude(tmp_path, base_url)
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
        assert len(seen_posts) == 1


def test_http_413_with_402_inside_request_id_does_not_rest_provider(tmp_path: Path) -> None:
    payload_413 = {
        "type": "error",
        "error": {
            "type": "invalid_request_error",
            "message": "Payload exceeds maximum size (request_id=ab402cd)",
        },
    }
    with _anthropic_status_server(status_code=413, payload=payload_413) as (base_url, seen_posts):
        paths, _secrets = _configure_third_party_claude(tmp_path, base_url)
        router = RoutedProvider(paths, "vision")

        with pytest.raises(AIError) as exc_info:
            router.generate_json("Analyse short video", _SampleSchema)

        assert not isinstance(exc_info.value, ProviderQuotaExhausted)
        resting, until_ts = is_provider_resting(paths.db_file, "claude_api")
        assert resting is False
        assert until_ts is None
        assert len(seen_posts) == 1


def _seed_trend_item(db_file: Path, *, ext_id: str) -> int:
    return upsert_trend_item(
        db_file,
        TrendItem(
            source="tiktok",
            external_id=ext_id,
            url=f"https://www.tiktok.com/@creator/video/{ext_id}",
            author="@creator",
            caption="Mẹo dựng video ngắn giữ chân 3 giây đầu",
            published_at=datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc),
            metrics={"views": 220000, "likes": 8100},
        ),
    )


def test_routed_provider_rest_seconds_only_when_every_provider_is_resting(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)

    cfg = load_settings(paths.config_file)
    cfg.ai.routes.vision = ["claude_api"]
    save_settings(paths.config_file, cfg)

    # 1. Single provider resting 2h -> returns ~7200s
    mark_provider_resting(
        paths.db_file,
        "claude_api",
        duration_s=PAYMENT_REST_S,
        error_msg="Claude API payment required: 402 insufficient balance",
    )
    wait_single = RoutedProvider(paths, "vision").rest_seconds()
    assert wait_single is not None
    assert abs(wait_single - PAYMENT_REST_S) <= 60

    # 2. Second provider in route is free -> None
    cfg.ai.routes.vision = ["claude_api", "claude_cli"]
    save_settings(paths.config_file, cfg)
    assert RoutedProvider(paths, "vision").rest_seconds() is None

    # 3. No provider resting -> None
    clear_provider_rest(paths.db_file, "claude_api")
    cfg.ai.routes.vision = ["claude_api"]
    save_settings(paths.config_file, cfg)
    assert RoutedProvider(paths, "vision").rest_seconds() is None


def test_analyse_trend_item_waits_for_vision_provider_before_downloading(tmp_path: Path) -> None:
    paths, _secrets = _configure_third_party_claude(tmp_path, "https://proxy.example.com/v1")
    mark_provider_resting(
        paths.db_file,
        "claude_api",
        duration_s=PAYMENT_REST_S,
        error_msg="Claude API payment required: 402 insufficient balance",
    )
    tid = _seed_trend_item(paths.db_file, ext_id="vision_rest_1")

    download_calls: list[tuple[str, Path]] = []

    def _recording_downloader(url: str, dest: Path) -> bool:
        download_calls.append((url, dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CLIP_SHORT_6S, dest)
        return True

    with pytest.raises(QuotaWaitRequested) as exc_info:
        analyse_trend_item(
            paths,
            tid,
            downloader_fn=_recording_downloader,
            decompose_fn=lambda _mp4, out_dir: copy_rea_clip1(out_dir),
            transcribe_fn=lambda _p: [],
        )

    assert "AI nhìn ảnh (vision) đang tạm nghỉ" in str(exc_info.value)
    assert abs(int(exc_info.value.retry_after_s) - PAYMENT_REST_S) <= 60
    assert download_calls == []

    ref_count_row = query_one(paths.db_file, "SELECT COUNT(*) AS c FROM reference_videos")
    assert ref_count_row is not None and int(ref_count_row["c"]) == 0
    assert not (paths.media_dir / f"reference/rea_{tid}").exists()


def test_run_analyse_trend_job_parks_in_waiting_quota_when_vision_is_resting(tmp_path: Path) -> None:
    paths, _secrets = _configure_third_party_claude(tmp_path, "https://proxy.example.com/v1")
    mark_provider_resting(
        paths.db_file,
        "claude_api",
        duration_s=PAYMENT_REST_S,
        error_msg="Claude API payment required: 402 insufficient balance",
    )
    tid = _seed_trend_item(paths.db_file, ext_id="vision_rest_job_1")

    registry = JobRegistry()
    registry.register("analyse_trend", lambda ref_id: run_analyse_trend_job(paths, int(ref_id or 0)))
    job_id = enqueue_job(paths.db_file, "analyse_trend", ref_id=tid, registry=registry)

    before_dt = datetime.now(timezone.utc)
    processed = asyncio.run(run_one_job(paths.db_file, registry=registry))
    after_dt = datetime.now(timezone.utc)
    assert processed is True

    job_row = query_one(
        paths.db_file,
        "SELECT status, attempts, wake_after, step FROM jobs WHERE id = ?",
        (job_id,),
    )
    assert job_row is not None
    assert job_row["status"] == "waiting_quota"
    assert int(job_row["attempts"]) == 0
    assert job_row["wake_after"] is not None
    wake_dt = datetime.fromisoformat(str(job_row["wake_after"]).replace("Z", "+00:00"))
    assert abs((wake_dt - before_dt).total_seconds() - PAYMENT_REST_S) <= 60
    assert abs((wake_dt - after_dt).total_seconds() - PAYMENT_REST_S) <= 60
    assert str(job_row["step"]).startswith("Tạm chờ hạn mức: AI nhìn ảnh")

    trend_row = query_one(
        paths.db_file,
        "SELECT analysis_status, COALESCE(analysis_attempts, 0) AS analysis_attempts FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert trend_row is not None
    assert trend_row["analysis_status"] == "queued"
    assert int(trend_row["analysis_attempts"]) == 0
    ref_count_row = query_one(paths.db_file, "SELECT COUNT(*) AS c FROM reference_videos")
    assert ref_count_row is not None and int(ref_count_row["c"]) == 0
