"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Clock,
  ExternalLink,
  Flame,
  Loader2,
  Lock,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, JobRecord, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type {
  AiReadiness,
  AutoHunterStatus,
  FormatItem,
  LinkReadiness,
  RetryFailedTrendsResponse,
  ScanReadiness,
  SuggestionItem,
  TrendItem,
  TrendSourceStatus,
  WatchItem,
  WatchlistResponse,
} from "@/app/trends/types";
import { AutoTrendHunterPanel } from "@/app/trends/_components/AutoTrendHunterPanel";
import { FormatsTabPanel } from "@/app/trends/_components/FormatsTabPanel";
import { TrendSourcesGuide } from "@/app/trends/_components/TrendSourcesGuide";
import { WatchlistAndLinkPanel } from "@/app/trends/_components/WatchlistAndLinkPanel";
import { TrendItemsGrid } from "@/app/trends/_components/TrendItemsGrid";
import { JobProgressBanner, useJobProgress } from "@/components/JobProgressBanner";
import { PageHeader } from "@/components/vc/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SwitchToggle,
  TextareaBox,
} from "@/components/ui/form-controls";
import { ModalDialog } from "@/components/ui/overlays";

interface TrendsPageBundle {
  watchlist: WatchItem[];
  sources: TrendSourceStatus[];
  scanReadiness: ScanReadiness | null;
  aiReadiness: AiReadiness | null;
  linkReadiness: LinkReadiness | null;
  autoHunter: AutoHunterStatus | null;
  trends: TrendItem[];
  suggestions: SuggestionItem[];
  formats: FormatItem[];
}

export default function TrendsPage() {
  const { activeWorkspaceId } = useWorkspace();
  const [activeTab, setActiveTab] = useState<"trends" | "formats">("trends");
  const [msg, setMsg] = useState("");
  const [activeScanJobId, setActiveScanJobId] = useState<number | null>(null);
  const [retryingFailed, setRetryingFailed] = useState(false);
  const [remixTarget, setRemixTarget] = useState<TrendItem | null>(null);
  const [remixPrompt, setRemixPrompt] = useState("");
  const [remixConsent, setRemixConsent] = useState(false);
  const [remixBusy, setRemixBusy] = useState(false);
  const [remixErr, setRemixErr] = useState("");

  // `/watchlist` evaluates every source's readiness (heavy); live analysis polling skips it.
  const skipWatchlistRef = useRef(false);
  const lastWatchlistRef = useRef<WatchlistResponse | null>(null);

  const { data, error: err, setError: setErr, reload: loadAll } =
    useApiQuery<TrendsPageBundle>(
      async (signal) => {
        const reuseWatchlist =
          skipWatchlistRef.current &&
          lastWatchlistRef.current?.workspace_id === activeWorkspaceId;
        skipWatchlistRef.current = false;
        const [wRes, tRes, sRes, fRes] = await Promise.all([
          reuseWatchlist
            ? Promise.resolve(lastWatchlistRef.current as WatchlistResponse)
            : apiFetch<WatchlistResponse>(
                `/api/v1/watchlist?workspace_id=${activeWorkspaceId}`,
                { signal }
              ).then((res) => {
                lastWatchlistRef.current = res;
                return res;
              }),
          apiFetch<{ trends: TrendItem[] }>(
            `/api/v1/trends?workspace_id=${activeWorkspaceId}`,
            { signal }
          ),
          apiFetch<{ suggestions: SuggestionItem[] }>(
            `/api/v1/suggestions?workspace_id=${activeWorkspaceId}`,
            { signal }
          ),
          apiFetch<{ formats: FormatItem[] }>(
            `/api/v1/formats?workspace_id=${activeWorkspaceId}`,
            { signal }
          ),
        ]);
        return {
          watchlist: wRes.watchlist || [],
          sources: wRes.sources || [],
          scanReadiness: wRes.scan_readiness || null,
          aiReadiness: wRes.ai_readiness || null,
          linkReadiness: wRes.link_readiness || null,
          autoHunter: wRes.auto_hunter || null,
          trends: tRes.trends || [],
          suggestions: sRes.suggestions || [],
          formats: fRes.formats || [],
        };
      },
      [activeWorkspaceId],
      { fallbackError: "Lỗi tải xu hướng" }
    );

  // Resume tracking any active scan job in this workspace if user reloads /trends mid-scan
  useEffect(() => {
    let cancelled = false;
    void apiFetch<{ jobs: JobRecord[] }>(
      `/api/v1/jobs?workspace_id=${activeWorkspaceId}&limit=10`
    )
      .then((res) => {
        if (cancelled) return;
        const active = (res.jobs || []).find(
          (j) =>
            (j.kind === "scan_trends" ||
              j.kind === "trend_scan" ||
              j.kind === "auto_scan_trends") &&
            (j.status === "queued" ||
              j.status === "running" ||
              j.status === "waiting_quota")
        );
        if (active) setActiveScanJobId(active.id);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [activeWorkspaceId]);

  const { job: activeScanJob, isRunning: isScanRunning } = useJobProgress(
    activeScanJobId,
    {
      onCompleted: (doneJob) => {
        const summary = doneJob.step || "Đã hoàn tất quét xu hướng.";
        const tail = `${summary} ${doneJob.log_tail || ""}`;
        if (tail.includes("Nguồn lỗi/bỏ qua:") || tail.includes("bỏ qua ")) {
          if (tail.includes("0 xu hướng")) {
            setErr(doneJob.log_tail || summary);
            toast.error(summary);
          } else {
            setMsg(summary);
            toast.warning(summary);
          }
        } else {
          setMsg(summary);
          toast.success(summary);
        }
        void loadAll();
      },
      onFailed: (failedJob) => {
        const detail = failedJob.error || "Quét xu hướng gặp lỗi.";
        if (!detail.toLowerCase().includes("đã hủy")) {
          setErr(detail);
          toast.error(detail);
        } else {
          toast.info("Đã hủy tác vụ quét xu hướng.");
        }
        void loadAll();
      },
    }
  );

  const watchlist = data?.watchlist || [];
  const sources = data?.sources || [];
  const scanReadiness = data?.scanReadiness || null;
  const aiReadiness = data?.aiReadiness || null;
  const linkReadiness = data?.linkReadiness || null;
  const autoHunter = data?.autoHunter || null;
  const trends = data?.trends || [];
  const suggestions = data?.suggestions || [];
  const formats = data?.formats || [];

  const scanBlocked = Boolean(scanReadiness && !scanReadiness.can_scan);
  const scanDisabled = scanBlocked || isScanRunning;
  const failedTrendsCount = trends.filter(
    (t) => (t.analysis_status || "").toLowerCase() === "failed" && !t.analysis
  ).length;

  // Auto-refresh while any trend item is queued/running AI analysis or any accepted suggestion is generating Muse scenes
  const hasActiveAnalysis = trends.some(
    (t) => t.analysis_status === "queued" || t.analysis_status === "running"
  );
  const hasActiveAssetGen = suggestions.some(
    (s) => (s.asset_summary?.generating ?? 0) > 0
  );
  useEffect(() => {
    if (!hasActiveAnalysis && !hasActiveAssetGen) return;
    const timer = window.setInterval(() => {
      skipWatchlistRef.current = true;
      void loadAll();
    }, 3500);
    return () => window.clearInterval(timer);
  }, [hasActiveAnalysis, hasActiveAssetGen, loadAll]);

  const triggerScan = async () => {
    if (scanDisabled) return;
    setErr("");
    setMsg("");
    try {
      const res = await apiFetch<{ job_id: number }>("/api/v1/trends/scan", {
        method: "POST",
        body: JSON.stringify({ workspace_id: activeWorkspaceId }),
      });
      setActiveScanJobId(res.job_id);
      toast.info(`Đã đưa vào hàng đợi quét xu hướng (Tác vụ #${res.job_id}).`);
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể quét xu hướng";
      setErr(m);
      toast.error(m);
    }
  };

  const retryFailedAnalyses = async () => {
    if (retryingFailed || failedTrendsCount === 0) return;
    setErr("");
    setMsg("");
    setRetryingFailed(true);
    try {
      const res = await apiFetch<RetryFailedTrendsResponse>(
        "/api/v1/trends/retry-failed",
        {
          method: "POST",
          body: JSON.stringify({ workspace_id: activeWorkspaceId }),
        }
      );
      const summary =
        res.queued_count > 0
          ? `Đã mở khóa ${res.reset_count} mục lỗi và đưa ${res.queued_count} video vào hàng đợi phân tích lại.`
          : `Đã đặt lại ${res.reset_count} phân tích lỗi để thử lại ở lượt kế tiếp.`;
      setMsg(summary);
      toast.success(summary);
      skipWatchlistRef.current = true;
      await loadAll();
    } catch (e2) {
      const m =
        e2 instanceof Error
          ? e2.message
          : "Không thể thử lại các phân tích bị lỗi";
      setErr(m);
      toast.error(m);
    } finally {
      setRetryingFailed(false);
    }
  };

  const cancelScanJob = async (jobId: number) => {
    try {
      await apiFetch(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" });
      toast.info(`Đã gửi yêu cầu hủy tác vụ #${jobId}.`);
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể hủy tác vụ";
      toast.error(m);
    }
  };

  const analyseItem = async (id: number) => {
    setErr("");
    try {
      await apiFetch(`/api/v1/trends/${id}/analyse`, { method: "POST" });
      const m = `Đã đưa video xu hướng #${id} vào hàng đợi phân tích.`;
      setMsg(m);
      toast.info(m);
      await loadAll();
    } catch (e2) {
      const m =
        e2 instanceof Error ? e2.message : "Không thể phân tích video xu hướng";
      setErr(m);
      toast.error(m);
    }
  };

  const sendTrendToLocalize = async (trendId: number) => {
    setErr("");
    try {
      const res = await apiFetch<{ project: { id: number } }>(
        `/api/v1/trends/${trendId}/send-to-localize`,
        {
          method: "POST",
          body: JSON.stringify({ workspace_id: activeWorkspaceId }),
        }
      );
      const m = `Đã chuyển video #${trendId} sang Studio Việt hóa (#${res.project.id}).`;
      setMsg(m);
      toast.success(m);
    } catch (e2) {
      setErr(
        e2 instanceof Error
          ? e2.message
          : "Chính sách Workspace hiện tại không cho phép Việt hóa video này"
      );
    }
  };

  const sendTrendToBatch = async (trendId: number) => {
    setErr("");
    try {
      const res = await apiFetch<{ batch: { id: number } }>(
        "/api/v1/trends/send-to-batch",
        {
          method: "POST",
          body: JSON.stringify({
            workspace_id: activeWorkspaceId,
            trend_ids: [trendId],
            ab_count: 2,
          }),
        }
      );
      const m = `Đã tạo lô thử nghiệm A/B #${res.batch.id} từ video #${trendId}.`;
      setMsg(m);
      toast.success(m);
    } catch (e2) {
      setErr(
        e2 instanceof Error
          ? e2.message
          : "Không thể chuyển sang Sản xuất hàng loạt"
      );
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <PageHeader
        icon={<Flame className="w-5 h-5" />}
        title="Xu hướng & Phân tích Công thức Giữ Chân"
        badges={
          <Badge tone="cluster" className="tabular-nums">
            {trends.length} xu hướng • {suggestions.length} đề xuất •{" "}
            {formats.length} format
          </Badge>
        }
        description="Quét 6 nguồn xu hướng tự động theo điều kiện từng nền tảng hoặc dán liên kết Facebook / Instagram công khai để bóc tách cấu trúc giữ chân và sinh ý tưởng kịch bản."
        actions={
          <div className="flex flex-col items-end gap-1">
            <div className="flex flex-wrap items-center justify-end gap-2">
              {failedTrendsCount > 0 && (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={retryingFailed}
                  onClick={() => void retryFailedAnalyses()}
                >
                  {retryingFailed ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" /> Đang thử lại...
                    </>
                  ) : (
                    <>
                      <RotateCcw className="w-4 h-4" /> Thử lại các phân tích lỗi ({failedTrendsCount})
                    </>
                  )}
                </Button>
              )}
              <Button
                type="button"
                variant={scanBlocked ? "danger" : "primary"}
                disabled={scanDisabled}
                title={
                  scanBlocked && scanReadiness ? scanReadiness.reason : undefined
                }
                onClick={() => void triggerScan()}
              >
                {isScanRunning ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" /> Đang quét...
                  </>
                ) : scanBlocked ? (
                  <>
                    <Lock className="w-4 h-4" /> Không thể quét
                  </>
                ) : (
                  <>
                    <RefreshCw className="w-4 h-4" /> Quét Xu hướng Ngay
                  </>
                )}
              </Button>
            </div>
            {scanReadiness?.can_scan && scanReadiness.estimated_label && (
              <span className="inline-flex items-center gap-1 text-[11.5px] text-[var(--text-muted)] tabular-nums">
                <Clock className="w-3 h-3" /> Dự kiến:{" "}
                {scanReadiness.estimated_label}
              </span>
            )}
          </div>
        }
      />

      {scanBlocked && scanReadiness && (
        <div
          role="alert"
          className="rounded-[12px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-3 text-[13px] text-[var(--st-rose-tx)] flex flex-wrap items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5 min-w-0">
            <Lock className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{scanReadiness.reason}</span>
          </div>
          <Button asChild size="sm" variant="danger">
            <Link href={scanReadiness.setup_href}>
              Mở Kho Khóa API <ExternalLink className="w-3.5 h-3.5" />
            </Link>
          </Button>
        </div>
      )}

      {scanReadiness?.state === "partial" &&
        scanReadiness.skipped_items.length > 0 && (
          <div
            role="status"
            className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 text-[12.5px] text-[var(--st-amber-tx)] space-y-1.5"
          >
            <div className="flex items-center gap-2 font-semibold">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                Quét bán phần: {scanReadiness.runnable_count} mục sẵn sàng sẽ
                chạy, {scanReadiness.skipped_count} mục sau sẽ bị bỏ qua:
              </span>
            </div>
            <ul className="list-disc pl-6 space-y-0.5 text-[12px]">
              {scanReadiness.skipped_items.slice(0, 6).map((item) => (
                <li key={item.id}>
                  <strong>{item.source_label}</strong> ({item.value}) —{" "}
                  {item.reason}
                </li>
              ))}
            </ul>
          </div>
        )}

      <JobProgressBanner
        job={activeScanJob}
        jobId={activeScanJobId}
        label="Quét xu hướng"
        onCancel={cancelScanJob}
        onDismiss={() => setActiveScanJobId(null)}
      />

      {msg && !activeScanJobId && (
        <div
          role="status"
          className="rounded-[11px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-4 py-2.5 text-[13px] text-[var(--st-emerald-tx)]"
        >
          {msg}
        </div>
      )}
      {err && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {err}
        </div>
      )}

      <div
        role="tablist"
        aria-label="Chế độ xem xu hướng"
        className="inline-flex items-center gap-1 rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "trends"}
          onClick={() => setActiveTab("trends")}
          className={`px-3.5 py-1.5 rounded-[8px] text-[13px] font-medium transition-colors ${
            activeTab === "trends"
              ? "bg-[var(--c-solid)] text-[var(--c-on)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          Xu hướng &amp; Đề xuất ({trends.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "formats"}
          onClick={() => setActiveTab("formats")}
          className={`px-3.5 py-1.5 rounded-[8px] text-[13px] font-medium transition-colors ${
            activeTab === "formats"
              ? "bg-[var(--c-solid)] text-[var(--c-on)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          Format ({formats.length})
        </button>
      </div>

      {activeTab === "formats" ? (
        <FormatsTabPanel formats={formats} onReload={loadAll} />
      ) : (
        <>
          <AutoTrendHunterPanel
            workspaceId={activeWorkspaceId}
            autoHunter={autoHunter}
            onReload={loadAll}
          />

          <TrendSourcesGuide
            sources={sources}
            scanReadiness={scanReadiness}
            aiReadiness={aiReadiness}
            onReload={loadAll}
          />

          <WatchlistAndLinkPanel
            workspaceId={activeWorkspaceId}
            watchlist={watchlist}
            sources={sources}
            linkReadiness={linkReadiness}
            suggestions={suggestions}
            onReload={loadAll}
            onMessage={setMsg}
            onError={setErr}
          />

          <TrendItemsGrid
            trends={trends}
            onAnalyse={analyseItem}
            onRetryFailed={retryFailedAnalyses}
            retryingFailed={retryingFailed}
            onSendToLocalize={sendTrendToLocalize}
            onSendToBatch={sendTrendToBatch}
            onMuseRemix={(t) => {
              setRemixTarget(t);
              setRemixPrompt(t.title || "");
              setRemixConsent(false);
              setRemixBusy(false);
              setRemixErr("");
            }}
          />
        </>
      )}

      <ModalDialog
        open={Boolean(remixTarget)}
        onOpenChange={(o) => {
          if (!o) setRemixTarget(null);
        }}
        title={`Remix Chuyển Động bằng Muse (#${remixTarget?.id ?? ""})`}
        description="Cắt ≤12s video tham chiếu để Muse học nhịp chuyển động mới (chỉ cho phép ở Workspace Full AI và có quyền sử dụng)."
      >
        <div className="space-y-3 pt-1">
          <div>
            <FieldLabel htmlFor="rm-prompt">Ý tưởng biến thể mới *</FieldLabel>
            <TextareaBox
              id="rm-prompt"
              rows={3}
              value={remixPrompt}
              onChange={(e) => setRemixPrompt(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-2.5">
            <SwitchToggle
              id="rm-ok"
              checked={remixConsent}
              onCheckedChange={setRemixConsent}
            />
            <label
              htmlFor="rm-ok"
              className="text-[12.5px] text-[var(--text-secondary)]"
            >
              Tôi xác nhận có quyền sử dụng clip này làm tham chiếu chuyển động
            </label>
          </div>
          {remixErr && (
            <div
              role="alert"
              className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
            >
              {remixErr}
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setRemixTarget(null)}
            >
              Đóng
            </Button>
            <Button
              type="button"
              disabled={!remixConsent || remixBusy}
              onClick={async () => {
                if (!remixTarget || remixBusy) return;
                setRemixBusy(true);
                setRemixErr("");
                try {
                  await apiFetch(`/api/v1/muse/trends/${remixTarget.id}/remix`, {
                    method: "POST",
                    body: JSON.stringify({
                      workspace_id: activeWorkspaceId,
                      prompt: remixPrompt,
                      rights_confirmed: remixConsent,
                    }),
                  });
                  void apiFetch("/api/v1/muse/dispatch", { method: "POST" }).catch(
                    () => {}
                  );
                  setRemixTarget(null);
                  const m = "Đã đưa tác vụ Remix chuyển động Muse vào hàng đợi!";
                  setMsg(m);
                  toast.success(m);
                } catch (e2) {
                  const errMsg =
                    e2 instanceof Error
                      ? e2.message
                      : "Không thể tạo Remix Muse";
                  setRemixErr(errMsg);
                  toast.error(errMsg);
                } finally {
                  setRemixBusy(false);
                }
              }}
            >
              {remixBusy ? "Đang tạo…" : "Tạo Remix Muse"}
            </Button>
          </div>
        </div>
      </ModalDialog>
    </div>
  );
}
