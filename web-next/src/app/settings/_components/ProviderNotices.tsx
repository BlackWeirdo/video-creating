"use client";

import React, { useState } from "react";
import { AlertTriangle, Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { AiRoutesResponse, WakeProviderResponse } from "@/app/settings/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export const RECOMMENDED_WRITER_ROUTES = ["claude_cli", "claude_api", "gemini_api"];

export function WriterSubscriptionHint({
  writerRoutes,
  onReload,
  onMessage,
  onError,
}: {
  writerRoutes: string[];
  onReload: () => Promise<void>;
  onMessage: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [applying, setApplying] = useState(false);

  if (writerRoutes[0] === "claude_cli") {
    return null;
  }

  const applyClaudeSubscription = async () => {
    setApplying(true);
    onError?.("");
    try {
      await apiFetch("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          ai: {
            routes: {
              writer: RECOMMENDED_WRITER_ROUTES,
            },
          },
        }),
      });
      const m =
        "Đã chuyển vai viết kịch bản (writer) sang ưu tiên thuê bao Claude CLI (claude_cli → claude_api → gemini_api).";
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const errMsg =
        e2 instanceof Error
          ? e2.message
          : "Không thể cập nhật thứ tự nhà cung cấp cho vai viết kịch bản";
      onError?.(errMsg);
      toast.error(errMsg);
    } finally {
      setApplying(false);
    }
  };

  return (
    <div
      role="region"
      aria-label="Gợi ý tối ưu chi phí viết kịch bản"
      className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 flex flex-wrap items-center justify-between gap-3"
    >
      <div className="space-y-0.5 min-w-0 flex-1">
        <div className="flex items-center gap-2 text-[13.5px] font-bold text-[var(--st-amber-tx)]">
          <Sparkles className="w-4 h-4 shrink-0" />
          <span>Dùng thuê bao Claude cho viết kịch bản</span>
        </div>
        <p className="text-[12.5px] text-[var(--text-secondary)]">
          Vai <code>writer</code> hiện đang đặt{" "}
          <code>{writerRoutes.join(" → ") || "chưa cấu hình"}</code>. Chuyển sang{" "}
          <code>claude_cli → claude_api → gemini_api</code> để ưu tiên gói thuê
          bao Claude không tốn phí theo lượt, chỉ rơi về API khi CLI nghỉ hạn
          mức.
        </p>
      </div>
      <Button
        type="button"
        size="sm"
        disabled={applying}
        onClick={() => void applyClaudeSubscription()}
      >
        {applying ? (
          <>
            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang áp dụng...
          </>
        ) : (
          "Áp dụng"
        )}
      </Button>
    </div>
  );
}

function formatRestingUntilLocal(untilSec: number): string {
  const dt = new Date(untilSec * 1000);
  const pad2 = (n: number) => String(n).padStart(2, "0");
  return `${pad2(dt.getHours())}:${pad2(dt.getMinutes())} ${pad2(dt.getDate())}/${pad2(dt.getMonth() + 1)}`;
}

function truncateProviderError(
  lastError: string | null | undefined,
  maxChars = 160
): string {
  const cleaned = (lastError ?? "").replace(/\s+/g, " ").trim();
  const chars = Array.from(cleaned);
  if (chars.length <= maxChars) {
    return cleaned;
  }
  return `${chars.slice(0, maxChars - 1).join("").trimEnd()}…`;
}

export function RestingProvidersNotice({
  onMessage,
  onError,
}: {
  onMessage?: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [wakingName, setWakingName] = useState<string | null>(null);
  const { data, reload } = useApiQuery(
    (signal) => apiFetch<AiRoutesResponse>("/api/v1/ai/routes", { signal }),
    [],
    {
      fallbackError: "Không thể tải trạng thái các nhà cung cấp AI",
    }
  );

  const nowSec = Date.now() / 1000;
  const restingProviders = (data?.provider_states ?? []).filter((item) => {
    if (
      item.resting_until === null ||
      item.resting_until === undefined ||
      item.resting_until === ""
    ) {
      return false;
    }
    const until = Number(item.resting_until);
    return Number.isFinite(until) && until > nowSec;
  });

  if (restingProviders.length === 0) {
    return null;
  }

  const wakeProvider = async (providerName: string) => {
    setWakingName(providerName);
    onError?.("");
    try {
      const res = await apiFetch<WakeProviderResponse>(
        `/api/v1/ai/providers/${encodeURIComponent(providerName)}/wake`,
        { method: "POST" }
      );
      const requeued = res?.requeued_jobs ?? 0;
      const m =
        requeued > 0
          ? `Đã kích hoạt lại ${providerName} và đưa ${requeued} tác vụ chờ hạn mức về hàng đợi.`
          : `Đã kích hoạt lại ${providerName}.`;
      onMessage?.(m);
      toast.success(m);
      await reload();
    } catch (err) {
      const errMsg =
        err instanceof Error
          ? err.message
          : `Không thể kích hoạt lại nhà cung cấp ${providerName}`;
      onError?.(errMsg);
      toast.error(errMsg);
    } finally {
      setWakingName(null);
    }
  };

  return (
    <div
      role="region"
      aria-label="Nhà cung cấp AI đang tạm nghỉ"
      className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 space-y-2.5"
    >
      <div className="flex flex-wrap items-center gap-2 text-[13.5px] font-bold text-[var(--st-amber-tx)]">
        <AlertTriangle className="w-4 h-4 shrink-0" />
        <span>Nhà cung cấp AI đang tạm nghỉ</span>
        <Badge tone="amber" className="text-[11px] tabular-nums">
          {restingProviders.length}
        </Badge>
      </div>

      <div className="space-y-2">
        {restingProviders.map((prov) => {
          const untilText = formatRestingUntilLocal(Number(prov.resting_until));
          const errText = truncateProviderError(prov.last_error, 160);
          const summaryLine = errText
            ? `${prov.name} đang tạm nghỉ đến ${untilText}: ${errText}`
            : `${prov.name} đang tạm nghỉ đến ${untilText}`;
          const isWaking = wakingName === prov.name;
          return (
            <div
              key={prov.name}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--bg-card)] px-3 py-2"
            >
              <p className="text-[12.5px] text-[var(--text-primary)] min-w-0 flex-1 break-words">
                {summaryLine}
              </p>
              <Button
                type="button"
                size="sm"
                disabled={wakingName !== null}
                onClick={() => void wakeProvider(prov.name)}
              >
                {isWaking ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang mở lại...
                  </>
                ) : (
                  "Dùng lại ngay"
                )}
              </Button>
            </div>
          );
        })}
      </div>

      <p className="text-[12px] text-[var(--text-secondary)]">
        Chỉ bấm khi lỗi phía nhà cung cấp đã được xử lý; nếu vẫn lỗi, provider sẽ
        tạm nghỉ lại 2 giờ.
      </p>
    </div>
  );
}
