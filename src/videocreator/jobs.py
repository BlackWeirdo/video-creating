"""SQLite-backed dual-lane job queue and asyncio worker."""
from __future__ import annotations

import asyncio
import gc
import inspect
import logging
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from videocreator.db import get_conn, get_write_conn
from videocreator.job_store import (
    VALID_LANES,
    bind_active_job_context,
    claim_next_queued_job,
    complete_job,
    is_queue_paused,
    recover_interrupted_jobs,
    requeue_gracefully_stopped_jobs,
    reset_active_job_context,
    set_queue_paused,
    update_job_progress,
    wake_expired_quota_jobs,
)
from videocreator.workspaces import DEFAULT_WORKSPACE_ID, require_workspace

logger = logging.getLogger("videocreator.jobs")

_WAKE_LOCK = threading.Lock()
_WAKE_LISTENERS: dict[Path, list[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}
_QUOTA_WAKE_INTERVAL_S = 30.0


def _register_wake_event(db_file: Path, loop: asyncio.AbstractEventLoop, ev: asyncio.Event) -> None:
    key = db_file.resolve()
    with _WAKE_LOCK:
        _WAKE_LISTENERS.setdefault(key, []).append((loop, ev))


def _unregister_wake_event(db_file: Path, ev: asyncio.Event) -> None:
    key = db_file.resolve()
    with _WAKE_LOCK:
        items = _WAKE_LISTENERS.get(key)
        if not items:
            return
        remaining = [(lp, e) for lp, e in items if e is not ev]
        if remaining:
            _WAKE_LISTENERS[key] = remaining
        else:
            _WAKE_LISTENERS.pop(key, None)


def notify_job_queued(db_file: Path) -> None:
    """Wakes any idle JobWorker loops watching `db_file` without polling delay."""
    key = db_file.resolve()
    with _WAKE_LOCK:
        listeners = list(_WAKE_LISTENERS.get(key) or [])
    for lp, ev in listeners:
        try:
            if not lp.is_closed():
                lp.call_soon_threadsafe(ev.set)
        except RuntimeError:
            pass

JobHandler = Callable[[int | None], Any]

COMPUTE_JOB_KINDS: frozenset[str] = frozenset(
    {
        "render",
        "restyle_video",
        "revoice_video",
        "analyse",
        "analyse_trend",
        "studio",
        "localize_extract",
        "localize_render",
        "news_render",
        "novel_render",
        "podcast_render",
        "lipsync_render",
        "editor_render",
        "workflow_run",
        "muse_storyboard_assemble",
        "audio_separate",
        "whisper_asr",
        "inpaint_subtitles",
        "papercraft_render",
    }
)


def classify_job_lane(kind: str) -> str:
    return "compute" if kind in COMPUTE_JOB_KINDS else "io"


class QuotaWaitRequested(Exception):
    """Raised by a job handler when subscription quota is exhausted and policy is 'never' or 'ask'."""

    def __init__(
        self,
        reason: str = "Waiting for subscription quota",
        *,
        retry_after_s: int = 3600,
        provider_managed: bool = False,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retry_after_s = retry_after_s
        self.provider_managed = provider_managed


class JobRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, JobHandler] = {}
        self._lanes: dict[str, str] = {}

    def register(
        self, kind: str, handler: JobHandler, *, lane: str | None = None
    ) -> None:
        chosen_lane = lane if lane is not None else classify_job_lane(kind)
        if chosen_lane not in VALID_LANES:
            raise ValueError(f"Invalid job lane: {chosen_lane}")
        self._handlers[kind] = handler
        self._lanes[kind] = chosen_lane

    def get(self, kind: str) -> JobHandler | None:
        return self._handlers.get(kind)

    def get_lane(self, kind: str) -> str:
        return self._lanes.get(kind) or classify_job_lane(kind)

    def kinds(self) -> list[str]:
        return sorted(self._handlers.keys())


default_registry = JobRegistry()


PRIORITY_USER = 10  # someone is waiting for the result
PRIORITY_PINNED = 5  # a trend video the owner pasted by hand
PRIORITY_BACKGROUND = 0
# `analyse`/`describe` are footage the owner has just imported, so they also jump the trend batch.
USER_FACING_KINDS = frozenset(
    {
        "plan",
        "render",
        "replan",
        "restyle_video",
        "revoice_video",
        "studio",
        "analyse",
        "describe",
        "localize_extract",
        "localize_render",
        "news_render",
        "novel_render",
        "podcast_render",
        "lipsync_render",
        "editor_render",
        "workflow_run",
        "muse_storyboard_assemble",
        "batch_run",
        "resolve_assets",
        "papercraft_render",
    }
)


def enqueue_job(
    db_file: Path,
    kind: str,
    ref_id: int | None = None,
    *,
    priority: int | None = None,
    lane: str | None = None,
    workspace_id: int = DEFAULT_WORKSPACE_ID,
    registry: JobRegistry = default_registry,
    dedupe_active: bool = False,
) -> int:
    """Queues a job with priority and execution lane (`io` or `compute`)."""
    require_workspace(db_file, workspace_id)
    chosen_lane = lane if lane is not None else registry.get_lane(kind)
    if chosen_lane not in VALID_LANES:
        raise ValueError(f"Invalid job lane: {chosen_lane}")
    prio = (
        priority
        if priority is not None
        else (PRIORITY_USER if kind in USER_FACING_KINDS else PRIORITY_BACKGROUND)
    )
    if dedupe_active and ref_id is not None:
        with get_write_conn(db_file) as conn:
            existing = conn.execute(
                """
                SELECT id FROM jobs
                WHERE kind = ? AND ref_id = ? AND status IN ('queued', 'running')
                ORDER BY id DESC LIMIT 1
                """,
                (kind, int(ref_id)),
            ).fetchone()
            if existing is not None:
                return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO jobs (kind, ref_id, status, priority, lane, workspace_id)
                VALUES (?, ?, 'queued', ?, ?, ?)
                """,
                (kind, ref_id, prio, chosen_lane, int(workspace_id)),
            )
            job_id = int(cur.lastrowid or 0)
    else:
        with get_conn(db_file) as conn:
            cur = conn.execute(
                """
                INSERT INTO jobs (kind, ref_id, status, priority, lane, workspace_id)
                VALUES (?, ?, 'queued', ?, ?, ?)
                """,
                (kind, ref_id, prio, chosen_lane, int(workspace_id)),
            )
            job_id = int(cur.lastrowid or 0)
    notify_job_queued(db_file)
    return job_id


def get_job(db_file: Path, job_id: int) -> dict[str, Any] | None:
    with get_conn(db_file) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row is not None else None


async def run_one_job(
    db_file: Path,
    registry: JobRegistry = default_registry,
    *,
    lane: str | None = None,
    active_job_ids: set[int] | None = None,
) -> bool:
    """Claims and executes the next queued job (optionally filtered by lane) without blocking the event loop."""
    job = await asyncio.to_thread(claim_next_queued_job, db_file, lane=lane)
    if job is None:
        return False

    job_id = int(job["id"])
    kind = str(job["kind"])
    ref_id = int(job["ref_id"]) if job["ref_id"] is not None else None
    handler = registry.get(kind)
    if handler is None:
        msg = f"No handler registered for job kind '{kind}'"
        logger.error("Job %d failed: %s", job_id, msg)
        await asyncio.to_thread(complete_job, db_file, job_id, status="failed", error=msg)
        return True

    logger.info(
        "Starting job id=%d kind=%s lane=%s ref_id=%s",
        job_id,
        kind,
        job.get("lane", "io"),
        ref_id,
    )
    if active_job_ids is not None:
        active_job_ids.add(job_id)
    token = bind_active_job_context(db_file, job_id)
    try:
        if float(job.get("progress") or 0.0) <= 0.0 and not str(job.get("step") or "").strip():
            await asyncio.to_thread(
                update_job_progress, db_file, job_id, progress=0.05, step=f"Đang khởi chạy {kind}..."
            )
        if inspect.iscoroutinefunction(handler):
            result = await handler(ref_id)
        else:
            result = await asyncio.to_thread(handler, ref_id)
        log_tail = str(result)[:2000] if isinstance(result, str) else None
        await asyncio.to_thread(complete_job, db_file, job_id, status="done", log_tail=log_tail)
        logger.info("Finished job id=%d kind=%s", job_id, kind)
    except QuotaWaitRequested as exc:
        logger.warning("Job id=%d waiting for quota: %s", job_id, exc)
        wake_s = (
            None
            if exc.provider_managed or exc.retry_after_s is None
            else int(exc.retry_after_s)
        )
        await asyncio.to_thread(
            complete_job,
            db_file,
            job_id,
            status="waiting_quota",
            error=str(exc),
            wake_after_s=wake_s,
        )
    except asyncio.CancelledError:
        logger.info("Job id=%d cancelled during graceful shutdown; requeueing", job_id)
        await asyncio.to_thread(requeue_gracefully_stopped_jobs, db_file, {job_id})
        raise
    except Exception as exc:
        tb_tail = "".join(traceback.format_exception(exc))[-2000:]
        logger.error("Job id=%d kind=%s failed: %s", job_id, kind, exc)
        await asyncio.to_thread(
            complete_job,
            db_file,
            job_id,
            status="failed",
            error=str(exc)[:500],
            log_tail=tb_tail,
        )
    finally:
        if active_job_ids is not None:
            active_job_ids.discard(job_id)
        reset_active_job_context(token)
        if job.get("lane") == "compute":
            gc.collect()
    return True


class JobWorker:
    """Dual-lane background asyncio worker polling the jobs table (`io` + `compute`)."""

    def __init__(
        self,
        db_file: Path,
        registry: JobRegistry = default_registry,
        poll_interval_s: float = 0.5,
        *,
        io_concurrency: int = 4,
        compute_concurrency: int = 1,
    ) -> None:
        if io_concurrency < 1 or compute_concurrency < 1:
            raise ValueError("Worker lane concurrency must be >= 1")
        self.db_file = db_file
        self.registry = registry
        self.poll_interval_s = poll_interval_s
        self.io_concurrency = int(io_concurrency)
        self.compute_concurrency = int(compute_concurrency)
        self._stop_event = asyncio.Event()
        self._wake_event = asyncio.Event()
        # One loop task per (lane, slot index); a slot whose index exceeds the lane limit retires itself.
        self._lane_tasks: dict[str, dict[int, asyncio.Task[None]]] = {lane: {} for lane in VALID_LANES}
        self._active_executions = 0
        self._active_job_ids: set[int] = set()
        self._last_quota_wake_monotonic = 0.0

    @property
    def active_executions(self) -> int:
        return self._active_executions

    async def wait_until_idle(self, timeout_s: float = 10.0) -> bool:
        """Waits until no in-flight job handler is actively executing in this worker."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.1, timeout_s)
        while self._active_executions > 0:
            if loop.time() >= deadline:
                return False
            await asyncio.sleep(0.05)
        return True

    @property
    def is_paused(self) -> bool:
        return is_queue_paused(self.db_file)

    def pause(self) -> None:
        set_queue_paused(self.db_file, True)

    def resume(self) -> None:
        set_queue_paused(self.db_file, False)
        notify_job_queued(self.db_file)

    @property
    def _tasks(self) -> list[asyncio.Task[None]]:
        return [t for slots in self._lane_tasks.values() for t in slots.values()]

    def _lane_limit(self, lane: str) -> int:
        return self.io_concurrency if lane == "io" else self.compute_concurrency

    def _fill_lane_slots(self) -> None:
        """Starts a loop for every free slot below each lane limit; busy slots are left untouched."""
        for lane in VALID_LANES:
            slots = self._lane_tasks[lane]
            for idx in range(self._lane_limit(lane)):
                task = slots.get(idx)
                if task is None or task.done():
                    slots[idx] = asyncio.create_task(
                        self._lane_loop(lane, idx, wake_quota=(lane == "io" and idx == 0)),
                        name=f"videocreator-job-{lane}-{idx}",
                    )

    async def reconfigure(self, *, io_concurrency: int, compute_concurrency: int) -> None:
        """Applies updated lane concurrency without interrupting jobs that are already executing.

        Extra slots retire after their current job; new slots start right away."""
        self.io_concurrency = max(1, int(io_concurrency))
        self.compute_concurrency = max(1, int(compute_concurrency))
        if self._stop_event.is_set() or not any(not t.done() for t in self._tasks):
            return
        self._fill_lane_slots()
        self._wake_event.set()

    def start(self) -> None:
        if any(not t.done() for t in self._tasks):
            return
        recover_interrupted_jobs(self.db_file)
        self._stop_event.clear()
        self._wake_event.clear()
        _register_wake_event(self.db_file, asyncio.get_running_loop(), self._wake_event)
        self._lane_tasks = {lane: {} for lane in VALID_LANES}
        self._fill_lane_slots()

    async def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        _unregister_wake_event(self.db_file, self._wake_event)
        tasks = self._tasks
        if not tasks:
            return
        try:
            await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True), timeout=5.0
            )
        except asyncio.TimeoutError:
            in_flight = set(self._active_job_ids)
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if in_flight:
                await asyncio.to_thread(requeue_gracefully_stopped_jobs, self.db_file, in_flight)
        self._lane_tasks = {lane: {} for lane in VALID_LANES}

    async def _lane_loop(self, lane: str, slot_idx: int = 0, *, wake_quota: bool = False) -> None:
        while not self._stop_event.is_set() and slot_idx < self._lane_limit(lane):
            try:
                if wake_quota:
                    now_m = time.monotonic()
                    if now_m - self._last_quota_wake_monotonic >= _QUOTA_WAKE_INTERVAL_S:
                        self._last_quota_wake_monotonic = now_m
                        await asyncio.to_thread(wake_expired_quota_jobs, self.db_file)
                paused = await asyncio.to_thread(is_queue_paused, self.db_file)
                if not paused:
                    self._active_executions += 1
                    try:
                        processed = await run_one_job(
                            self.db_file,
                            self.registry,
                            lane=lane,
                            active_job_ids=self._active_job_ids,
                        )
                    finally:
                        self._active_executions = max(0, self._active_executions - 1)
                    if processed:
                        continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("Unexpected worker loop error (lane=%s): %s", lane, exc, exc_info=True)
            self._wake_event.clear()
            stop_wait = asyncio.create_task(self._stop_event.wait())
            wake_wait = asyncio.create_task(self._wake_event.wait())
            try:
                _done, pending = await asyncio.wait(
                    (stop_wait, wake_wait),
                    timeout=max(self.poll_interval_s, 1.0),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for p in pending:
                    p.cancel()
            except asyncio.CancelledError:
                stop_wait.cancel()
                wake_wait.cancel()
                raise

    def run_next_once(self, *, lane: str | None = None) -> bool:
        """Synchronous convenience wrapper for executing a single job tick in tests."""
        return asyncio.run(run_one_job(self.db_file, self.registry, lane=lane))
