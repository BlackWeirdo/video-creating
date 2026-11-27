"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Loader2, Rocket, ShieldCheck, Tag } from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import type { CampaignBudgets, CampaignRecord } from "@/app/campaigns/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  TextInput,
} from "@/components/ui/form-controls";
import { ModalDialog } from "@/components/ui/overlays";

interface OfferOption {
  id: number;
  name: string;
  kind: string;
  status: string;
}

interface CampaignWizardModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (campaign: CampaignRecord) => void;
}

const DAILY_TARGETS = [1, 2, 3, 4, 5, 6] as const;

export function CampaignWizardModal({
  open,
  onOpenChange,
  onCreated,
}: CampaignWizardModalProps) {
  const { workspaces, activeWorkspaceId, activateWorkspace } = useWorkspace();

  const [workspaceId, setWorkspaceId] = useState<number>(activeWorkspaceId);
  const [mode, setMode] = useState<"traffic" | "offer">("traffic");
  const [offers, setOffers] = useState<OfferOption[]>([]);
  const [loadingOffers, setLoadingOffers] = useState(false);
  const [selectedOfferId, setSelectedOfferId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [dailyTarget, setDailyTarget] = useState<number>(2);
  const [museCap, setMuseCap] = useState<string>("");
  const [renderCap, setRenderCap] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setWorkspaceId(activeWorkspaceId);
    }
  }, [open, activeWorkspaceId]);

  useEffect(() => {
    if (!open || !workspaceId) return;
    let cancelled = false;
    setLoadingOffers(true);
    void apiFetch<{ offers: OfferOption[] }>(
      `/api/v1/offers?workspace_id=${workspaceId}`
    )
      .then((res) => {
        if (cancelled) return;
        const activeOffers = (res.offers || []).filter(
          (o) => o.status === "active"
        );
        setOffers(activeOffers);
        setSelectedOfferId((prev) =>
          prev && activeOffers.some((o) => o.id === prev)
            ? prev
            : activeOffers[0]?.id ?? null
        );
      })
      .catch(() => {
        if (!cancelled) {
          setOffers([]);
          setSelectedOfferId(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingOffers(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, workspaceId]);

  const chosenWs = workspaces.find((w) => w.id === workspaceId) || null;
  const chosenOffer = offers.find((o) => o.id === selectedOfferId) || null;

  const suggestedName =
    mode === "offer" && chosenOffer
      ? `Chiến dịch ${chosenOffer.name}`
      : `Tăng trưởng ${chosenWs?.name || "Kênh"}`;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "offer" && !selectedOfferId) {
      toast.error(
        "Hãy chọn một Offer đang hoạt động hoặc chuyển sang 'Chỉ kéo traffic'."
      );
      return;
    }

    const cleanName = (name.trim() || suggestedName).slice(0, 120);
    const budgets: CampaignBudgets = {};
    if (museCap.trim() !== "") {
      const parsed = Number(museCap);
      if (!Number.isInteger(parsed) || parsed < 4 || parsed > 500) {
        toast.error(
          "Giới hạn cảnh Muse/ngày phải từ 4 trở lên (mỗi ý tưởng giữ chỗ tối đa 4 cảnh); để trống nếu không giới hạn."
        );
        return;
      }
      budgets.muse_tasks_per_day = parsed;
    }
    if (renderCap.trim() !== "") {
      const parsed = Number(renderCap);
      if (!Number.isInteger(parsed) || parsed < 1 || parsed > 500) {
        toast.error(
          "Giới hạn lượt dựng/ngày phải từ 1 trở lên; để trống nếu không giới hạn."
        );
        return;
      }
      budgets.renders_per_day = parsed;
    }

    setSubmitting(true);
    try {
      const res = await apiFetch<{ campaign: CampaignRecord }>(
        "/api/v1/campaigns",
        {
          method: "POST",
          body: JSON.stringify({
            workspace_id: workspaceId,
            offer_id: mode === "offer" ? selectedOfferId : null,
            name: cleanName,
            daily_target: dailyTarget,
            autonomy_level: 1,
            budgets,
          }),
        }
      );
      if (workspaceId !== activeWorkspaceId) {
        await activateWorkspace(workspaceId).catch(() => {});
      }
      toast.success(`Đã tạo chiến dịch "${res.campaign.name}"!`);
      setName("");
      setMuseCap("");
      setRenderCap("");
      onOpenChange(false);
      onCreated(res.campaign);
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể tạo chiến dịch"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Khởi tạo Chiến dịch Tự động (4 bước)"
      description="Chọn kênh, mục tiêu khai thác và sản lượng mỗi ngày; Campaign Conductor sẽ tự động điều phối từ ý tưởng tới video chờ duyệt."
    >
      <form onSubmit={handleSubmit} className="space-y-4 pt-1">
        {/* Bước 1: Chọn Kênh */}
        <div className="space-y-1.5">
          <FieldLabel htmlFor="cw-ws">1. Chọn kênh (Workspace) *</FieldLabel>
          <SelectBox
            id="cw-ws"
            value={workspaceId}
            onChange={(e) => setWorkspaceId(Number(e.target.value))}
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name} {ws.niche ? `— ${ws.niche}` : ""}
              </option>
            ))}
          </SelectBox>
        </div>

        {/* Bước 2: Chọn Offer hoặc Chỉ kéo traffic */}
        <div className="space-y-2">
          <FieldLabel>2. Mục tiêu khai thác *</FieldLabel>
          <div className="grid sm:grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setMode("traffic")}
              className={`rounded-[10px] border p-3 text-left transition-colors cursor-pointer ${
                mode === "traffic"
                  ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
              }`}
            >
              <div className="flex items-center gap-1.5 text-[13px] font-semibold text-[var(--text-primary)]">
                <Rocket className="w-4 h-4 text-[var(--c-icon)]" />
                <span>Chỉ kéo traffic</span>
              </div>
              <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
                100% nội dung tăng trưởng (growth) nuôi tệp người xem đúng ngách,
                chưa gắn sản phẩm.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setMode("offer")}
              className={`rounded-[10px] border p-3 text-left transition-colors cursor-pointer ${
                mode === "offer"
                  ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
              }`}
            >
              <div className="flex items-center gap-1.5 text-[13px] font-semibold text-[var(--text-primary)]">
                <Tag className="w-4 h-4 text-[var(--c-icon)]" />
                <span>Gắn Offer bán hàng</span>
              </div>
              <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
                Tự chia tỷ lệ Tăng trưởng / Quảng bá theo giai đoạn hiện tại của
                hồ sơ kênh.
              </p>
            </button>
          </div>

          {mode === "offer" && (
            <div className="pt-1 space-y-1.5">
              {loadingOffers ? (
                <div className="text-[12.5px] text-[var(--text-muted)] flex items-center gap-1.5">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang tải danh
                  sách Offer của kênh...
                </div>
              ) : offers.length === 0 ? (
                <div className="rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)] flex items-center justify-between gap-2">
                  <span>Kênh này chưa có Offer nào đang hoạt động.</span>
                  <Link
                    href="/offers"
                    className="font-semibold underline shrink-0"
                    onClick={() => onOpenChange(false)}
                  >
                    Tạo Offer trước →
                  </Link>
                </div>
              ) : (
                <SelectBox
                  aria-label="Chọn Offer cho chiến dịch"
                  value={selectedOfferId ?? ""}
                  onChange={(e) => setSelectedOfferId(Number(e.target.value))}
                >
                  {offers.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name} ({o.kind === "affiliate" ? "Affiliate" : "Của tôi"})
                    </option>
                  ))}
                </SelectBox>
              )}
            </div>
          )}
        </div>

        {/* Tên chiến dịch */}
        <div>
          <FieldLabel htmlFor="cw-name">Tên chiến dịch</FieldLabel>
          <TextInput
            id="cw-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={suggestedName}
          />
        </div>

        {/* Bước 3: Sản lượng ngày (1-6) */}
        <div className="space-y-1.5">
          <FieldLabel>3. Sản lượng mục tiêu mỗi ngày (1–6 video) *</FieldLabel>
          <div className="grid grid-cols-6 gap-1.5">
            {DAILY_TARGETS.map((n) => {
              const active = dailyTarget === n;
              return (
                <button
                  key={n}
                  type="button"
                  onClick={() => setDailyTarget(n)}
                  className={`py-2 rounded-[8px] text-[13.5px] font-semibold tabular-nums border transition-colors cursor-pointer ${
                    active
                      ? "bg-[var(--c-solid)] text-[var(--c-on)] border-transparent"
                      : "bg-[var(--bg-elevated)] text-[var(--text-secondary)] border-[var(--border-subtle)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {n}
                </button>
              );
            })}
          </div>
        </div>

        {/* Bước 4: Mức tự động */}
        <div className="space-y-1.5">
          <FieldLabel>4. Mức tự động</FieldLabel>
          <div className="rounded-[10px] border border-[var(--c-bd)] bg-[var(--c-soft)] px-3.5 py-2.5 space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[var(--text-primary)]">
                <ShieldCheck className="w-4 h-4 text-[var(--c-icon)]" />
                Mức 1 — Tự động sản xuất &amp; dừng chờ bạn duyệt
              </span>
              <Badge tone="emerald">
                <CheckCircle2 className="w-3 h-3" /> Đang chọn
              </Badge>
            </div>
            <p className="text-[11.5px] text-[var(--text-muted)]">
              Hệ thống tự sinh ý tưởng, cảnh quay, kịch bản, dựng MP4 và chấm
              kiểm định; bạn duyệt 1 chạm trên Web hoặc báo cáo Telegram lúc
              20:00. <strong>Mức 2/3 có ở bản sau.</strong>
            </p>
          </div>
        </div>

        {/* Hạn mức tài nguyên ngày (tùy chọn) */}
        <div className="space-y-1.5 pt-0.5">
          <div className="grid sm:grid-cols-2 gap-2.5">
            <div>
              <FieldLabel htmlFor="cw-muse-cap">
                Giới hạn cảnh Muse / ngày (tùy chọn)
              </FieldLabel>
              <TextInput
                id="cw-muse-cap"
                type="number"
                min={4}
                max={500}
                value={museCap}
                onChange={(e) => setMuseCap(e.target.value)}
                placeholder="Không giới hạn (vd: 12)"
              />
            </div>
            <div>
              <FieldLabel htmlFor="cw-render-cap">
                Giới hạn lượt dựng / ngày (tùy chọn)
              </FieldLabel>
              <TextInput
                id="cw-render-cap"
                type="number"
                min={1}
                max={500}
                value={renderCap}
                onChange={(e) => setRenderCap(e.target.value)}
                placeholder="Không giới hạn (vd: 4)"
              />
            </div>
          </div>
          <p className="text-[11.5px] text-[var(--text-muted)]">
            Mỗi ý tưởng giữ chỗ tối đa 4 cảnh Muse và 1 lượt dựng.
          </p>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="secondary"
            disabled={submitting}
            onClick={() => onOpenChange(false)}
          >
            Hủy
          </Button>
          <Button
            type="submit"
            disabled={submitting || (mode === "offer" && offers.length === 0)}
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Đang khởi tạo...
              </>
            ) : (
              "Tạo Chiến dịch"
            )}
          </Button>
        </div>
      </form>
    </ModalDialog>
  );
}
