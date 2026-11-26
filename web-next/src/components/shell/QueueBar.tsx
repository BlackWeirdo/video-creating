"use client";

import * as React from "react";
import { useTheme } from "next-themes";
import {
  Activity,
  ChevronDown,
  ChevronUp,
  Clock,
  ListChecks,
  Monitor,
  Moon,
  Pause,
  Play,
  Sun,
  Terminal,
  XCircle,
} from "lucide-react";
import { JobRecord, QueueSummary } from "@/lib/api";
import {
  JOB_KIND_LABELS,
  classifyJobDisplay,
  computeJobElapsedSeconds,
  formatElapsedSeconds,
} from "@/app/trends/readiness-utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);

  React.useEffect(() => {
    setMounted(true);
  }, []);

  const current = mounted ? theme || "system" : "system";
  const modes = [
    { key: "light", label: "Sáng", icon: Sun },
    { key: "dark", label: "Tối", icon: Moon },
    { key: "system", label: "Hệ thống", icon: Monitor },
  ] as const;

  return (
    <div
      role="group"
      aria-label="Chế độ giao diện Sáng hoặc Tối"
      className="inline-flex items-center gap-0.5 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5"
    >
      {modes.map((m) => {
        const Icon = m.icon;
        const active = current === m.key;
        return (
          <button
            key={m.key}
            type="button"
            onClick={() => setTheme(m.key)}
            className={cn(
              "inline-flex min-h-[29px] items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[12px] font-medium transition-colors cursor-pointer",
              active
                ? "bg-[var(--bg-card)] text-[var(--text-primary)] font-semibold shadow-[var(--shadow-sm)]"
                : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            )}
          >
            <Icon className="w-3.5 h-3.5" />
            <span>{m.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function QueueBar({
  queue,
  recentJobs,
  showLogs,
  logLines,
  onTogglePause,
  onToggleLogs,
  onCancelJob,
}: {
  queue: QueueSummary | null;
  recentJobs: JobRecord[];
  showLogs: boolean;
  logLines: string[];
  onTogglePause: () => void;
  onToggleLogs: () => void;
  onCancelJob?: (jobId: number) => void | Promise<void>;
}) {
  const [showJobsDrawer, setShowJobsDrawer] = React.useState(false);
  const [cancellingId, setCancellingId] = React.useState<number | null>(null);
  const [nowMs, setNowMs] = React.useState<number>(() => Date.now());

  const ioRunning = queue?.by_lane?.io?.running || 0;
  const computeRunning = queue?.by_lane?.compute?.running || 0;
  const totalQueued =
    (queue?.by_lane?.io?.queued || 0) + (queue?.by_lane?.compute?.queued || 0);

  const hasActiveJobs =
    ioRunning > 0 ||
    computeRunning > 0 ||
    recentJobs.some((j) => j.status === "running" || j.status === "queued");

  React.useEffect(() => {
    if (!hasActiveJobs && !showJobsDrawer) return;
    setNowMs(Date.now());
    const t = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(t);
  }, [hasActiveJobs, showJobsDrawer]);

  const latestJob =
    recentJobs.find((j) => j.status === "running") ||
    recentJobs.find((j) => j.status === "queued") ||
    recentJobs[0];

  const latestInfo = latestJob ? classifyJobDisplay(latestJob) : null;
  const latestKindLabel = latestJob
    ? JOB_KIND_LABELS[latestJob.kind] || latestJob.kind
    : "";
  const latestElapsed = latestJob
    ? computeJobElapsedSeconds(latestJob, nowMs)
    : null;

  const topTenJobs = recentJobs.slice(0, 10);

  const handleCancel = async (jobId: number) => {
    if (!onCancelJob || cancellingId === jobId) return;
    setCancellingId(jobId);
    try {
      await onCancelJob(jobId);
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <footer
      aria-label="Trạng thái tiến trình nền"
      className="sticky bottom-0 z-20 border-t border-[var(--border-subtle)] bg-[var(--bg-sidebar)]/94 backdrop-blur-md px-5 py-2"
    >
      <div className="flex items-center justify-between gap-3 text-[12.5px]">
        <div className="flex items-center gap-2 min-w-0 overflow-hidden">
          <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--text-primary)] shrink-0">
            <Activity className="w-3.5 h-3.5 text-[var(--c-icon)]" />
            <span>Tiến trình nền:</span>
          </span>
          <span className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-[12px] whitespace-nowrap shrink-0 tabular-nums">
            Đang tải / đăng:{" "}
            <strong className="text-[var(--c-produce-icon)]">{ioRunning}</strong>
          </span>
          <span className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-[12px] whitespace-nowrap shrink-0 tabular-nums">
            Đang xử lý video:{" "}
            <strong className="text-[var(--c-icon)]">{computeRunning}</strong>
          </span>
          <span className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-[12px] whitespace-nowrap shrink-0 tabular-nums">
            Đang chờ: <strong>{totalQueued}</strong>
          </span>

          {latestJob && latestInfo && (
            <button
              type="button"
              onClick={() => setShowJobsDrawer((v) => !v)}
              title="Bấm để xem 10 tác vụ gần nhất"
              className="inline-flex items-center gap-1.5 min-w-0 truncate rounded-[8px] px-2 py-0.5 text-[12px] text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
            >
              <Badge tone={latestInfo.tone} className="text-[11px] px-2 py-0">
                {latestInfo.badgeLabel}
              </Badge>
              <span className="truncate">
                #{latestJob.id} ({latestKindLabel}) — {latestInfo.stepText}
              </span>
              {latestElapsed !== null && (
                <span className="text-[11px] tabular-nums shrink-0 opacity-80">
                  ({formatElapsedSeconds(latestElapsed)})
                </span>
              )}
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <Button
            type="button"
            size="sm"
            variant={showJobsDrawer ? "primary" : "secondary"}
            onClick={() => setShowJobsDrawer((v) => !v)}
          >
            <ListChecks className="w-3.5 h-3.5" /> Tác vụ ({topTenJobs.length})
            {showJobsDrawer ? (
              <ChevronDown className="w-3.5 h-3.5" />
            ) : (
              <ChevronUp className="w-3.5 h-3.5" />
            )}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={queue?.paused ? "emerald" : "amber"}
            onClick={onTogglePause}
          >
            {queue?.paused ? (
              <>
                <Play className="w-3.5 h-3.5" /> Chạy tiếp
              </>
            ) : (
              <>
                <Pause className="w-3.5 h-3.5" /> Tạm dừng
              </>
            )}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={onToggleLogs}
          >
            <Terminal className="w-3.5 h-3.5" /> Nhật ký{" "}
            {showLogs ? "(Ẩn)" : ""}
          </Button>
        </div>
      </div>

      {showJobsDrawer && (
        <div
          aria-label="Danh sách 10 tác vụ gần nhất"
          className="mt-2 max-h-60 overflow-y-auto rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-card)] p-2.5 space-y-1.5 shadow-[var(--shadow-md)]"
        >
          <div className="flex items-center justify-between px-1 pb-1 border-b border-[var(--border-subtle)] text-[12px] font-semibold text-[var(--text-primary)]">
            <span>10 tác vụ gần nhất</span>
            <span className="text-[11.5px] font-normal text-[var(--text-muted)]">
              Cập nhật tự động qua SSE
            </span>
          </div>
          {topTenJobs.length === 0 ? (
            <div className="text-[12px] text-[var(--text-muted)] px-1 py-2">
              Chưa có tác vụ nào.
            </div>
          ) : (
            topTenJobs.map((j) => {
              const info = classifyJobDisplay(j);
              const kindLabel = JOB_KIND_LABELS[j.kind] || j.kind;
              const elapsed = computeJobElapsedSeconds(j, nowMs);
              const pct = Math.max(
                0,
                Math.min(100, Math.round((j.progress || 0) * 100))
              );
              return (
                <div
                  key={j.id}
                  className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-2 text-[12px] space-y-1"
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2 min-w-0">
                      <Badge tone={info.tone} className="text-[11px] px-2 py-0">
                        {info.badgeLabel}
                      </Badge>
                      <span className="font-semibold text-[var(--text-primary)]">
                        #{j.id} {kindLabel}
                      </span>
                      {elapsed !== null && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-[var(--text-muted)] tabular-nums">
                          <Clock className="w-3 h-3" />
                          {formatElapsedSeconds(elapsed)}
                        </span>
                      )}
                    </div>
                    {info.canCancel && onCancelJob && (
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        disabled={cancellingId === j.id}
                        onClick={() => void handleCancel(j.id)}
                        className="min-h-[26px] px-2 py-0.5 text-[11.5px]"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        {cancellingId === j.id ? "Đang hủy..." : "Hủy"}
                      </Button>
                    )}
                  </div>
                  <div className="text-[11.5px] text-[var(--text-secondary)] truncate">
                    {info.stepText}
                  </div>
                  {j.status === "running" && (
                    <div className="w-full h-1.5 rounded-full bg-[var(--bg-card)] overflow-hidden">
                      <div
                        className="h-full bg-[var(--c-solid)] transition-all duration-300"
                        style={{ width: `${Math.max(5, pct)}%` }}
                      />
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {showLogs && (
        <div className="mt-2 max-h-44 overflow-y-auto rounded-[9px] border border-[var(--border-strong)] bg-[var(--bg-input)] p-3 font-mono text-[11.5px] text-[var(--text-secondary)] space-y-0.5">
          {logLines.length === 0 ? (
            <div className="text-[var(--text-muted)]">
              Chưa có dòng nhật ký nào.
            </div>
          ) : (
            logLines.map((line, i) => (
              <div key={i} className="whitespace-pre-wrap break-all">
                {line}
              </div>
            ))
          )}
        </div>
      )}
    </footer>
  );
}
