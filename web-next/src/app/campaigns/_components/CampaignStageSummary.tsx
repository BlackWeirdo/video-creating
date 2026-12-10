"use client";

import React from "react";
import { AlertTriangle } from "lucide-react";
import type { CampaignRecord, CampaignStatus } from "@/app/campaigns/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ModalDialog } from "@/components/ui/overlays";

export const CAMPAIGN_STATUS_BADGE: Record<
  CampaignStatus,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

export function CampaignStageSummary({
  stageCounts,
  holdReason,
  showBadges = true,
}: {
  stageCounts?: Record<string, number>;
  holdReason?: string | null;
  showBadges?: boolean;
}) {
  const counts = stageCounts || {};
  const ideaCnt = (counts.idea || 0) + (counts.accepted || 0);
  const inFlightCnt =
    (counts.assets || 0) +
    (counts.scripting || 0) +
    (counts.rendering || 0) +
    (counts.qa || 0);
  const readyCnt = counts.ready || 0;
  const approvedCnt = counts.approved || 0;
  const postedCnt = (counts.scheduled || 0) + (counts.posted || 0);
  const failedCnt = counts.failed || 0;

  if (!showBadges && !holdReason) return null;

  return (
    <div className="space-y-2.5">
      {showBadges && (
        <div className="flex flex-wrap gap-1.5">
          <Badge tone="neutral" className="tabular-nums">
            Ý tưởng: {ideaCnt}
          </Badge>
          <Badge tone="sky" className="tabular-nums">
            Đang sản xuất: {inFlightCnt}
          </Badge>
          <Badge tone="emerald" className="tabular-nums">
            Sẵn sàng duyệt: {readyCnt}
          </Badge>
          {approvedCnt > 0 && (
            <Badge tone="amber" className="tabular-nums">
              Đã duyệt · chờ lịch: {approvedCnt}
            </Badge>
          )}
          <Badge tone="cluster" className="tabular-nums">
            Lên lịch / Đăng: {postedCnt}
          </Badge>
          {failedCnt > 0 && (
            <Badge tone="rose" className="tabular-nums">
              Lỗi: {failedCnt}
            </Badge>
          )}
        </div>
      )}

      {holdReason && (
        <div
          role="status"
          className="rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)] flex items-start gap-2"
        >
          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
          <span>{holdReason}</span>
        </div>
      )}
    </div>
  );
}

export function EndCampaignDialog({
  target,
  busy,
  onCancel,
  onConfirm,
}: {
  target: CampaignRecord | null;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <ModalDialog
      open={Boolean(target)}
      onOpenChange={(open) => {
        if (!open && !busy) onCancel();
      }}
      title="Kết thúc chiến dịch"
      description={
        target
          ? `Kết thúc chiến dịch "${target.name}"? Chiến dịch đã kết thúc không thể mở lại; Conductor sẽ ngừng tạo ý tưởng mới cho chiến dịch này.`
          : ""
      }
    >
      <div className="flex justify-end gap-2 pt-2">
        <Button
          type="button"
          variant="secondary"
          disabled={busy}
          onClick={onCancel}
        >
          Hủy
        </Button>
        <Button
          type="button"
          variant="danger"
          disabled={busy}
          onClick={onConfirm}
        >
          Xác nhận kết thúc
        </Button>
      </div>
    </ModalDialog>
  );
}
