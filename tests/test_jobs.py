"""Real SQLite job queue, worker execution, and crash recovery tests (no mocks)."""
from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from videocreator.ai.quota import mark_provider_resting
from videocreator.db import DEFAULT_MIGRATIONS_DIR, execute, get_conn, get_user_version, migrate, query_one
from videocreator.job_store import (
    claim_next_queued_job,
    complete_job,
    recover_interrupted_jobs,
    requeue_waiting_quota_jobs,
    retry_failed_job,
    update_job_progress,
    wake_expired_quota_jobs,
)
from videocreator.jobs import JobRegistry, JobWorker, QuotaWaitRequested, enqueue_job, run_one_job

pytestmark = pytest.mark.local


def test_job_worker_executes_and_recovers_after_crash(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    # Insert a job stuck in 'running' as if the process crashed mid-execution
    crashed_job_id = execute(
        db_file,
        "INSERT INTO jobs (kind, ref_id, status, started_at) VALUES ('sample_work', 42, 'running', '2026-11-13T01:00:00Z')",
    )
    second_job_id = enqueue_job(db_file, "sample_work", ref_id=99)

    processed_refs: list[int | None] = []
    registry = JobRegistry()

    def _handler(ref_id: int | None) -> str:
        processed_refs.append(ref_id)
        return f"completed ref={ref_id}"

    registry.register("sample_work", _handler)

    async def _run() -> None:
        recovered = recover_interrupted_jobs(db_file)
        assert recovered == 1

        worker = JobWorker(db_file, registry=registry, poll_interval_s=0.05)
        worker.start()
        try:
            for _ in range(200):
                row1 = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (crashed_job_id,))
                row2 = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (second_job_id,))
                if row1 and row2 and row1["status"] == "done" and row2["status"] == "done":
                    break
                await asyncio.sleep(0.05)
        finally:
            await worker.stop()

    asyncio.run(_run())

    assert sorted(processed_refs) == [42, 99]
    j1 = query_one(db_file, "SELECT status, log_tail, finished_at FROM jobs WHERE id = ?", (crashed_job_id,))
    j2 = query_one(db_file, "SELECT status, log_tail, finished_at FROM jobs WHERE id = ?", (second_job_id,))
    assert j1 is not None and j1["status"] == "done" and j1["finished_at"] is not None
    assert j2 is not None and j2["status"] == "done" and "completed ref=99" in str(j2["log_tail"])


def test_job_waiting_quota_and_failure_states(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    registry = JobRegistry()
    attempts = 0

    def _quota_handler(ref_id: int | None) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise QuotaWaitRequested("claude_cli resting until 12:00Z")
        return "ok after quota reset"

    registry.register("ai_plan", _quota_handler)
    job_id = enqueue_job(db_file, "ai_plan", ref_id=7)

    asyncio.run(run_one_job(db_file, registry=registry))
    row = query_one(db_file, "SELECT status, error FROM jobs WHERE id = ?", (job_id,))
    assert row is not None
    assert row["status"] == "waiting_quota"
    assert "claude_cli" in str(row["error"])

    # When quota resets, waiting_quota jobs are requeued and succeed
    requeued = requeue_waiting_quota_jobs(db_file)
    assert requeued == 1
    asyncio.run(run_one_job(db_file, registry=registry))

    row_after = query_one(db_file, "SELECT status, log_tail FROM jobs WHERE id = ?", (job_id,))
    assert row_after is not None
    assert row_after["status"] == "done"
    assert row_after["log_tail"] == "ok after quota reset"


def _add_waiting_job(db_file: Path, started_ago_s: int) -> int:
    execute(
        db_file,
        """
        INSERT INTO jobs (kind, ref_id, status, started_at)
        VALUES ('plan', 1, 'waiting_quota', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?))
        """,
        (f"-{started_ago_s} seconds",),
    )
    row = query_one(db_file, "SELECT MAX(id) AS id FROM jobs")
    assert row is not None
    return int(row["id"])


def test_wake_does_not_wait_for_gemini_when_claude_cli_is_free(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    mark_provider_resting(db_file, "gemini_api", duration_s=1800, error_msg="429 free tier")

    fresh_id = _add_waiting_job(db_file, started_ago_s=30)
    old_id = _add_waiting_job(db_file, started_ago_s=600)

    # Gemini rests, claude_cli does not: only the job past the cooldown is woken.
    assert wake_expired_quota_jobs(db_file, cooldown_s=300) == 1
    old = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (old_id,))
    fresh = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (fresh_id,))
    assert old is not None and old["status"] == "queued"
    assert fresh is not None and fresh["status"] == "waiting_quota"


def test_wake_keeps_waiting_while_claude_cli_is_resting(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    mark_provider_resting(db_file, "claude_cli", duration_s=1800, error_msg="session limit")
    job_id = _add_waiting_job(db_file, started_ago_s=3600)

    assert wake_expired_quota_jobs(db_file) == 0
    row = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "waiting_quota"


def test_wake_everything_when_no_provider_is_resting(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    _add_waiting_job(db_file, started_ago_s=1)
    _add_waiting_job(db_file, started_ago_s=1)

    assert wake_expired_quota_jobs(db_file) == 2


def test_cooldown_counts_from_entering_the_wait_not_from_start(tmp_path: Path) -> None:
    """A job that ran long (started 1 h ago) and only just began waiting must not be woken at once."""
    db_file = tmp_path / "app.db"
    migrate(db_file)
    mark_provider_resting(db_file, "gemini_api", duration_s=1800, error_msg="429 free tier")
    job_id = _add_waiting_job(db_file, started_ago_s=3600)
    execute(
        db_file,
        "UPDATE jobs SET finished_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 seconds') WHERE id = ?",
        (job_id,),
    )
    assert wake_expired_quota_jobs(db_file, cooldown_s=300) == 0

    execute(
        db_file,
        "UPDATE jobs SET finished_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-400 seconds') WHERE id = ?",
        (job_id,),
    )
    assert wake_expired_quota_jobs(db_file, cooldown_s=300) == 1


def test_waiting_quota_stamps_wait_start_and_claim_clears_it(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    registry = JobRegistry()

    def _handler(_ref_id: int | None) -> str:
        raise QuotaWaitRequested("gemini_api resting")

    registry.register("ai_plan", _handler)
    job_id = enqueue_job(db_file, "ai_plan")
    asyncio.run(run_one_job(db_file, registry=registry))
    row = query_one(db_file, "SELECT status, finished_at FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "waiting_quota" and row["finished_at"] is not None

    requeue_waiting_quota_jobs(db_file)
    claimed = claim_next_queued_job(db_file)
    assert claimed is not None and int(claimed["id"]) == job_id
    mid = query_one(db_file, "SELECT finished_at FROM jobs WHERE id = ?", (job_id,))
    assert mid is not None and mid["finished_at"] is None


def test_wake_respects_future_wake_after_without_resting_provider(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    job_id = _add_waiting_job(db_file, started_ago_s=3600)
    execute(
        db_file,
        "UPDATE jobs SET wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+1800 seconds') WHERE id = ?",
        (job_id,),
    )

    assert wake_expired_quota_jobs(db_file) == 0
    row = query_one(db_file, "SELECT status, wake_after FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "waiting_quota" and row["wake_after"] is not None


def test_wake_respects_future_wake_after_with_resting_api_provider(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    mark_provider_resting(db_file, "gemini_api", duration_s=1800, error_msg="429 free tier")
    job_id = _add_waiting_job(db_file, started_ago_s=3600)
    execute(
        db_file,
        """
        UPDATE jobs
        SET finished_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-900 seconds'),
            wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+1800 seconds')
        WHERE id = ?
        """,
        (job_id,),
    )

    assert wake_expired_quota_jobs(db_file, cooldown_s=300) == 0
    row = query_one(db_file, "SELECT status FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "waiting_quota"


def test_wake_wakes_past_wake_after_in_both_branches(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    job_free = _add_waiting_job(db_file, started_ago_s=600)
    execute(
        db_file,
        "UPDATE jobs SET wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 seconds') WHERE id = ?",
        (job_free,),
    )
    assert wake_expired_quota_jobs(db_file) == 1
    r1 = query_one(db_file, "SELECT status, wake_after FROM jobs WHERE id = ?", (job_free,))
    assert r1 is not None and r1["status"] == "queued" and r1["wake_after"] is None

    mark_provider_resting(db_file, "gemini_api", duration_s=1800, error_msg="429 free tier")
    job_resting = _add_waiting_job(db_file, started_ago_s=600)
    execute(
        db_file,
        """
        UPDATE jobs
        SET finished_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-600 seconds'),
            wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 seconds')
        WHERE id = ?
        """,
        (job_resting,),
    )
    assert wake_expired_quota_jobs(db_file, cooldown_s=300) == 1
    r2 = query_one(db_file, "SELECT status, wake_after FROM jobs WHERE id = ?", (job_resting,))
    assert r2 is not None and r2["status"] == "queued" and r2["wake_after"] is None


def test_run_one_job_records_wake_after_from_quota_wait(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    db_file = tmp_path / "app.db"
    migrate(db_file)
    registry = JobRegistry()

    def _handler(_ref_id: int | None) -> str:
        raise QuotaWaitRequested("daily download cap reached", retry_after_s=3600)

    registry.register("analyse_trend", _handler)
    job_id = enqueue_job(db_file, "analyse_trend", ref_id=123)

    before = datetime.now(timezone.utc)
    asyncio.run(run_one_job(db_file, registry=registry))
    after = datetime.now(timezone.utc)

    row = query_one(db_file, "SELECT status, wake_after FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "waiting_quota" and row["wake_after"] is not None
    wake_dt = datetime.fromisoformat(str(row["wake_after"]).replace("Z", "+00:00"))
    delta_before = (wake_dt - before).total_seconds()
    delta_after = (wake_dt - after).total_seconds()
    assert 3595 <= delta_before <= 3605
    assert 3595 <= delta_after <= 3605


def test_retry_failed_job_clears_wake_after(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)
    job_id = _add_waiting_job(db_file, started_ago_s=10)
    execute(
        db_file,
        "UPDATE jobs SET wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+3600 seconds') WHERE id = ?",
        (job_id,),
    )

    retried = retry_failed_job(db_file, job_id)
    assert retried["status"] == "queued"
    assert retried["wake_after"] is None
    row = query_one(db_file, "SELECT status, wake_after FROM jobs WHERE id = ?", (job_id,))
    assert row is not None and row["status"] == "queued" and row["wake_after"] is None


def test_quota_waits_do_not_spend_crash_loop_attempts(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    job_id = enqueue_job(db_file, "analyse_trend", ref_id=451, lane="compute")
    parked_attempts: list[int] = []

    for _ in range(5):
        claimed = claim_next_queued_job(db_file, lane="compute")
        assert claimed is not None and int(claimed["id"]) == job_id
        complete_job(
            db_file,
            job_id,
            status="waiting_quota",
            error="Đã hết lượt tải video xu hướng trong ngày.",
            wake_after_s=0,
        )
        parked = query_one(db_file, "SELECT status, attempts FROM jobs WHERE id = ?", (job_id,))
        assert parked is not None and parked["status"] == "waiting_quota"
        parked_attempts.append(int(parked["attempts"]))
        assert wake_expired_quota_jobs(db_file) == 1

    claimed_sixth = claim_next_queued_job(db_file, lane="compute")
    assert claimed_sixth is not None and int(claimed_sixth["id"]) == job_id
    sixth_attempts = int(claimed_sixth["attempts"])

    recover_interrupted_jobs(db_file)
    after_recover = query_one(db_file, "SELECT status, attempts, error FROM jobs WHERE id = ?", (job_id,))
    assert after_recover is not None
    assert (
        parked_attempts == [0, 0, 0, 0, 0]
        and sixth_attempts == 1
        and after_recover["status"] == "queued"
    ), (
        f"status={after_recover['status']!r}, attempts={after_recover['attempts']}, "
        f"sixth_attempts={sixth_attempts}, parked_attempts={parked_attempts}"
    )

    # Also verify the wake_after_s=None branch returns the claimed attempt cleanly
    claimed_seventh = claim_next_queued_job(db_file, lane="compute")
    assert claimed_seventh is not None and int(claimed_seventh["attempts"]) == 2
    complete_job(
        db_file,
        job_id,
        status="waiting_quota",
        error="claude_cli resting",
        wake_after_s=None,
    )
    after_null_wake = query_one(db_file, "SELECT status, attempts FROM jobs WHERE id = ?", (job_id,))
    assert after_null_wake is not None
    assert after_null_wake["status"] == "waiting_quota" and int(after_null_wake["attempts"]) == 1


def test_migration_049_resets_inflated_attempts_for_non_terminal_jobs(tmp_path: Path) -> None:
    migs_upto_48 = tmp_path / "migs_48"
    migs_upto_48.mkdir(parents=True, exist_ok=True)
    for sql_file in sorted(DEFAULT_MIGRATIONS_DIR.glob("*.sql")):
        num = int(sql_file.name.split("_", 1)[0])
        if num <= 48:
            shutil.copy2(sql_file, migs_upto_48 / sql_file.name)

    db_file = tmp_path / "app.db"
    assert migrate(db_file, migrations_dir=migs_upto_48) == 48

    statuses = ("queued", "running", "waiting_quota", "failed", "done")
    job_ids: list[int] = []
    for idx, st in enumerate(statuses, start=1):
        jid = execute(
            db_file,
            "INSERT INTO jobs (kind, ref_id, status, lane, attempts) VALUES ('analyse_trend', ?, ?, 'compute', 20)",
            (idx, st),
        )
        job_ids.append(jid)

    ver = migrate(db_file)
    assert ver >= 49
    with get_conn(db_file) as conn:
        assert get_user_version(conn) == ver

    got_attempts = []
    for jid in job_ids:
        row = query_one(db_file, "SELECT attempts FROM jobs WHERE id = ?", (jid,))
        assert row is not None
        got_attempts.append(int(row["attempts"]))
    assert got_attempts == [0, 1, 0, 20, 20]


def test_claim_clears_previous_run_progress_and_step(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    job_id = enqueue_job(db_file, "analyse_trend", ref_id=451, lane="compute")
    first = claim_next_queued_job(db_file, lane="compute")
    assert first is not None and int(first["id"]) == job_id

    update_job_progress(db_file, job_id, progress=0.4, step="x")
    complete_job(
        db_file,
        job_id,
        status="waiting_quota",
        error="Đã hết lượt tải video xu hướng trong ngày.",
        wake_after_s=0,
    )
    assert wake_expired_quota_jobs(db_file) == 1

    second = claim_next_queued_job(db_file, lane="compute")
    assert second is not None and int(second["id"]) == job_id
    assert float(second["progress"]) == 0.0
    assert second["step"] == ""

    db_row = query_one(db_file, "SELECT progress, step FROM jobs WHERE id = ?", (job_id,))
    assert db_row is not None
    assert float(db_row["progress"]) == 0.0
    assert db_row["step"] == ""
