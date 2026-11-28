"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Loader2,
  Megaphone,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Square,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  TextareaBox,
  TextInput,
} from "@/components/ui/form-controls";

interface PromotionAssignmentRow {
  promotion_id: number;
  workspace_id: number;
  workspace_name: string;
  fit_score: number;
  reason: string;
  selected: boolean;
  offer_id: number | null;
  items: number;
  posted: number;
  max_items_per_channel: number;
}

interface IneligibleChannelRow {
  workspace_id: number;
  workspace_name: string;
  reason: string;
}

interface PromotionRecord {
  id: number;
  workspace_id: number;
  workspace_name: string;
  offer_id: number;
  offer_name: string;
  name: string;
  audience_brief: string;
  start_day: string | null;
  end_day: string | null;
  max_items_per_channel: number;
  status: "active" | "paused" | "ended" | string;
  created_at: string;
  assign_error?: string;
  assignments: PromotionAssignmentRow[];
  ineligible_channels: IneligibleChannelRow[];
}

interface ChannelOption {
  workspace_id: number;
  name: string;
}

interface OfferOption {
  id: number;
  name: string;
  kind: string;
  status: string;
}

const PROMO_STATUS_META: Record<
  string,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

export function PromotionsSection({ channels }: { channels: ChannelOption[] }) {
  const [sourceWsId, setSourceWsId] = useState<string>("");
  const [offerId, setOfferId] = useState<string>("");
  const [promoName, setPromoName] = useState("");
  const [audienceBrief, setAudienceBrief] = useState("");
  const [maxItems, setMaxItems] = useState("10");
  const [startDay, setStartDay] = useState("");
  const [endDay, setEndDay] = useState("");
  const [creating, setCreating] = useState(false);
  const [busyPromoId, setBusyPromoId] = useState<number | null>(null);

  useEffect(() => {
    if (!sourceWsId && channels.length > 0) {
      setSourceWsId(String(channels[0].workspace_id));
    }
  }, [channels, sourceWsId]);

  const { data: promoData, loading, error, reload } = useApiQuery<{
    promotions: PromotionRecord[];
  }>(
    (signal) => apiFetch("/api/v1/promotions", { signal }),
    [],
    { fallbackError: "Không thể tải danh sách quảng bá" }
  );

  const selectedWsNum = Number(sourceWsId || 0);
  const { data: wsOffers } = useApiQuery<OfferOption[]>(
    async (signal) => {
      const res = await apiFetch<{ offers: OfferOption[] }>(
        `/api/v1/offers?workspace_id=${selectedWsNum}`,
        { signal }
      );
      return (res.offers || []).filter((o) => o.status === "active");
    },
    [selectedWsNum],
    {
      enabled: selectedWsNum > 0,
      fallbackError: "Không thể tải Offer của kênh nguồn",
    }
  );

  const activeOffers = useMemo(() => wsOffers || [], [wsOffers]);

  useEffect(() => {
    if (activeOffers.length === 0) {
      setOfferId("");
      return;
    }
    const stillValid = activeOffers.some((o) => String(o.id) === offerId);
    if (!stillValid) {
      setOfferId(String(activeOffers[0].id));
    }
  }, [activeOffers, offerId]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedWsNum || !offerId || !promoName.trim()) {
      toast.error("Vui lòng chọn kênh nguồn, Offer đang hoạt động và nhập tên đợt quảng bá.");
      return;
    }
    setCreating(true);
    try {
      const res = await apiFetch<{
        promotion?: PromotionRecord;
        assign_error?: string;
      }>("/api/v1/promotions", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: selectedWsNum,
          offer_id: Number(offerId),
          name: promoName.trim(),
          audience_brief: audienceBrief.trim(),
          max_items_per_channel: Number(maxItems || 10),
          start_day: startDay.trim() || null,
          end_day: endDay.trim() || null,
        }),
      });
      const assignErr = res.assign_error || res.promotion?.assign_error || "";
      if (assignErr) {
        toast.error(
          `Đã tạo đợt quảng bá nhưng chưa chấm được kênh: ${assignErr}`
        );
      } else {
        toast.success("Đã tạo đợt quảng bá và chấm độ phù hợp các kênh.");
      }
      setPromoName("");
      setAudienceBrief("");
      setStartDay("");
      setEndDay("");
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể tạo quảng bá");
    } finally {
      setCreating(false);
    }
  };

  const handleReassign = async (promoId: number) => {
    setBusyPromoId(promoId);
    try {
      await apiFetch(`/api/v1/promotions/${promoId}/assign`, {
        method: "POST",
      });
      toast.success("Đã chấm lại độ phù hợp cho các kênh ứng viên.");
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể chấm lại");
    } finally {
      setBusyPromoId(null);
    }
  };

  const handleStatusChange = async (
    promoId: number,
    nextStatus: "active" | "paused" | "ended"
  ) => {
    setBusyPromoId(promoId);
    try {
      await apiFetch(`/api/v1/promotions/${promoId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      toast.success(
        nextStatus === "paused"
          ? "Đã tạm dừng đợt quảng bá."
          : nextStatus === "ended"
            ? "Đã kết thúc đợt quảng bá."
            : "Đã kích hoạt lại đợt quảng bá."
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể cập nhật trạng thái quảng bá"
      );
    } finally {
      setBusyPromoId(null);
    }
  };

  const promotions = promoData?.promotions || [];

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionHeading>
          <Megaphone className="w-4 h-4 text-[var(--c-icon)]" /> Quảng bá
        </SectionHeading>
        <Badge tone="neutral" className="tabular-nums">
          {promotions.filter((p) => p.status === "active").length} đang chạy
        </Badge>
      </div>

      <p className="text-[12.5px] text-[var(--text-secondary)]">
        Phân phối Offer của một kênh nguồn tới các kênh có chiến dịch bật <strong>Nhận quảng bá từ bộ phân phối</strong>. AI chấm độ hợp một lần cho tất cả kênh ứng viên (đạt từ 0.6 trở lên sẽ được chọn).
      </p>

      <form
        onSubmit={handleCreate}
        className="space-y-3 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5"
      >
        <div className="grid md:grid-cols-3 gap-3">
          <div>
            <FieldLabel htmlFor="promo-ws">Kênh nguồn *</FieldLabel>
            <SelectBox
              id="promo-ws"
              value={sourceWsId}
              onChange={(e) => setSourceWsId(e.target.value)}
            >
              {channels.map((ch) => (
                <option key={ch.workspace_id} value={String(ch.workspace_id)}>
                  {ch.name}
                </option>
              ))}
            </SelectBox>
          </div>
          <div>
            <FieldLabel htmlFor="promo-offer">Offer (active) *</FieldLabel>
            <SelectBox
              id="promo-offer"
              value={offerId}
              onChange={(e) => setOfferId(e.target.value)}
            >
              {activeOffers.length === 0 ? (
                <option value="">Kênh nguồn chưa có Offer active</option>
              ) : (
                activeOffers.map((o) => (
                  <option key={o.id} value={String(o.id)}>
                    {o.name} ({o.kind === "affiliate" ? "Affiliate" : "Own"})
                  </option>
                ))
              )}
            </SelectBox>
          </div>
          <div>
            <FieldLabel htmlFor="promo-name">Tên đợt quảng bá *</FieldLabel>
            <TextInput
              id="promo-name"
              value={promoName}
              onChange={(e) => setPromoName(e.target.value)}
              placeholder="VD: Đẩy bình giữ nhiệt tháng 12"
            />
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-3">
          <div>
            <FieldLabel htmlFor="promo-max">Số item tối đa / kênh (1–100)</FieldLabel>
            <TextInput
              id="promo-max"
              type="number"
              min={1}
              max={100}
              value={maxItems}
              onChange={(e) => setMaxItems(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel htmlFor="promo-start">Từ ngày (tùy chọn)</FieldLabel>
            <TextInput
              id="promo-start"
              type="date"
              value={startDay}
              onChange={(e) => setStartDay(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel htmlFor="promo-end">Đến ngày (tùy chọn)</FieldLabel>
            <TextInput
              id="promo-end"
              type="date"
              value={endDay}
              onChange={(e) => setEndDay(e.target.value)}
            />
          </div>
        </div>

        <div>
          <FieldLabel htmlFor="promo-audience">Mô tả khán giả mục tiêu (tùy chọn)</FieldLabel>
          <TextareaBox
            id="promo-audience"
            rows={2}
            value={audienceBrief}
            onChange={(e) => setAudienceBrief(e.target.value)}
            placeholder="VD: Nhân viên văn phòng, học sinh sinh viên thích đồ tiện lợi mang đi làm/đi học..."
          />
        </div>

        <div className="flex justify-end">
          <Button type="submit" size="sm" disabled={creating || !offerId}>
            {creating ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Plus className="w-3.5 h-3.5" />
            )}
            Tạo quảng bá &amp; Chấm kênh
          </Button>
        </div>
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-[9px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3 py-2 text-[12.5px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      )}

      {loading && !promoData ? (
        <div className="flex items-center gap-2 text-[12.5px] text-[var(--text-muted)] py-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang tải danh sách quảng bá...
        </div>
      ) : promotions.length === 0 ? (
        <div className="text-[12.5px] text-[var(--text-muted)] py-1">
          Chưa có đợt quảng bá nào.
        </div>
      ) : (
        <div className="space-y-3">
          {promotions.map((promo) => {
            const stMeta = PROMO_STATUS_META[promo.status] || PROMO_STATUS_META.active;
            const busy = busyPromoId === promo.id;
            return (
              <div
                key={promo.id}
                className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <strong className="text-[14px] text-[var(--text-primary)]">
                        {promo.name}
                      </strong>
                      <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                      <Badge tone="cluster" className="tabular-nums">
                        Tối đa {promo.max_items_per_channel} item/kênh
                      </Badge>
                    </div>
                    <div className="text-[12px] text-[var(--text-muted)] flex flex-wrap gap-3">
                      <span>Nguồn: {promo.workspace_name}</span>
                      <span>Offer: {promo.offer_name}</span>
                      {(promo.start_day || promo.end_day) && (
                        <span>
                          Kỳ chạy: {promo.start_day || "…"} → {promo.end_day || "…"}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {promo.status !== "ended" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleReassign(promo.id)}
                      >
                        <RefreshCw className="w-3.5 h-3.5" /> Chấm lại
                      </Button>
                    )}
                    {promo.status === "active" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleStatusChange(promo.id, "paused")}
                      >
                        <Pause className="w-3.5 h-3.5" /> Tạm dừng
                      </Button>
                    )}
                    {promo.status === "paused" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleStatusChange(promo.id, "active")}
                      >
                        <Play className="w-3.5 h-3.5" /> Tiếp tục
                      </Button>
                    )}
                    {promo.status !== "ended" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        disabled={busy}
                        onClick={() => void handleStatusChange(promo.id, "ended")}
                      >
                        <Square className="w-3.5 h-3.5" /> Kết thúc
                      </Button>
                    )}
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-[12px] border-collapse">
                    <thead>
                      <tr className="border-b border-[var(--border-subtle)] text-left text-[var(--text-muted)]">
                        <th className="py-1.5 pr-3 font-medium">Kênh</th>
                        <th className="py-1.5 pr-3 font-medium">Độ hợp</th>
                        <th className="py-1.5 pr-3 font-medium">Trạng thái</th>
                        <th className="py-1.5 pr-3 font-medium">Item / Đã đăng</th>
                        <th className="py-1.5 font-medium">Lý do</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {promo.assignments.map((asgn) => (
                        <tr key={`asgn-${promo.id}-${asgn.workspace_id}`}>
                          <td className="py-1.5 pr-3 font-medium text-[var(--text-primary)]">
                            {asgn.workspace_name}
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums">
                            {asgn.fit_score.toFixed(2)}
                          </td>
                          <td className="py-1.5 pr-3">
                            <Badge tone={asgn.selected ? "emerald" : "neutral"}>
                              {asgn.selected ? "Được chọn" : "Chưa đạt"}
                            </Badge>
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums text-[var(--text-secondary)]">
                            {asgn.items}/{asgn.max_items_per_channel} · {asgn.posted} đăng
                          </td>
                          <td className="py-1.5 text-[var(--text-secondary)]">
                            {asgn.reason || "—"}
                          </td>
                        </tr>
                      ))}
                      {promo.ineligible_channels.map((ch) => (
                        <tr
                          key={`inel-${promo.id}-${ch.workspace_id}`}
                          className="opacity-75"
                        >
                          <td className="py-1.5 pr-3 font-medium text-[var(--text-secondary)]">
                            {ch.workspace_name}
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums text-[var(--text-muted)]">
                            —
                          </td>
                          <td className="py-1.5 pr-3">
                            <Badge tone="neutral">Không ứng tuyển</Badge>
                          </td>
                          <td className="py-1.5 pr-3 text-[var(--text-muted)]">—</td>
                          <td className="py-1.5 text-[var(--text-muted)]">
                            {ch.reason}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
