"use client";

import React, { useEffect, useRef, useState } from "react";
import { AlertCircle, Ban, CheckCircle2, Clock, Loader2, X } from "lucide-react";
import { apiFetch, JobRecord } from "@/lib/api";
import {
  classifyJobDisplay,
  computeJobElapsedSeconds,
  formatElapsedSeconds,
} from "@/app/trends/readiness-utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface QueueSnapshotEventDetail {
  recent_jobs?: JobRecord[];
}

interface UseJobProgressOptions {
  onCompleted?: (job: JobRecord) => void;
  onFailed?: (job: JobRecord) => void;
  onStepChange?: (job: JobRecord) => void;
}

export function useJobProgress(
  activeJobId: number | null,
  options: UseJobProgressOptions = {}
) {
  const [job, setJob] = useState<JobRecord | null>(null);
  const optsRef = useRef(options);
  optsRef.current = options;
  const terminalNotifiedRef = useRef<string>("");
  const prevStepRef = useRef<string>("");

  useEffect(() => {
    if (!activeJobId) {
      setJob(null);
      terminalNotifiedRef.current = "";
      prevStepRef.current = "";
      return;
    }

    let cancelled = false;
    let isTerminal = false;
    let inFlight = false;
    let lastSseAt = 0;
    let timer: ReturnType<typeof setInterval> | null = null;

    const stopPolling = () => {
      if (timer !== null) {
        clearInterval(timer);
        timer = null;
      }
    };

    const applyUpdate = (next: JobRecord) => {
      if (cancelled || next.id !== activeJobId) return;
      setJob(next);

      if (next.step && next.step !== prevStepRef.current) {
        prevStepRef.current = next.step;
        optsRef.current.onStepChange?.(next);
      }

      const terminalKey = `${next.id}:${next.status}`;
      if (next.status === "done" || next.status === "failed") {
        isTerminal = true;
        stopPolling();
        if (terminalNotifiedRef.current !== terminalKey) {
          terminalNotifiedRef.current = terminalKey;
          if (next.status === "done") {
            optsRef.current.onCompleted?.(next);
          } else {
            optsRef.current.onFailed?.(next);
          }
        }
      }
    };

    const handleSseSnapshot = (ev: Event) => {
      const detail = (ev as CustomEvent<QueueSnapshotEventDetail>).detail;
      const found = detail?.recent_jobs?.find((j) => j.id === activeJobId);
      if (found) {
        lastSseAt = Date.now();
        applyUpdate(found);
      }
    };

    const pollOnce = async () => {
      if (cancelled || isTerminal || inFlight) return;
      inFlight = true;
      try {
        const res = await apiFetch<{ job: JobRecord }>(
          `/api/v1/jobs/${activeJobId}`
        );
        if (res?.job) applyUpdate(res.job);
      } catch {
        // Ignore transient polling failures
      } finally {
        inFlight = false;
      }
    };

    window.addEventListener("vc:queue-snapshot", handleSseSnapshot);
    void pollOnce();
    timer = setInterval(() => {
      if (isTerminal) {
        stopPolling();
        return;
      }
      // Prefer SSE updates; fall back to HTTP poll only when SSE has been quiet.
      if (Date.now() - lastSseAt < 3000) return;
      void pollOnce();
    }, 2000);

    return () => {
      cancelled = true;
      window.removeEventListener("vc:queue-snapshot", handleSseSnapshot);
      stopPolling();
    };
  }, [activeJobId]);

  const isRunning = Boolean(
    activeJobId &&
      (!job ||
        job.status === "queued" ||
        job.status === "running" ||
        job.status === "waiting_quota")
  );

  return { job, isRunning };
}

const STATUS_LABEL_VI: Record<string, string> = {
  queued: "Đang chờ tới lượt",
  running: "Đang xử lý",
  waiting_quota: "Tạm chờ hạn mức AI",
  done: "Hoàn tất",
  failed: "Gặp lỗi",
};

export function JobProgressBanner({
  job,
  jobId,
  label,
  onDismiss,
  onCancel,
}: {
  job: JobRecord | null;
  jobId: number | null;
  label?: string;
  onDismiss?: () => void;
  onCancel?: (jobId: number) => void | Promise<void>;
}) {
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [cancelling, setCancelling] = useState(false);

  const status = job?.status || "queued";
  const isActive =
    Boolean(jobId) &&
    (status === "queued" || status === "running" || status === "waiting_quota");

  useEffect(() => {
    if (!isActive) return;
    setNowMs(Date.now());
    const t = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(t);
  }, [isActive]);

  if (!jobId) return null;

  const info = job ? classifyJobDisplay(job) : null;
  const isDone = status === "done";
  const isDoneWithWarning =
    isDone && (info?.tone === "amber" || info?.tone === "rose");
  const isDoneZeroFailure = isDone && info?.tone === "rose";
  const isCancelled = Boolean(info?.isCancelled);
  const isFailed = status === "failed" && !isCancelled;
  const canCancel = Boolean(
    onCancel && (status === "queued" || status === "waiting_quota")
  );

  const pct = isDone
    ? 100
    : Math.max(4, Math.min(99, Math.round((job?.progress || 0.04) * 100)));

  const stepText =
    info?.stepText ||
    (status === "queued"
      ? "Tác vụ đã vào hàng đợi xử lý nền..."
      : status === "done"
        ? "Tác vụ đã hoàn tất."
        : "Hệ thống đang xử lý...");

  const laneLabel = job?.lane === "io" ? "Tải & đăng" : "Xử lý video";
  const elapsedSec = computeJobElapsedSeconds(job, nowMs);

  const handleCancel = async () => {
    if (!onCancel || cancelling) return;
    setCancelling(true);
    try {
      await onCancel(jobId);
    } finally {
      setCancelling(false);
    }
  };

  return (
    <div
      className={`rounded-[13px] border px-4 py-3 text-[13px] space-y-2 ${
        isFailed || isDoneZeroFailure
          ? "bg-[var(--st-rose-bg)] border-[var(--st-rose-bd)] text-[var(--st-rose-tx)]"
          : isDoneWithWarning
            ? "bg-[var(--st-amber-bg)] border-[var(--st-amber-bd)] text-[var(--st-amber-tx)]"
            : isCancelled
              ? "bg-[var(--bg-elevated)] border-[var(--border-strong)] text-[var(--text-secondary)]"
              : isDone
                ? "bg-[var(--st-emerald-bg)] border-[var(--st-emerald-bd)] text-[var(--st-emerald-tx)]"
                : "bg-[var(--bg-card)] border-[var(--c-bd)] text-[var(--text-primary)] shadow-[var(--shadow-sm)]"
      }`}
    >
      <span role="status" aria-live="polite" className="sr-only">
        {isCancelled ? "Đã hủy" : STATUS_LABEL_VI[status] || status}: {stepText}
      </span>
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex flex-wrap items-center gap-2 font-semibold">
          {isFailed || isDoneWithWarning ? (
            <AlertCircle className="w-4 h-4 shrink-0" />
          ) : isCancelled ? (
            <Ban className="w-4 h-4 shrink-0" />
          ) : isDone ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <Loader2 className="w-4 h-4 text-[var(--c-icon)] animate-spin shrink-0" />
          )}
          <Badge
            tone={
              isFailed || isDoneZeroFailure
                ? "rose"
                : isDoneWithWarning
                  ? "amber"
                  : isCancelled
                    ? "neutral"
                    : isDone
                      ? "emerald"
                      : "cluster"
            }
            className="tabular-nums"
          >
            {isCancelled
              ? "Đã hủy"
              : isDoneWithWarning && info
                ? info.badgeLabel
                : `${STATUS_LABEL_VI[status] || status} • ${pct}%`}
          </Badge>
          <span>
            {label ? `${label} • ` : ""}Tác vụ #{jobId} ({laneLabel})
          </span>
          {elapsedSec !== null && (
            <Badge tone="neutral" className="tabular-nums">
              <Clock className="w-3 h-3" /> {formatElapsedSeconds(elapsedSec)}
            </Badge>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {canCancel && (
            <Button
              type="button"
              size="sm"
              variant="danger"
              disabled={cancelling}
              onClick={() => void handleCancel()}
            >
              {cancelling ? "Đang hủy..." : "Hủy tác vụ"}
            </Button>
          )}
          {(isDone || isFailed || isCancelled) && onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label="Ẩn thanh tiến trình"
              className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      <div
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        className="w-full h-2 rounded-full bg-[var(--bg-elevated)] overflow-hidden"
      >
        <div
          className={`h-full transition-all duration-300 ${
            isFailed || isDoneZeroFailure
              ? "bg-rose-500"
              : isDoneWithWarning
                ? "bg-amber-500"
                : isCancelled
                  ? "bg-slate-400"
                  : isDone
                    ? "bg-emerald-500"
                    : "bg-[var(--c-solid)]"
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="text-[12.5px] text-[var(--text-secondary)] flex flex-wrap justify-between gap-2">
        <span>{stepText}</span>
        {isFailed && job?.error && (
          <span className="text-[var(--st-rose-tx)] font-semibold">
            {job.error}
          </span>
        )}
      </div>

      {isDone && job?.log_tail && job.log_tail !== stepText && (
        <div className="text-[12px] text-[var(--text-muted)] border-t border-[var(--border-subtle)] pt-1.5 break-words">
          {job.log_tail}
        </div>
      )}
    </div>
  );
}
