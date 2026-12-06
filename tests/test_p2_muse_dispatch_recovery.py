"""Real SQLite + FakeMuseGatewayServer (no mocks) tests for Muse R1-R3 dispatch recovery."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.config import load_settings, save_settings
from videocreator.db import migrate
from videocreator.muse_gateway.client import MuseGatewayClient
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.muse_gateway.errors import MuseGatewayError, MuseNotFound
from videocreator.muse_gateway.store import create_muse_task, get_muse_task
from videocreator.paths import AppPaths

pytestmark = pytest.mark.local


def _init_paths_for_fake(tmp_path: Path, base_url: str, *, max_attempts: int = 3) -> AppPaths:
    paths = AppPaths(tmp_path / "app_data")
    paths.ensure_dirs()
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.muse_gateway.enabled = True
    cfg.muse_gateway.mode = "local_sidecar"
    cfg.muse_gateway.base_url = base_url
    cfg.muse_gateway.max_parallel = 4
    cfg.muse_gateway.renders_per_account = 2
    cfg.muse_gateway.max_attempts = max_attempts
    cfg.muse_gateway.use_webhook = False
    save_settings(paths.config_file, cfg)
    return paths


def test_get_task_missing_raises_muse_not_found_subclass(tmp_path: Path) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        cfg = load_settings(paths.config_file).muse_gateway
        client = MuseGatewayClient(cfg)

        with pytest.raises(MuseNotFound) as exc_info:
            client.get_task("gw-missing")
        assert isinstance(exc_info.value, MuseGatewayError)
        assert "404" in str(exc_info.value)


def test_evicted_404_task_is_resubmitted_with_incremented_attempt_in_same_tick(
    tmp_path: Path,
) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        task = create_muse_task(
            paths.db_file,
            workspace_id=1,
            kind="video",
            prompt="Cận cảnh trang sức bạc trên bàn gỗ ấm",
        )
        tid = int(task["id"])

        tick1 = run_muse_dispatcher_tick(paths)
        assert tick1["submitted_now"] == 1
        sub1 = get_muse_task(paths.db_file, tid)
        assert sub1 is not None
        assert sub1["status"] == "submitted"
        old_gw_id = str(sub1["gateway_task_id"])
        assert old_gw_id in gw.state.tasks

        # Simulate gateway restart / eviction from the 500-task history ring
        del gw.state.tasks[old_gw_id]

        tick2 = run_muse_dispatcher_tick(paths)
        assert tick2["submitted_now"] == 1
        sub2 = get_muse_task(paths.db_file, tid)
        assert sub2 is not None
        assert sub2["status"] == "submitted"
        assert int(sub2["attempt"]) == 1
        assert str(sub2["gateway_task_id"]) != old_gw_id
        assert len(gw.state.submitted_payloads) == 2
        assert str(gw.state.submitted_payloads[-1]["idempotency_key"]).endswith("-a1")
