"use client";

import React from "react";
import { Film, Sparkles } from "lucide-react";
import type { SuggestionItem } from "@/app/trends/types";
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

export function SuggestionsList({
  suggestions,
  onAction,
}: {
  suggestions: SuggestionItem[];
  onAction: (id: number, action: "accept" | "dismiss") => Promise<void>;
}) {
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
        <div className="space-y-2 max-h-56 overflow-y-auto">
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
            );
          })}
        </div>
      )}
    </div>
  );
}
