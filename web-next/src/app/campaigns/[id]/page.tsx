"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Kanban,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Rocket,
  Square,
  Tag,
  Zap,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type {
  CampaignRecord,
  CampaignStatus,
  ConductorTickResult,
  ContentItemRecord,
} from "@/app/campaigns/types";
import { CampaignKanbanBoard } from "@/app/campaigns/_components/CampaignKanbanBoard";
import { CampaignResultsTab } from "@/app/campaigns/_components/CampaignResultsTab";
import { PageHeader } from "@/components/vc/PageHeader";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectBox } from "@/components/ui/form-controls";
import {
  ModalDialog,
  TabPanel,
  TabsBar,
  TabsRoot,
  TabTrigger,
} from "@/components/ui/overlays";

const STATUS_BADGE: Record<
  CampaignStatus,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

interface CampaignKanbanBundle {
  campaign: CampaignRecord;
  items: ContentItemRecord[];
}

export default function CampaignDetailKanbanPage() {
  const params = useParams<{ id: string }>();
  const campaignId = Number(params?.id || 0);
  const [activeTab, setActiveTab] = useState<string>("kanban");
  const [busyAction, setBusyAction] = useState(false);
  const [endTarget, setEndTarget] = useState<CampaignRecord | null>(null);

  const { data, loading, error, reload } = useApiQuery<CampaignKanbanBundle>(
    (signal) =>
      apiFetch<CampaignKanbanBundle>(`/api/v1/campaigns/${campaignId}/items`, {
        signal,
      }),
    [campaignId],
    {
      enabled: campaignId > 0,
      fallbackError: "Không thể tải bảng Kanban của chiến dịch",
    }
  );

  const campaign = data?.campaign || null;
  const items = data?.items || [];

  const hasInFlightItems = items.some(
    (it) =>
      it.stage !== "posted" && it.stage !== "failed" && it.stage !== "dropped"
  );
  const shouldPoll = Boolean(
    activeTab === "kanban" &&
      campaign &&
      (campaign.status === "active" || hasInFlightItems)
  );

  // Poll on the same 3500ms cadence as `/trends`, skipping hidden tabs
  useEffect(() => {
    if (!shouldPoll) return;
    const timer = window.setInterval(() => {
      if (
        typeof document !== "undefined" &&
        document.visibilityState === "hidden"
      ) {
        return;
      }
      void reload();
    }, 3500);
    return () => window.clearInterval(timer);
  }, [shouldPoll, reload]);

  const handleManualTick = async () => {
    if (!campaign) return;
    setBusyAction(true);
    try {
      const res = await apiFetch<{ result: ConductorTickResult }>(
        `/api/v1/campaigns/${campaign.id}/tick`,
        { method: "POST" }
      );
      const r = res.result;
      toast.success(
        `Đã chạy lượt điều phối: tạo mới ${r.created}, đẩy tiếp ${r.advanced}, chờ ngân sách ${r.held_by_budget}, thiếu xu hướng ${r.no_candidates}.`
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể chạy lượt điều phối"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handlePauseResume = async () => {
    if (!campaign) return;
    setBusyAction(true);
    try {
      if (campaign.status === "active") {
        await apiFetch(`/api/v1/campaigns/${campaign.id}/pause`, {
          method: "POST",
        });
        toast.info("Đã tạm dừng chiến dịch.");
      } else if (campaign.status === "paused") {
        await apiFetch(`/api/v1/campaigns/${campaign.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "active" }),
        });
        toast.success("Đã tiếp tục chiến dịch.");
      }
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật trạng thái chiến dịch"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const confirmEnd = async () => {
    if (!endTarget) return;
    setBusyAction(true);
    try {
      await apiFetch(`/api/v1/campaigns/${endTarget.id}/end`, {
        method: "POST",
      });
      toast.info("Đã kết thúc chiến dịch.");
      setEndTarget(null);
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể kết thúc chiến dịch"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleAutonomyChange = async (nextLevel: number) => {
    if (!campaign || nextLevel === campaign.autonomy_level) return;
    setBusyAction(true);
    try {
      await apiFetch(`/api/v1/campaigns/${campaign.id}`, {
        method: "PATCH",
        body: JSON.stringify({ autonomy_level: nextLevel }),
      });
      toast.success(
        nextLevel === 3
          ? "Đã nâng chiến dịch lên Mức tự động 3 (tự động hoàn toàn, chỉ nhận digest)."
          : nextLevel === 2
            ? "Đã chuyển chiến dịch sang Mức tự động 2 (tự duyệt khi đạt chuẩn)."
            : "Đã chuyển chiến dịch về Mức tự động 1 (chờ duyệt)."
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể đổi mức tự động"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleHookVariantsChange = async (nextVariants: number) => {
    if (!campaign || nextVariants === (campaign.hook_variants ?? 1)) return;
    setBusyAction(true);
    try {
      await apiFetch(`/api/v1/campaigns/${campaign.id}`, {
        method: "PATCH",
        body: JSON.stringify({ hook_variants: nextVariants }),
      });
      toast.success(
        `Đã đặt số biến thể hook cho video promo thành ${nextVariants}.`
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể cập nhật số biến thể hook"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleToggleAcceptPromotions = async () => {
    if (!campaign || campaign.status === "ended") return;
    const nextVal = !campaign.accept_promotions;
    setBusyAction(true);
    try {
      await apiFetch(`/api/v1/campaigns/${campaign.id}`, {
        method: "PATCH",
        body: JSON.stringify({ accept_promotions: nextVal }),
      });
      toast.success(
        nextVal
          ? "Đã bật nhận quảng bá từ bộ phân phối."
          : "Đã tắt nhận quảng bá từ bộ phân phối."
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật cài đặt nhận quảng bá"
      );
    } finally {
      setBusyAction(false);
    }
  };

  const stMeta = campaign
    ? STATUS_BADGE[campaign.status] || STATUS_BADGE.active
    : STATUS_BADGE.active;
  const elig = campaign?.autonomy_eligibility;
  const elig3 = campaign?.autonomy_level3_eligibility;
  const readyCount = items.filter((it) => it.stage === "ready").length;

  return (
    <div className="max-w-[1440px] mx-auto space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href="/campaigns"
          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <ArrowLeft className="w-4 h-4" /> Danh sách Chiến dịch
        </Link>

        {readyCount > 0 && (
          <Button asChild size="sm" variant="emerald">
            <Link href="/approval">
              <CheckCircle2 className="w-3.5 h-3.5" /> Mở Hàng chờ Duyệt (
              {readyCount} video sẵn sàng)
            </Link>
          </Button>
        )}
      </div>

      <PageHeader
        icon={<Rocket className="w-5 h-5" />}
        title={campaign ? campaign.name : `Chiến dịch #${campaignId}`}
        badges={
          campaign ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
              <Badge tone="cluster" className="tabular-nums">
                Mục tiêu: {campaign.daily_target} video/ngày
              </Badge>
              <Badge
                tone={
                  campaign.autonomy_level >= 2 ? "emerald" : "neutral"
                }
              >
                {campaign.autonomy_level === 3
                  ? "Mức tự động 3 (chỉ nhận digest)"
                  : campaign.autonomy_level === 2
                    ? "Mức tự động 2 (tự duyệt)"
                    : "Mức tự động 1 (chờ duyệt)"}
              </Badge>
            </div>
          ) : undefined
        }
        description={
          campaign
            ? campaign.offer
              ? `Gắn Offer "${campaign.offer.name}" (${campaign.offer.kind === "affiliate" ? "Affiliate" : "Sản phẩm của tôi"}) — tự động chia tỷ lệ Tăng trưởng / Quảng bá theo giai đoạn kênh.`
              : "Chế độ Chỉ kéo traffic — 100% nội dung tăng trưởng (growth) nuôi kênh."
            : "Theo dõi trực quan tiến trình từng mục nội dung từ Ý tưởng tới Đã đăng."
        }
        actions={
          campaign ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={loading}
                onClick={() => void reload()}
              >
                <RefreshCw className="w-3.5 h-3.5" /> Làm mới
              </Button>
              {campaign.status === "active" && (
                <Button
                  type="button"
                  size="sm"
                  disabled={busyAction}
                  onClick={() => void handleManualTick()}
                >
                  {busyAction ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Zap className="w-3.5 h-3.5" />
                  )}
                  Chạy điều phối ngay
                </Button>
              )}
              {campaign.status !== "ended" && (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={busyAction}
                  onClick={() => void handlePauseResume()}
                >
                  {campaign.status === "active" ? (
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
              {campaign.status !== "ended" && (
                <Button
                  type="button"
                  size="sm"
                  variant="danger"
                  disabled={busyAction}
                  onClick={() => setEndTarget(campaign)}
                >
                  <Square className="w-3.5 h-3.5" /> Kết thúc
                </Button>
              )}
            </div>
          ) : undefined
        }
      />

      {campaign && (
        <div className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
            <span className="font-semibold text-[var(--text-primary)]">
              Mức tự động hóa:
            </span>
            {campaign.autonomy_level === 3 ? (
              <>
                <Badge tone="emerald">Mức tự động 3 (chỉ nhận digest)</Badge>
                <span className="text-[var(--text-muted)]">
                  Tự duyệt trong ngưỡng ngày, không gửi thông báo từng video lên Telegram.
                </span>
              </>
            ) : campaign.autonomy_level === 2 ? (
              <>
                {elig3?.eligible ? (
                  <Badge tone="emerald">Đủ điều kiện nâng mức 3</Badge>
                ) : (
                  <Badge tone="amber" className="tabular-nums">
                    {elig3?.days_at_level2 ?? 0}/{elig3?.needed_days ?? 14} ngày ở mức 2 ·{" "}
                    {elig3?.auto_approved ?? 0}/{elig3?.needed_approved ?? 10} video tự duyệt
                  </Badge>
                )}
                {elig3?.reason && (
                  <span className="text-[var(--text-muted)]">{elig3.reason}</span>
                )}
              </>
            ) : (
              <>
                {elig?.eligible ? (
                  <Badge tone="emerald">Đủ điều kiện nâng mức 2</Badge>
                ) : (
                  <Badge tone="amber" className="tabular-nums">
                    {elig?.clean ?? 0}/{elig?.needed ?? 10} video duyệt không sửa
                  </Badge>
                )}
                {elig?.reason && (
                  <span className="text-[var(--text-muted)]">{elig.reason}</span>
                )}
              </>
            )}
          </div>

          {campaign.status !== "ended" && (
            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex items-center gap-2 text-[12.5px] font-medium text-[var(--text-primary)] cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={Boolean(campaign.accept_promotions)}
                  disabled={busyAction}
                  onChange={() => void handleToggleAcceptPromotions()}
                  className="h-4 w-4 rounded border-[var(--border-subtle)] accent-[var(--c-icon)]"
                />
                Nhận quảng bá từ bộ phân phối
              </label>
              <div className="flex flex-col gap-0.5">
                <SelectBox
                  aria-label="Số biến thể hook cho video promo (1–3)"
                  value={String(campaign.hook_variants ?? 1)}
                  disabled={busyAction}
                  onChange={(e) =>
                    void handleHookVariantsChange(Number(e.target.value))
                  }
                  className="w-[240px]"
                >
                  <option value="1">1 biến thể hook (mặc định)</option>
                  <option value="2">2 biến thể hook (promo)</option>
                  <option value="3">3 biến thể hook (promo)</option>
                </SelectBox>
                <span className="text-[11px] text-[var(--text-muted)]">
                  Chỉ dùng khi campaign ở mức 2 trở lên; mỗi biến thể tốn 1 lượt dựng.
                </span>
              </div>
              <div className="w-[290px]">
                <SelectBox
                  aria-label="Chọn mức tự động chiến dịch"
                  value={String(campaign.autonomy_level)}
                  disabled={busyAction}
                  onChange={(e) =>
                    void handleAutonomyChange(Number(e.target.value))
                  }
                >
                  <option value="1">Mức 1 — Luôn chờ duyệt</option>
                  <option
                    value="2"
                    disabled={!elig?.eligible && campaign.autonomy_level < 2}
                  >
                    Mức 2 — Tự duyệt khi đạt chuẩn
                    {!elig?.eligible && campaign.autonomy_level < 2
                      ? " (Chưa đủ điều kiện)"
                      : ""}
                  </option>
                  <option
                    value="3"
                    disabled={
                      campaign.autonomy_level < 3 &&
                      (campaign.autonomy_level !== 2 || !elig3?.eligible)
                    }
                  >
                    Mức 3 — Tự động hoàn toàn (chỉ nhận digest)
                    {campaign.autonomy_level < 3 &&
                    (campaign.autonomy_level !== 2 || !elig3?.eligible)
                      ? " (Chưa đủ điều kiện)"
                      : ""}
                  </option>
                </SelectBox>
              </div>
            </div>
          )}
        </div>
      )}

      {campaign?.offer && campaign.offer.status !== "active" && (
        <div
          role="status"
          className="rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-2.5 text-[12.5px] text-[var(--st-amber-tx)] flex items-center gap-2"
        >
          <Tag className="w-4 h-4 shrink-0" />
          <span>
            Offer gắn kèm hiện ở trạng thái{" "}
            <strong>{campaign.offer.status}</strong>; Conductor tự động chuyển
            sang tạo 100% nội dung tăng trưởng cho tới khi Offer hoạt động lại.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      )}

      <TabsRoot
        value={activeTab}
        onValueChange={setActiveTab}
        className="space-y-4"
      >
        <TabsBar aria-label="Chế độ xem chiến dịch">
          <TabTrigger value="kanban">
            <Kanban className="w-4 h-4" /> Bảng Kanban
          </TabTrigger>
          <TabTrigger value="results">
            <BarChart3 className="w-4 h-4" /> Kết quả
          </TabTrigger>
        </TabsBar>

        <TabPanel value="kanban">
          {loading && !data ? (
            <Card className="py-14 flex items-center justify-center gap-2 text-[13.5px] text-[var(--text-muted)]">
              <Loader2 className="w-4 h-4 animate-spin" /> Đang tải bảng
              Kanban...
            </Card>
          ) : (
            <div className="space-y-3">
              {campaign?.hold_reason && (
                <div
                  role="status"
                  className="rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-2.5 text-[12.5px] text-[var(--st-amber-tx)] flex items-start gap-2"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{campaign.hold_reason}</span>
                </div>
              )}
              <CampaignKanbanBoard items={items} />
            </div>
          )}
        </TabPanel>

        <TabPanel value="results">
          <CampaignResultsTab
            campaignId={campaignId}
            workspaceId={campaign?.workspace_id || 1}
          />
        </TabPanel>
      </TabsRoot>

      <ModalDialog
        open={Boolean(endTarget)}
        onOpenChange={(o) => {
          if (!o && !busyAction) setEndTarget(null);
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
            disabled={busyAction}
            onClick={() => setEndTarget(null)}
          >
            Hủy
          </Button>
          <Button
            type="button"
            variant="danger"
            disabled={busyAction}
            onClick={() => void confirmEnd()}
          >
            Xác nhận kết thúc
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
