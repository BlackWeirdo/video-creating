"use client";

import React from "react";
import { CheckCircle2, Loader2, Sparkles } from "lucide-react";
import type { Offer } from "@/app/offers/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import { ModalDialog } from "@/components/ui/overlays";
import { ChannelBootstrapDraft } from "@/app/settings/_components/channel-profile-types";

export function ChannelBootstrapModal({
  open,
  onOpenChange,
  bootstrapNiche,
  setBootstrapNiche,
  bootstrapOfferId,
  setBootstrapOfferId,
  workspaceOffers,
  bootstrapGenerating,
  bootstrapApplying,
  bootstrapDraft,
  tickedIndices,
  setTickedIndices,
  onGenerate,
  onApply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  bootstrapNiche: string;
  setBootstrapNiche: (v: string) => void;
  bootstrapOfferId: string;
  setBootstrapOfferId: (v: string) => void;
  workspaceOffers: Offer[];
  bootstrapGenerating: boolean;
  bootstrapApplying: boolean;
  bootstrapDraft: ChannelBootstrapDraft | null;
  tickedIndices: Record<number, boolean>;
  setTickedIndices: React.Dispatch<React.SetStateAction<Record<number, boolean>>>;
  onGenerate: () => Promise<void>;
  onApply: () => Promise<void>;
}) {
  return (
    <ModalDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Khởi tạo kênh bằng AI"
      description="AI sẽ đề xuất từ khóa/hashtag theo đúng các nguồn xu hướng đang Sẵn sàng (ready), ngưỡng lọc video Hot và Persona mẫu để bạn duyệt chọn trước khi lưu."
    >
      <div className="space-y-4 max-h-[72vh] overflow-y-auto pr-1">
        <div className="grid md:grid-cols-2 gap-3">
          <div>
            <FieldLabel htmlFor="bs-niche">Ngách nội dung của kênh *</FieldLabel>
            <TextInput
              id="bs-niche"
              value={bootstrapNiche}
              onChange={(e) => setBootstrapNiche(e.target.value)}
              placeholder="VD: Chăm sóc da dầu mụn, Đồ gia dụng thông minh..."
            />
          </div>
          <div>
            <FieldLabel htmlFor="bs-offer">Gắn kèm Offer (tùy chọn)</FieldLabel>
            <SelectBox
              id="bs-offer"
              value={bootstrapOfferId}
              onChange={(e) => setBootstrapOfferId(e.target.value)}
            >
              <option value="">Chỉ khởi tạo theo ngách chung</option>
              {workspaceOffers.map((o) => (
                <option key={o.id} value={String(o.id)}>
                  {o.name} ({o.kind === "affiliate" ? "Affiliate" : "Own"})
                </option>
              ))}
            </SelectBox>
          </div>
        </div>

        <div className="flex justify-end">
          <Button
            type="button"
            size="sm"
            disabled={bootstrapGenerating || bootstrapApplying}
            onClick={() => void onGenerate()}
          >
            {bootstrapGenerating ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang sinh bản nháp...
              </>
            ) : (
              <>
                <Sparkles className="w-3.5 h-3.5" />{" "}
                {bootstrapDraft ? "Sinh lại bản nháp" : "Sinh bản nháp bằng AI"}
              </>
            )}
          </Button>
        </div>

        {bootstrapDraft && (
          <div className="space-y-3.5 border-t border-[var(--border-subtle)] pt-3.5">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-bold text-[var(--text-primary)]">
                  Mục theo dõi xu hướng đề xuất ({bootstrapDraft.watch_items.length})
                </span>
                {bootstrapDraft.watch_items.length > 0 && (
                  <button
                    type="button"
                    className="text-[12px] text-[var(--c-icon)] hover:underline cursor-pointer"
                    onClick={() => {
                      const allSelected = bootstrapDraft.watch_items.every(
                        (_, idx) => Boolean(tickedIndices[idx])
                      );
                      const next: Record<number, boolean> = {};
                      bootstrapDraft.watch_items.forEach((_, idx) => {
                        next[idx] = !allSelected;
                      });
                      setTickedIndices(next);
                    }}
                  >
                    Đảo chọn tất cả
                  </button>
                )}
              </div>

              {bootstrapDraft.watch_items.length === 0 ? (
                <p className="text-[12px] text-[var(--st-amber-tx)] rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2">
                  Hiện chưa có nguồn xu hướng nào ở trạng thái Sẵn sàng (ready). Bạn vẫn có thể áp dụng Ngách, ngưỡng Hot và Persona ngay bây giờ, sau đó thêm khóa YouTube / Apify ở thẻ Kho Khóa API.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {bootstrapDraft.watch_items.map((item, idx) => (
                    <label
                      key={`${item.source}-${item.kind}-${item.value}-${idx}`}
                      className="flex items-center gap-2.5 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[12.5px] cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(tickedIndices[idx])}
                        onChange={(e) =>
                          setTickedIndices((prev) => ({
                            ...prev,
                            [idx]: e.target.checked,
                          }))
                        }
                      />
                      <Badge tone="cluster">
                        {item.source} • {item.kind}
                      </Badge>
                      <span className="font-medium text-[var(--text-primary)]">
                        {item.value}
                      </span>
                    </label>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-[12.5px] space-y-1">
              <div className="font-semibold text-[var(--text-primary)]">
                Ngưỡng lọc video Hot &amp; Persona dự kiến:
              </div>
              <div className="text-[var(--text-secondary)]">
                Lượt xem tối thiểu:{" "}
                <strong>
                  {bootstrapDraft.hot_thresholds.min_views.toLocaleString("vi-VN")}
                </strong>{" "}
                • Outlier:{" "}
                <strong>{bootstrapDraft.hot_thresholds.min_outlier_mult}x</strong>
              </div>
              {bootstrapDraft.persona.voice && (
                <div className="text-[var(--text-secondary)]">
                  Giọng điệu: {bootstrapDraft.persona.voice}
                </div>
              )}
              {bootstrapDraft.persona.audience && (
                <div className="text-[var(--text-secondary)]">
                  Khán giả: {bootstrapDraft.persona.audience}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <Button
                type="button"
                variant="secondary"
                disabled={bootstrapApplying}
                onClick={() => onOpenChange(false)}
              >
                Đóng
              </Button>
              <Button
                type="button"
                disabled={bootstrapApplying}
                onClick={() => void onApply()}
              >
                {bootstrapApplying ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang áp dụng...
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="w-3.5 h-3.5" /> Áp dụng cho kênh
                  </>
                )}
              </Button>
            </div>
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
