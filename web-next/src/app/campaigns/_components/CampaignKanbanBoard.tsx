"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Loader2,
  RotateCcw,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import {
  KANBAN_COLUMNS,
  type ContentItemRecord,
  type SuggestionAssetRequest,
} from "@/app/campaigns/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface CampaignKanbanBoardProps {
  items: ContentItemRecord[];
}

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

function KanbanItemCard({ item }: { item: ContentItemRecord }) {
  const [expandedAssets, setExpandedAssets] = useState(false);
  const [detailAssets, setDetailAssets] = useState<SuggestionAssetRequest[]>(
    []
  );
  const [loadingAssets, setLoadingAssets] = useState(false);

  const summary = item.asset_summary;
  const hasAssets = Boolean(!item.video_id && summary && summary.total > 0);

  const toggleAssetDetails = async () => {
    if (!item.suggestion_id) return;
    if (expandedAssets) {
      setExpandedAssets(false);
      return;
    }
    setExpandedAssets(true);
    setLoadingAssets(true);
    try {
      const res = await apiFetch<{ assets: SuggestionAssetRequest[] }>(
        `/api/v1/suggestions/${item.suggestion_id}/assets`
      );
      setDetailAssets(res.assets || []);
    } catch {
      // Keep Kanban card responsive on transient network hiccup
    } finally {
      setLoadingAssets(false);
    }
  };

  const displayTitle =
    item.video_title ||
    item.suggestion_text ||
    `Mục nội dung #${item.id}`;

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-card)] p-2.5 space-y-2 shadow-[var(--shadow-sm)] text-[12.5px]">
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex flex-wrap items-center gap-1">
          <Badge
            tone={item.kind === "promo" ? "amber" : "emerald"}
            className="text-[10.5px]"
          >
            {item.kind === "promo" ? "Quảng bá" : "Tăng trưởng"}
          </Badge>
          {item.stage === "accepted" && (
            <Badge tone="sky" className="text-[10.5px]">
              Đã nhận dựng
            </Badge>
          )}
          {item.angle && (
            <Badge tone="neutral" className="text-[10.5px]">
              {item.angle}
            </Badge>
          )}
        </div>
        {item.quality_score !== null && (
          <Badge tone="cluster" className="text-[10.5px] tabular-nums">
            ⭐ {item.quality_score.toFixed(1)}
          </Badge>
        )}
      </div>

      {item.video_id !== null ? (
        <Link
          href={`/videos/view?id=${item.video_id}`}
          className="block font-medium text-[var(--text-primary)] hover:text-[var(--c-tx)] leading-snug line-clamp-3 transition-colors"
        >
          {displayTitle}
        </Link>
      ) : (
        <div className="text-[var(--text-primary)] leading-snug line-clamp-3">
          {displayTitle}
        </div>
      )}

      {/* Scene generation progress when video_id is not created yet (mirrors /trends) */}
      {item.video_id === null && hasAssets && summary && (
        <div className="space-y-1.5 pt-0.5">
          <div className="flex flex-wrap items-center justify-between gap-1">
            {summary.generating > 0 ? (
              <Badge tone="amber" className="text-[10.5px] tabular-nums">
                <Loader2 className="w-3 h-3 animate-spin" /> Đang sinh cảnh{" "}
                {summary.ready}/{summary.total}
              </Badge>
            ) : summary.ready > 0 ? (
              <Badge tone="sky" className="text-[10.5px] tabular-nums">
                Muse AI: {summary.ready}/{summary.total} cảnh sẵn sàng
              </Badge>
            ) : (
              <Badge tone="rose" className="text-[10.5px] tabular-nums">
                Lỗi sinh cảnh ({summary.failed + summary.rejected}/
                {summary.total})
              </Badge>
            )}

            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="h-6 px-1.5 text-[11px]"
              onClick={() => void toggleAssetDetails()}
            >
              {expandedAssets ? (
                <>
                  <ChevronUp className="w-3 h-3" /> Ẩn
                </>
              ) : (
                <>
                  <ChevronDown className="w-3 h-3" /> Cảnh AI
                </>
              )}
            </Button>
          </div>

          {expandedAssets && (
            <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 space-y-1.5 text-[11px]">
              {loadingAssets ? (
                <div className="text-[var(--text-muted)] flex items-center gap-1">
                  <Loader2 className="w-3 h-3 animate-spin" /> Đang tải tiến độ
                  cảnh...
                </div>
              ) : detailAssets.length === 0 ? (
                <div className="text-[var(--text-muted)]">
                  Chưa có yêu cầu cảnh chi tiết.
                </div>
              ) : (
                detailAssets.map((ar) => {
                  const meta = ASSET_STATUS_LABELS[ar.status] || {
                    label: ar.status,
                    tone: "neutral" as const,
                  };
                  return (
                    <div
                      key={ar.id}
                      className="flex items-center justify-between gap-1.5"
                    >
                      <span className="truncate text-[var(--text-secondary)]">
                        Nhịp #{ar.beat_idx + 1} ({ar.role})
                      </span>
                      <Badge tone={meta.tone} className="text-[10px] shrink-0">
                        {meta.label}
                      </Badge>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1 border-t border-[var(--border-subtle)] text-[11px] text-[var(--text-muted)]">
        <span className="tabular-nums">#{item.id}</span>
        {item.video_id !== null ? (
          <Link
            href={`/videos/view?id=${item.video_id}`}
            className="inline-flex items-center gap-1 font-semibold text-[var(--c-tx)] hover:underline"
          >
            Video #{item.video_id} <ExternalLink className="w-3 h-3" />
          </Link>
        ) : item.attempts > 0 ? (
          <span className="inline-flex items-center gap-1 text-[var(--st-amber-tx)] tabular-nums">
            <RotateCcw className="w-3 h-3" /> Thử lại {item.attempts}/3
          </span>
        ) : (
          <span>Đề xuất #{item.suggestion_id ?? "—"}</span>
        )}
      </div>
    </div>
  );
}

export function CampaignKanbanBoard({ items }: CampaignKanbanBoardProps) {
  const [showTerminalErrors, setShowTerminalErrors] = useState(false);

  const errorOrDropped = items.filter(
    (it) => it.stage === "failed" || it.stage === "dropped"
  );

  return (
    <div className="space-y-4">
      {/* Horizontal Kanban, one column per KANBAN_COLUMNS entry */}
      <div className="overflow-x-auto pb-2">
        <div
          className="grid gap-3"
          style={{
            gridTemplateColumns: `repeat(${KANBAN_COLUMNS.length}, minmax(150px, 1fr))`,
          }}
        >
          {KANBAN_COLUMNS.map((col) => {
            const colItems = items.filter((it) =>
              col.stages.includes(it.stage)
            );
            return (
              <div
                key={col.id}
                className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/65 p-2.5 flex flex-col min-h-[380px]"
              >
                <div className="flex items-center justify-between gap-1.5 px-1 pb-2.5 mb-2 border-b border-[var(--border-subtle)]">
                  <span className="text-[12.5px] font-bold text-[var(--text-primary)] truncate">
                    {col.label}
                  </span>
                  <Badge tone="neutral" className="text-[11px] tabular-nums">
                    {colItems.length}
                  </Badge>
                </div>

                <div className="space-y-2 flex-1">
                  {colItems.length === 0 ? (
                    <div className="py-8 text-center text-[11.5px] text-[var(--text-muted)]">
                      Trống
                    </div>
                  ) : (
                    colItems.map((it) => (
                      <KanbanItemCard key={it.id} item={it} />
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Collapsible Failed / Dropped section */}
      <div className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-card)]">
        <button
          type="button"
          onClick={() => setShowTerminalErrors((v) => !v)}
          className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left cursor-pointer hover:bg-[var(--bg-elevated)]/50 rounded-[12px] transition-colors"
        >
          <div className="flex items-center gap-2 text-[13px] font-semibold text-[var(--text-primary)]">
            <AlertTriangle className="w-4 h-4 text-[var(--st-rose-tx)]" />
            <span>Lỗi / Bỏ ({errorOrDropped.length})</span>
          </div>
          <span className="inline-flex items-center gap-1 text-[12px] text-[var(--text-muted)]">
            {showTerminalErrors ? (
              <>
                Thu gọn <ChevronUp className="w-4 h-4" />
              </>
            ) : (
              <>
                Mở xem chi tiết <ChevronDown className="w-4 h-4" />
              </>
            )}
          </span>
        </button>

        {showTerminalErrors && (
          <div className="border-t border-[var(--border-subtle)] p-3.5 space-y-2">
            {errorOrDropped.length === 0 ? (
              <div className="text-[12.5px] text-[var(--text-muted)]">
                Không có mục nào bị lỗi hoặc bị loại bỏ trong chiến dịch này.
              </div>
            ) : (
              errorOrDropped.map((it) => (
                <div
                  key={it.id}
                  className="rounded-[10px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/35 px-3.5 py-2.5 flex flex-wrap items-start justify-between gap-3 text-[12.5px]"
                >
                  <div className="space-y-1 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge
                        tone={it.stage === "failed" ? "rose" : "neutral"}
                        className="text-[11px]"
                      >
                        {it.stage === "failed" ? "Lỗi" : "Đã bỏ"}
                      </Badge>
                      <Badge tone="neutral" className="text-[11px]">
                        {it.kind === "promo" ? "Quảng bá" : "Tăng trưởng"}
                      </Badge>
                      <strong className="text-[var(--text-primary)] truncate">
                        {it.video_title ||
                          it.suggestion_text ||
                          `Mục #${it.id}`}
                      </strong>
                    </div>
                    {it.error && (
                      <div className="text-[12px] text-[var(--st-rose-tx)]">
                        Nguyên nhân: {it.error}
                      </div>
                    )}
                  </div>

                  {it.video_id !== null && (
                    <Link
                      href={`/videos/view?id=${it.video_id}`}
                      className="inline-flex items-center gap-1 text-[12px] font-semibold text-[var(--c-tx)] hover:underline shrink-0"
                    >
                      Mở Video #{it.video_id}{" "}
                      <ExternalLink className="w-3.5 h-3.5" />
                    </Link>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
