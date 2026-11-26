"""Real SQLite tests for worker live reconfigure, PT-based YouTube quota day and atomic quota counting (no mocks)."""
from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from videocreator.db import migrate
from videocreator.jobs import JobRegistry, JobWorker, enqueue_job, get_job
from videocreator.trends.youtube import (
    add_youtube_quota_used,
    get_youtube_quota_used,
    next_youtube_quota_reset_utc,
    youtube_quota_day,
)

pytestmark = pytest.mark.local


def test_reconfigure_keeps_running_job_and_never_runs_it_twice(tmp_path: Path) -> None:
    db_file = tmp_path / "reconfigure.db"
    migrate(db_file)

    release = threading.Event()
    calls: list[int] = []
    calls_lock = threading.Lock()

    def _slow_compute(ref_id: int | None) -> str:
        with calls_lock:
            calls.append(int(ref_id or 0))
        release.wait(timeout=20.0)
        return "ok"

    reg = JobRegistry()
    reg.register("slow_compute", _slow_compute, lane="compute")
    reg.register("quick_compute", lambda ref: f"quick-{ref}", lane="compute")
    slow_id = enqueue_job(db_file, "slow_compute", ref_id=1, registry=reg)

    async def _run() -> None:
        worker = JobWorker(db_file, registry=reg, poll_interval_s=0.03, io_concurrency=1, compute_concurrency=1)
        worker.start()
        try:
            deadline = time.monotonic() + 5.0
            while not calls and time.monotonic() < deadline:
                await asyncio.sleep(0.03)
            assert calls == [1]

            started = time.monotonic()
            await worker.reconfigure(io_concurrency=2, compute_concurrency=2)
            assert time.monotonic() - started < 1.0, "reconfigure must not wait for in-flight jobs"

            # The new compute slot picks up other work while the slow job keeps running.
            quick_id = enqueue_job(db_file, "quick_compute", ref_id=2, registry=reg)
            deadline = time.monotonic() + 5.0
            while (get_job(db_file, quick_id) or {}).get("status") != "done" and time.monotonic() < deadline:
                await asyncio.sleep(0.03)
            assert (get_job(db_file, quick_id) or {}).get("status") == "done"
            assert (get_job(db_file, slow_id) or {}).get("status") == "running"

            # Shrinking back retires the extra slot without touching the running job.
            await worker.reconfigure(io_concurrency=1, compute_concurrency=1)
            release.set()
            deadline = time.monotonic() + 5.0
            while (get_job(db_file, slow_id) or {}).get("status") != "done" and time.monotonic() < deadline:
                await asyncio.sleep(0.03)
        finally:
            release.set()
            await worker.stop()

    asyncio.run(_run())

    slow_row = get_job(db_file, slow_id)
    assert slow_row is not None
    assert slow_row["status"] == "done"
    assert slow_row["attempts"] == 1
    assert calls == [1], f"slow job executed more than once: {calls}"


def test_youtube_quota_day_follows_pacific_midnight() -> None:
    # 01:30 UTC on Nov 26 is still Nov 25 in Pacific Time (PST, UTC-8).
    now = datetime(2026, 11, 26, 1, 30, tzinfo=timezone.utc)
    assert youtube_quota_day(now) == "2026-11-25"
    assert next_youtube_quota_reset_utc(now) == datetime(2026, 11, 26, 8, 0, tzinfo=timezone.utc)

    # Summer time (PDT, UTC-7): reset happens at 07:00 UTC.
    summer = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
    assert youtube_quota_day(summer) == "2026-07-01"
    assert next_youtube_quota_reset_utc(summer) == datetime(2026, 7, 2, 7, 0, tzinfo=timezone.utc)


def test_youtube_quota_increment_is_atomic_across_threads(tmp_path: Path) -> None:
    db_file = tmp_path / "quota.db"
    migrate(db_file)
    day = "2026-11-25"

    def _spend() -> None:
        for _ in range(25):
            add_youtube_quota_used(db_file, 1, day)

    threads = [threading.Thread(target=_spend) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert get_youtube_quota_used(db_file, day) == 200
    assert add_youtube_quota_used(db_file, 100, day) == 300
