"use client";

import React from "react";
import {
  ExternalLink,
  PauseCircle,
  Pencil,
  PlayCircle,
  Tag,
  Trash2,
} from "lucide-react";
import type { Offer } from "@/app/offers/types";
import { STATUS_LABELS } from "@/app/offers/_components/offer-constants";
import { ProductImagesManager } from "@/app/products/ProductImagesControl";
import { EmptyState } from "@/components/vc/StatCard";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function OffersGrid({
  offers,
  onEdit,
  onToggleStatus,
  onRequestDelete,
  onReload,
  onError,
}: {
  offers: Offer[];
  onEdit: (offer: Offer) => void;
  onToggleStatus: (offer: Offer) => Promise<void>;
  onRequestDelete: (offer: Offer) => void;
  onReload: () => Promise<void>;
  onError: (msg: string) => void;
}) {
  if (offers.length === 0) {
    return (
      <EmptyState
        icon={<Tag className="w-5 h-5" />}
        title="Chưa có Offer nào trong kênh này"
        description="Dán link sản phẩm hoặc nhập tay ở khung trên để sẵn sàng đưa vào Chiến dịch tự động."
      />
    );
  }

  return (
    <div className="grid md:grid-cols-2 gap-4">
      {offers.map((offer) => {
        const statusTone =
          offer.status === "active"
            ? "emerald"
            : offer.status === "paused"
              ? "amber"
              : "neutral";
        return (
          <Card key={offer.id} className="space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <h3 className="text-[15px] font-bold text-[var(--text-primary)]">
                  {offer.name || offer.product?.name || `Offer #${offer.id}`}
                </h3>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone="cluster">
                    {offer.kind === "affiliate" ? "Affiliate" : "Sản phẩm riêng"}
                  </Badge>
                  <Badge tone={statusTone}>{STATUS_LABELS[offer.status]}</Badge>
                  {offer.network && (
                    <Badge tone="neutral">{offer.network}</Badge>
                  )}
                  {offer.kind === "affiliate" && offer.attributable === false && (
                    <Badge tone="amber">Chưa đo được theo video</Badge>
                  )}
                  {offer.checked_at && offer.check?.status === "ok" && (
                    <Badge tone="emerald">Đã kiểm</Badge>
                  )}
                  {offer.checked_at && offer.check?.status === "unverified" && (
                    <Badge tone="neutral">Chưa kiểm được</Badge>
                  )}
                  {offer.checked_at && offer.check?.status === "blocked" && (
                    <Badge tone="rose">
                      Bị giữ: {offer.check.reason || "không đạt kiểm tra"}
                    </Badge>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  aria-label={`Chỉnh sửa ${offer.name}`}
                  onClick={() => onEdit(offer)}
                >
                  <Pencil className="w-4 h-4 text-[var(--text-secondary)]" />
                </Button>
                {offer.status !== "expired" && (
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={
                      offer.status === "active"
                        ? `Tạm dừng ${offer.name}`
                        : `Kích hoạt ${offer.name}`
                    }
                    onClick={() => void onToggleStatus(offer)}
                  >
                    {offer.status === "active" ? (
                      <PauseCircle className="w-4 h-4 text-[var(--st-amber-tx)]" />
                    ) : (
                      <PlayCircle className="w-4 h-4 text-[var(--c-icon)]" />
                    )}
                  </Button>
                )}
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  aria-label={`Xóa ${offer.name}`}
                  onClick={() => onRequestDelete(offer)}
                >
                  <Trash2 className="w-4 h-4 text-[var(--st-rose-tx)]" />
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[12.5px] text-[var(--text-secondary)]">
              {offer.price !== null && offer.price !== undefined && (
                <div>
                  <span className="text-[var(--text-muted)]">Giá: </span>
                  <strong className="tabular-nums">
                    {offer.price.toLocaleString("vi-VN")} {offer.currency}
                  </strong>
                </div>
              )}
              {offer.commission_pct !== null &&
                offer.commission_pct !== undefined && (
                  <div>
                    <span className="text-[var(--text-muted)]">Hoa hồng: </span>
                    <strong className="tabular-nums">
                      {offer.commission_pct}%
                    </strong>
                  </div>
                )}
            </div>

            {offer.checked_at && (
              <div className="text-[11.5px] text-[var(--text-muted)]">
                Kiểm trước đăng:{" "}
                <span className="tabular-nums">
                  {new Date(offer.checked_at).toLocaleString("vi-VN")}
                </span>
              </div>
            )}

            {(offer.affiliate_url || offer.source_url) && (
              <div className="flex flex-wrap gap-3 text-[12px]">
                {offer.affiliate_url && (
                  <a
                    href={offer.affiliate_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[var(--c-icon)] hover:underline truncate max-w-full"
                  >
                    <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    Link Affiliate
                  </a>
                )}
                {offer.source_url && (
                  <a
                    href={offer.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:underline truncate max-w-full"
                  >
                    <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    Trang gốc
                  </a>
                )}
              </div>
            )}

            {offer.profile?.usp && offer.profile.usp.length > 0 && (
              <div className="text-[12px] text-[var(--text-secondary)] space-y-1">
                <div className="font-semibold text-[var(--text-muted)]">
                  USP chính:
                </div>
                <ul className="list-disc pl-4 space-y-0.5">
                  {offer.profile.usp.slice(0, 3).map((u, idx) => (
                    <li key={idx}>{u}</li>
                  ))}
                </ul>
              </div>
            )}

            {offer.product && (
              <ProductImagesManager
                product={offer.product}
                inputIdPrefix={`of-prd-upload-${offer.id}`}
                onReload={onReload}
                onError={onError}
              />
            )}
          </Card>
        );
      })}
    </div>
  );
}
