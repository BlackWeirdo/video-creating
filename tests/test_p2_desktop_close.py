"""Real SQLite, JobWorker, Uvicorn server, and Windows Job Object process tests for clean desktop window close (no mocks)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient

from videocreator.__main__ import _stop_backend, wait_for_health
from videocreator.app import create_app
from videocreator.db import migrate, query_one
from videocreator.jobs import JobRegistry, JobWorker, enqueue_job
from videocreator.paths import REPO_ROOT, pick_available_port

pytestmark = pytest.mark.local


def test_create_app_sets_shutdown_complete_on_lifespan_exit(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data", start_worker=False)
    assert app.state.shutdown_complete.is_set() is False
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert app.state.shutdown_complete.is_set() is False
    assert app.state.shutdown_complete.is_set() is True


def test_stop_backend_waits_for_lifespan_to_requeue_running_job(tmp_path: Path) -> None:
    db_file = tmp_path / "data" / "app.db"
    migrate(db_file)

    registry = JobRegistry()

    def _slow_test(_ref_id: int | None) -> str:
        time.sleep(8.0)
        return "done"

    registry.register("slow_test", _slow_test, lane="compute")
    worker = JobWorker(db_file, registry=registry, poll_interval_s=0.05)
    shutdown_complete = threading.Event()

    @asynccontextmanager
    async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
        worker.start()
        try:
            yield
        finally:
            try:
                await worker.stop()
            finally:
                app.state.shutdown_complete.set()

    app = FastAPI(lifespan=_lifespan)
    app.state.shutdown_complete = shutdown_complete

    @app.get("/health")
    def _health() -> dict[str, str]:
        return {"status": "ok"}

    port = pick_available_port("127.0.0.1", 38765)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True, name="test-uvicorn-thread")
    thread.start()
    try:
        assert wait_for_health(
            f"http://127.0.0.1:{port}/health", timeout_s=15.0, server_thread=thread
        )
        job_id = enqueue_job(db_file, "slow_test", lane="compute", registry=registry)

        deadline = time.monotonic() + 5.0
        running_row = None
        while time.monotonic() < deadline:
            row = query_one(
                db_file, "SELECT status, attempts FROM jobs WHERE id = ?", (job_id,)
            )
            if row is not None and row["status"] == "running":
                running_row = row
                break
            time.sleep(0.05)
        assert running_row is not None and running_row["status"] == "running"
        assert int(running_row["attempts"]) == 1

        t0 = time.monotonic()
        _stop_backend(app, server, thread)
        elapsed_s = time.monotonic() - t0

        after_row = query_one(
            db_file, "SELECT status, attempts FROM jobs WHERE id = ?", (job_id,)
        )
        assert after_row is not None
        assert after_row["status"] == "queued"
        assert int(after_row["attempts"]) == 0
        assert 4.0 <= elapsed_s <= 12.0
    finally:
        server.should_exit = True
        thread.join(timeout=12.0)


def _run_child_spawning_grandchild(
    marker: Path, *, enable_job_object: bool
) -> subprocess.CompletedProcess[bytes]:
    src_dir = str(REPO_ROOT / "src")
    env = os.environ.copy()
    existing_py_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{src_dir}{os.pathsep}{existing_py_path}" if existing_py_path else src_dir
    )
    child_code = (
        "import os, subprocess, sys\n"
        "import videocreator.__main__ as m\n"
        "if sys.argv[2] == '1':\n"
        "    m._kill_children_with_this_process()\n"
        "    if m._WINDOWS_JOB_HANDLE is None:\n"
        "        sys.exit(2)\n"
        "subprocess.Popen([\n"
        "    sys.executable,\n"
        "    '-c',\n"
        "    \"import sys,time; time.sleep(4); open(sys.argv[1],'w').write('x')\",\n"
        "    sys.argv[1],\n"
        "])\n"
        "os._exit(0)\n"
    )
    return subprocess.run(
        [sys.executable, "-c", child_code, str(marker), "1" if enable_job_object else "0"],
        env=env,
        timeout=15.0,
        check=False,
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object only")
def test_kill_children_with_this_process_terminates_grandchild_on_os_exit(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "grandchild_marker.txt"
    proc = _run_child_spawning_grandchild(marker, enable_job_object=True)
    assert proc.returncode == 0
    time.sleep(6.0)
    assert not marker.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object only")
def test_grandchild_survives_os_exit_without_windows_job_object_control(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "orphan_control_marker.txt"
    proc = _run_child_spawning_grandchild(marker, enable_job_object=False)
    assert proc.returncode == 0
    time.sleep(6.0)
    assert marker.exists()
