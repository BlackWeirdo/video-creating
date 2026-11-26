"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Loader2,
  Lock,
  PlugZap,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import type {
  AiReadiness,
  ScanReadiness,
  SourceTestResult,
  TrendSourceStatus,
} from "@/app/trends/types";
import {
  SOURCE_KIND_LABELS,
  shouldAutoExpandGuide,
} from "@/app/trends/readiness-utils";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function TrendSourcesGuide({
  sources,
  scanReadiness,
  aiReadiness,
  onReload,
}: {
  sources: TrendSourceStatus[];
  scanReadiness: ScanReadiness | null;
  aiReadiness: AiReadiness | null;
  onReload: () => Promise<void>;
}) {
  const autoOpen = shouldAutoExpandGuide(sources, scanReadiness, aiReadiness);
  const [userToggled, setUserToggled] = useState<boolean | null>(null);
  const [testingSource, setTestingSource] = useState<string | null>(null);
  const [testFeedback, setTestFeedback] = useState<
    Record<string, SourceTestResult>
  >({});

  const expanded = userToggled !== null ? userToggled : autoOpen;

  const readyCount = sources.filter((s) => s.state === "ready").length;
  const tempLockedCount = sources.filter(
    (s) => s.state === "temporarily_locked"
  ).length;
  const lockedCount = sources.filter((s) => s.state === "locked").length;

  const handleTestConnection = async (sourceName: string) => {
    setTestingSource(sourceName);
    try {
      const res = await apiFetch<{
        result: SourceTestResult;
        sources: TrendSourceStatus[];
      }>(`/api/v1/trends/sources/${encodeURIComponent(sourceName)}/test`, {
        method: "POST",
      });
      setTestFeedback((prev) => ({ ...prev, [sourceName]: res.result }));
      if (res.result.ok) {
        toast.success(res.result.message);
      } else {
        toast.error(res.result.message);
      }
      await onReload();
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Không thể kiểm tra kết nối nguồn";
      toast.error(msg);
    } finally {
      setTestingSource(null);
    }
  };

  const summaryTone =
    readyCount === 0 || (scanReadiness && !scanReadiness.can_scan)
      ? "rose"
      : tempLockedCount > 0 ||
          (aiReadiness && !aiReadiness.ready) ||
          scanReadiness?.state === "partial"
        ? "amber"
        : "emerald";

  return (
    <Card className="space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setUserToggled(!expanded)}
          aria-expanded={expanded}
          className="flex flex-wrap items-center gap-2 text-left cursor-pointer group"
        >
          <span className="text-[14.5px] font-bold text-[var(--text-primary)] group-hover:text-[var(--c-tx)] transition-colors">
            Hướng dẫn &amp; Trạng thái 6 nguồn quét
          </span>
          <Badge tone={summaryTone} className="tabular-nums">
            {readyCount}/{sources.length || 6} nguồn sẵn sàng
          </Badge>
          {tempLockedCount > 0 && (
            <Badge tone="amber" className="tabular-nums">
              {tempLockedCount} tạm khóa
            </Badge>
          )}
          {lockedCount > 0 && (
            <Badge tone="rose" className="tabular-nums">
              {lockedCount} bị khóa
            </Badge>
          )}
          {scanReadiness?.can_scan && scanReadiness.estimated_label && (
            <Badge tone="neutral" className="tabular-nums">
              <Clock className="w-3 h-3" /> {scanReadiness.estimated_label}
            </Badge>
          )}
        </button>

        <Button
          type="button"
          size="sm"
          variant="ghost"
          onClick={() => setUserToggled(!expanded)}
        >
          {expanded ? (
            <>
              Thu gọn <ChevronUp className="w-4 h-4" />
            </>
          ) : (
            <>
              Xem điều kiện <ChevronDown className="w-4 h-4" />
            </>
          )}
        </Button>
      </div>

      {aiReadiness && !aiReadiness.ready && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[10px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--st-amber-tx)]"
        >
          <div className="flex items-start gap-2 min-w-0">
            <Sparkles className="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              <strong>Chưa có AI:</strong> {aiReadiness.warning}
            </span>
          </div>
          <Button asChild size="sm" variant="amber">
            <Link href={aiReadiness.setup_href}>
              Cài khóa AI <ExternalLink className="w-3.5 h-3.5" />
            </Link>
          </Button>
        </div>
      )}

      {expanded && (
        <div className="space-y-3 pt-1">
          <p className="text-[12.5px] text-[var(--text-muted)]">
            Mỗi nguồn có điều kiện riêng. Nguồn{" "}
            <strong className="text-[var(--st-emerald-tx)]">Xanh</strong> cho thêm
            mục và quét ngay; nguồn{" "}
            <strong className="text-[var(--st-amber-tx)]">Cam</strong> tạm khóa do
            hạn mức (vẫn lưu mục được, chờ mở lại); nguồn{" "}
            <strong className="text-[var(--st-rose-tx)]">Đỏ</strong> bị khóa cứng
            cho tới khi cài đúng khóa hoặc tài khoản.
          </p>

          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
            {sources.map((src) => {
              const isReady = src.state === "ready";
              const isTemp = src.state === "temporarily_locked";
              const isLocked = src.state === "locked";
              const isTesting = testingSource === src.name;
              const liveFeedback = testFeedback[src.name];

              const cardBorder = isLocked
                ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/45"
                : isTemp
                  ? "border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)]/45"
                  : "border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)]/30";

              return (
                <div
                  key={src.name}
                  className={`rounded-[11px] border p-3 flex flex-col justify-between gap-2.5 text-[12.5px] ${cardBorder}`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-bold text-[var(--text-primary)]">
                          {src.label}
                        </div>
                        <div className="text-[11.5px] text-[var(--text-muted)]">
                          Loại:{" "}
                          {src.kinds
                            .map((k) => SOURCE_KIND_LABELS[k] || k)
                            .join(", ")}
                        </div>
                      </div>

                      {isReady && (
                        <Badge tone="emerald">
                          <CheckCircle2 className="w-3 h-3" /> Sẵn sàng
                          {src.mode_label ? ` (${src.mode_label})` : ""}
                        </Badge>
                      )}
                      {isTemp && (
                        <Badge tone="amber">
                          <AlertTriangle className="w-3 h-3" /> Tạm khóa
                        </Badge>
                      )}
                      {isLocked && (
                        <Badge tone="rose">
                          <Lock className="w-3 h-3" /> Khóa
                        </Badge>
                      )}
                    </div>

                    <div
                      className={
                        isLocked
                          ? "text-[var(--st-rose-tx)] font-medium"
                          : isTemp
                            ? "text-[var(--st-amber-tx)] font-medium"
                            : "text-[var(--text-secondary)]"
                      }
                    >
                      {src.reason}
                    </div>

                    {src.reopens_at && isTemp && (
                      <div className="text-[11.5px] text-[var(--st-amber-tx)] flex items-center gap-1">
                        <Clock className="w-3 h-3 shrink-0" />
                        <span>Mở lại lúc: {src.reopens_at}</span>
                      </div>
                    )}

                    {src.warning && (
                      <div className="text-[11.5px] text-[var(--st-amber-tx)] flex items-center gap-1">
                        <ShieldAlert className="w-3 h-3 shrink-0" />
                        <span>{src.warning}</span>
                      </div>
                    )}

                    <div className="text-[11.5px] text-[var(--text-muted)]">
                      <strong>Điều kiện:</strong> {src.requirement_summary}
                    </div>

                    {liveFeedback && (
                      <div
                        className={`text-[11.5px] rounded-[7px] px-2 py-1 border ${
                          liveFeedback.ok
                            ? "border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] text-[var(--st-emerald-tx)]"
                            : "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] text-[var(--st-rose-tx)]"
                        }`}
                      >
                        {liveFeedback.message}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    {src.can_test && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={isTesting}
                        onClick={() => void handleTestConnection(src.name)}
                      >
                        {isTesting ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <PlugZap className="w-3.5 h-3.5" />
                        )}
                        Kiểm tra kết nối
                      </Button>
                    )}

                    {(isLocked || isTemp) && (
                      <Button
                        asChild
                        size="sm"
                        variant={isLocked ? "danger" : "amber"}
                      >
                        <Link href={src.setup_href}>
                          {src.setup_label}{" "}
                          <ExternalLink className="w-3 h-3" />
                        </Link>
                      </Button>
                    )}

                    {isLocked && src.alt_setup_href && src.alt_setup_label && (
                      <Button asChild size="sm" variant="secondary">
                        <Link href={src.alt_setup_href}>
                          {src.alt_setup_label}
                        </Link>
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </Card>
  );
}
