"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Loader2,
  Pause,
  Play,
  Plus,
  Rocket,
  Square,
  Tag,
  Zap,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type {
  CampaignRecord,
  CampaignStatus,
  ConductorTickResult,
} from "@/app/campaigns/types";
import { CampaignWizardModal } from "@/app/campaigns/_components/CampaignWizardModal";
import { PageHeader } from "@/components/vc/PageHeader";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ModalDialog } from "@/components/ui/overlays";

const STATUS_BADGE: Record<
  CampaignStatus,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

export default function CampaignsPage() {
  const router = useRouter();
  const { activeWorkspaceId, activeWorkspace } = useWorkspace();
  const [wizardOpen, setWizardOpen] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [endTarget, setEndTarget] = useState<CampaignRecord | null>(null);

  const { data, loading, error, reload } = useApiQuery<{
    campaigns: CampaignRecord[];
    workspace_id: number;
  }>(
    (signal) =>
      apiFetch(`/api/v1/campaigns?workspace_id=${activeWorkspaceId}`, {
        signal,
      }),
    [activeWorkspaceId],
    { fallbackError: "Không thể tải danh sách chiến dịch" }
  );

  const campaigns = data?.campaigns || [];
  const activeCount = campaigns.filter((c) => c.status === "active").length;

  const runTickNow = async (camp: CampaignRecord) => {
    setBusyId(camp.id);
    try {
      const res = await apiFetch<{ result: ConductorTickResult }>(
        `/api/v1/campaigns/${camp.id}/tick`,
        { method: "POST" }
      );
      const r = res.result;
      toast.success(
        `Đã chạy điều phối "${camp.name}": tạo mới ${r.created}, đẩy tiếp ${r.advanced}, chờ ngân sách ${r.held_by_budget}.`
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể chạy lượt điều phối"
      );
    } finally {
      setBusyId(null);
    }
  };

  const togglePauseResume = async (camp: CampaignRecord) => {
    setBusyId(camp.id);
    try {
      if (camp.status === "active") {
        await apiFetch(`/api/v1/campaigns/${camp.id}/pause`, {
          method: "POST",
        });
        toast.info(`Đã tạm dừng chiến dịch "${camp.name}".`);
      } else if (camp.status === "paused") {
        await apiFetch(`/api/v1/campaigns/${camp.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "active" }),
        });
        toast.success(`Đã tiếp tục chiến dịch "${camp.name}".`);
      }
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật trạng thái chiến dịch"
      );
    } finally {
      setBusyId(null);
    }
  };

  const confirmEndCampaign = async () => {
    if (!endTarget) return;
    const target = endTarget;
    setBusyId(target.id);
    try {
      await apiFetch(`/api/v1/campaigns/${target.id}/end`, { method: "POST" });
      toast.info(`Đã kết thúc chiến dịch "${target.name}".`);
      setEndTarget(null);
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể kết thúc chiến dịch"
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <PageHeader
        icon={<Rocket className="w-5 h-5" />}
        title="Chiến dịch & Điều phối Sản xuất"
        badges={
          <Badge tone="cluster" className="tabular-nums">
            {activeCount} đang chạy / {campaigns.length} chiến dịch
          </Badge>
        }
        description={`Đặt mục tiêu sản lượng ngày cho kênh "${activeWorkspace?.name || `#${activeWorkspaceId}`}"; Campaign Conductor tự động săn ý tưởng theo tỷ lệ Tăng trưởng / Quảng bá, sinh cảnh, dựng video và dừng ở cột Sẵn sàng chờ bạn duyệt.`}
        actions={
          <Button type="button" onClick={() => setWizardOpen(true)}>
            <Plus className="w-4 h-4" /> Tạo Chiến dịch Mới
          </Button>
        }
      />

      {error && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      )}

      {loading && !data ? (
        <Card className="py-12 flex items-center justify-center gap-2 text-[13.5px] text-[var(--text-muted)]">
          <Loader2 className="w-4 h-4 animate-spin" /> Đang tải chiến dịch...
        </Card>
      ) : campaigns.length === 0 ? (
        <Card className="py-12 px-6 text-center space-y-3">
          <Rocket className="w-8 h-8 mx-auto text-[var(--c-icon)]" />
          <div className="text-[15px] font-bold text-[var(--text-primary)]">
            Kênh này chưa có Chiến dịch tự động nào
          </div>
          <p className="text-[13px] text-[var(--text-muted)] max-w-lg mx-auto">
            Chỉ cần tạo một chiến dịch (chọn Offer bán hàng hoặc chế độ Chỉ kéo
            traffic), hệ thống sẽ tự động vận hành dây chuyền từ ý tưởng tới
            video chờ duyệt mỗi ngày và gửi báo cáo Telegram lúc 20:00.
          </p>
          <div className="pt-1">
            <Button type="button" onClick={() => setWizardOpen(true)}>
              <Plus className="w-4 h-4" /> Khởi tạo Chiến dịch Đầu Tiên
            </Button>
          </div>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {campaigns.map((camp) => {
            const stMeta = STATUS_BADGE[camp.status] || STATUS_BADGE.active;
            const counts = camp.stage_counts || {};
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
            const isBusy = busyId === camp.id;

            return (
              <Card
                key={camp.id}
                className="flex flex-col justify-between gap-4"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2.5">
                    <div className="min-w-0">
                      <Link
                        href={`/campaigns/${camp.id}`}
                        className="text-[15.5px] font-bold text-[var(--text-primary)] hover:text-[var(--c-tx)] transition-colors block truncate"
                      >
                        {camp.name}
                      </Link>
                      <div className="flex flex-wrap items-center gap-1.5 mt-1 text-[12px] text-[var(--text-muted)]">
                        {camp.offer ? (
                          <span className="inline-flex items-center gap-1">
                            <Tag className="w-3.5 h-3.5 text-[var(--c-icon)]" />
                            Offer: <strong>{camp.offer.name}</strong>
                          </span>
                        ) : (
                          <span>Chế độ: Chỉ kéo traffic (100% tăng trưởng)</span>
                        )}
                        <span>•</span>
                        <span className="tabular-nums">
                          Mục tiêu: <strong>{camp.daily_target}</strong>{" "}
                          video/ngày
                        </span>
                      </div>
                    </div>
                    <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                  </div>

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

                  {camp.hold_reason && (
                    <div
                      role="status"
                      className="rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)] flex items-start gap-2"
                    >
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                      <span>{camp.hold_reason}</span>
                    </div>
                  )}
                </div>

                <div className="pt-3 border-t border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {camp.status === "active" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={isBusy}
                        onClick={() => void runTickNow(camp)}
                        title="Chạy tay một lượt điều phối cho chiến dịch này"
                      >
                        {isBusy ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <Zap className="w-3.5 h-3.5" />
                        )}
                        Chạy ngay
                      </Button>
                    )}

                    {camp.status !== "ended" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        disabled={isBusy}
                        onClick={() => void togglePauseResume(camp)}
                      >
                        {camp.status === "active" ? (
                          <>
                            <Pause className="w-3.5 h-3.5" /> Tạm dừng
                          </>
                        ) : (
                          <>
                            <Play className="w-3.5 h-3.5" /> Tiếp tục
                          </>
                        )}
                      </Button>
                    )}

                    {camp.status !== "ended" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        disabled={isBusy}
                        onClick={() => setEndTarget(camp)}
                      >
                        <Square className="w-3.5 h-3.5" /> Kết thúc
                      </Button>
                    )}
                  </div>

                  <Button asChild size="sm">
                    <Link href={`/campaigns/${camp.id}`}>
                      Mở Bảng Kanban <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <CampaignWizardModal
        open={wizardOpen}
        onOpenChange={setWizardOpen}
        onCreated={(created) => {
          void reload();
          router.push(`/campaigns/${created.id}`);
        }}
      />

      <ModalDialog
        open={Boolean(endTarget)}
        onOpenChange={(o) => {
          if (!o && (endTarget === null || busyId !== endTarget.id)) {
            setEndTarget(null);
          }
        }}
        title="Kết thúc chiến dịch"
        description={
          endTarget
            ? `Kết thúc chiến dịch "${endTarget.name}"? Chiến dịch đã kết thúc không thể mở lại; Conductor sẽ ngừng tạo ý tưởng mới cho chiến dịch này.`
            : ""
        }
      >
        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="secondary"
            disabled={endTarget !== null && busyId === endTarget.id}
            onClick={() => setEndTarget(null)}
          >
            Hủy
          </Button>
          <Button
            type="button"
            variant="danger"
            disabled={endTarget !== null && busyId === endTarget.id}
            onClick={() => void confirmEndCampaign()}
          >
            Xác nhận kết thúc
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
