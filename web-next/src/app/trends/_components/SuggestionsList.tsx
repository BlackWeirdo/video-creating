"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronUp, ExternalLink, Film, Loader2, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type {
  SuggestionAssetRequest,
  SuggestionItem,
} from "@/app/trends/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const SUGGESTION_STATUS_META: Record<
  string,
  { label: string; tone: "amber" | "sky" | "emerald" | "neutral" }
> = {
  new: { label: "Đề xuất mới", tone: "amber" },
  sent: { label: "Đã gửi chờ duyệt", tone: "sky" },
  accepted: { label: "Đã nhận dựng kịch bản", tone: "emerald" },
  dismissed: { label: "Đã bỏ qua", tone: "neutral" },
};

const ASSET_STATUS_LABELS: Record<
  string,
  { label: string; tone: "amber" | "sky" | "emerald" | "rose" | "neutral" }
> = {
  pending: { label: "Chờ gửi Muse", tone: "neutral" },
  generating: { label: "Đang sinh cảnh...", tone: "amber" },
  ready: { label: "Sẵn sàng", tone: "emerald" },
  rejected: { label: "Không khớp SP", tone: "rose" },
  failed: { label: "Lỗi sinh cảnh", tone: "rose" },
};

export function SuggestionsList({
  suggestions,
  onAction,
}: {
  suggestions: SuggestionItem[];
  onAction: (id: number, action: "accept" | "dismiss") => Promise<void>;
}) {
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [assetsBySuggestion, setAssetsBySuggestion] = useState<
    Record<number, SuggestionAssetRequest[]>
  >({});
  const [loadingAssetsId, setLoadingAssetsId] = useState<number | null>(null);

  const toggleAssets = async (suggestionId: number) => {
    if (expandedId === suggestionId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(suggestionId);
    setLoadingAssetsId(suggestionId);
    try {
      const res = await apiFetch<{ assets: SuggestionAssetRequest[] }>(
        `/api/v1/suggestions/${suggestionId}/assets`
      );
      setAssetsBySuggestion((prev) => ({
        ...prev,
        [suggestionId]: res.assets || [],
      }));
    } catch {
      // Keep UI responsive if asset detail fetch fails transiently
    } finally {
      setLoadingAssetsId(null);
    }
  };

  return (
    <div className="border-t border-[var(--border-subtle)] pt-3 space-y-2">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-[13.5px] font-bold text-[var(--text-primary)]">
          <Sparkles className="w-4 h-4 text-[var(--c-icon)]" /> Đề xuất Ý tưởng
          Kịch bản ({suggestions.length})
        </span>
      </div>

      {suggestions.length === 0 ? (
        <p className="text-[12.5px] text-[var(--text-muted)]">
          Chưa có đề xuất kịch bản mới. Khi video được phân tích xong, hệ thống
          sẽ tự ghép với Kho Shot để gợi ý kịch bản tại đây.
        </p>
      ) : (
        <div className="space-y-2 max-h-72 overflow-y-auto">
          {suggestions.map((s) => {
            const stMeta = SUGGESTION_STATUS_META[s.status] || {
              label: s.status,
              tone: "neutral" as const,
            };
            const shotIds = Array.isArray(s.formula?.recommended_shot_ids)
              ? s.formula.recommended_shot_ids
              : [];
            const formulaName =
              typeof s.formula?.formula === "string" && s.formula.formula
                ? s.formula.formula
                : null;
            const summary = s.asset_summary;
            const hasAssets = Boolean(summary && summary.total > 0);
            const isExpanded = expandedId === s.id;
            const detailAssets = assetsBySuggestion[s.id] || [];

            return (
              <div
                key={s.id}
                className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 space-y-2 text-[13px]"
              >
                <div className="text-[var(--text-primary)] leading-relaxed">
                  {s.text}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                    {hasAssets && summary && summary.generating > 0 && (
                      <Badge tone="amber" className="text-[11px] tabular-nums">
                        <Loader2 className="w-3 h-3 animate-spin" /> Đang sinh
                        cảnh {summary.ready}/{summary.total}
                      </Badge>
                    )}
                    {hasAssets &&
                      summary &&
                      summary.generating === 0 &&
                      summary.ready > 0 && (
                        <Badge tone="sky" className="text-[11px] tabular-nums">
                          Muse AI: {summary.ready}/{summary.total} cảnh sẵn sàng
                        </Badge>
                      )}
                    {hasAssets &&
                      summary &&
                      summary.generating === 0 &&
                      summary.ready === 0 &&
                      summary.failed + summary.rejected > 0 && (
                        <Badge tone="rose" className="text-[11px] tabular-nums">
                          Lỗi sinh cảnh ({summary.failed + summary.rejected}/
                          {summary.total})
                        </Badge>
                      )}
                    {shotIds.length > 0 && (
                      <Badge tone="cluster" className="text-[11px]">
                        <Film className="w-3 h-3" /> Khớp {shotIds.length} cảnh
                        trong Kho Shot
                      </Badge>
                    )}
                    {formulaName && (
                      <Badge tone="neutral" className="text-[11px]">
                        Công thức: {formulaName}
                      </Badge>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {hasAssets && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => void toggleAssets(s.id)}
                      >
                        {isExpanded ? (
                          <>
                            <ChevronUp className="w-3.5 h-3.5" /> Ẩn cảnh AI
                          </>
                        ) : (
                          <>
                            <ChevronDown className="w-3.5 h-3.5" /> Cảnh AI
                          </>
                        )}
                      </Button>
                    )}
                    {["new", "sent"].includes(s.status) && (
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="emerald"
                          onClick={() => void onAction(s.id, "accept")}
                        >
                          Nhận ý tưởng
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => void onAction(s.id, "dismiss")}
                        >
                          Bỏ qua
                        </Button>
                      </div>
                    )}
                  </div>
                </div>

                {isExpanded && (
                  <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5 text-[12px]">
                    {loadingAssetsId === s.id ? (
                      <div className="flex items-center gap-1.5 text-[var(--text-muted)]">
                        <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang
                        tải tiến độ sinh cảnh...
                      </div>
                    ) : detailAssets.length === 0 ? (
                      <div className="text-[var(--text-muted)]">
                        Chưa có dữ liệu cảnh sinh cho đề xuất này.
                      </div>
                    ) : (
                      detailAssets.map((ar) => {
                        const aMeta = ASSET_STATUS_LABELS[ar.status] || {
                          label: ar.status,
                          tone: "neutral" as const,
                        };
                        return (
                          <div
                            key={ar.id}
                            className="flex flex-wrap items-center justify-between gap-2 py-1 border-b last:border-b-0 border-[var(--border-subtle)]"
                          >
                            <div className="flex items-center gap-1.5 min-w-0">
                              <span className="font-semibold text-[var(--text-primary)] tabular-nums">
                                Nhịp #{ar.beat_idx + 1} ({ar.role || "closeup"})
                              </span>
                              <Badge tone={aMeta.tone} className="text-[10.5px]">
                                {aMeta.label}
                              </Badge>
                              {ar.error && (
                                <span className="text-[11px] text-[var(--st-rose-tx)] truncate max-w-[220px]">
                                  {ar.error}
                                </span>
                              )}
                            </div>
                            {ar.media_url && (
                              <a
                                href={ar.media_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[var(--c-icon)] hover:underline"
                              >
                                Xem cảnh <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
