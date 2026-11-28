"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  Loader2,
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
import { FieldLabel, SelectBox } from "@/components/ui/form-controls";

interface CrossPromotionRecord {
  id: number;
  source_workspace_id: number;
  source_workspace_name: string;
  target_workspace_id: number;
  target_workspace_name: string;
  target_niche: string;
  status: "active" | "paused" | "ended" | string;
  created_at: string;
}

interface ChannelOption {
  workspace_id: number;
  name: string;
}

const CP_STATUS_META: Record<
  string,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

export function CrossPromotionsSection({
  channels,
}: {
  channels: ChannelOption[];
}) {
  const [sourceWsId, setSourceWsId] = useState<string>("");
  const [targetWsId, setTargetWsId] = useState<string>("");
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    if (!sourceWsId && channels.length > 0) {
      setSourceWsId(String(channels[0].workspace_id));
    }
    if (!targetWsId && channels.length > 1) {
      setTargetWsId(String(channels[1].workspace_id));
    }
  }, [channels, sourceWsId, targetWsId]);

  const { data, loading, error, reload } = useApiQuery<{
    cross_promotions: CrossPromotionRecord[];
  }>(
    (signal) => apiFetch("/api/v1/cross-promotions", { signal }),
    [],
    { fallbackError: "Không thể tải danh sách quảng bá chéo" }
  );

  const items = data?.cross_promotions || [];

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const src = Number(sourceWsId);
    const tgt = Number(targetWsId);
    if (!src || !tgt) {
      toast.error("Vui lòng chọn cả kênh nguồn và kênh đích.");
      return;
    }
    if (src === tgt) {
      toast.error("Kênh nguồn và kênh đích phải khác nhau.");
      return;
    }
    setCreating(true);
    try {
      await apiFetch("/api/v1/cross-promotions", {
        method: "POST",
        body: JSON.stringify({
          source_workspace_id: src,
          target_workspace_id: tgt,
        }),
      });
      toast.success("Đã tạo đợt quảng bá chéo giữa hai kênh.");
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể tạo quảng bá chéo"
      );
    } finally {
      setCreating(false);
    }
  };

  const handleStatus = async (
    cp: CrossPromotionRecord,
    nextStatus: "active" | "paused" | "ended"
  ) => {
    setBusyId(cp.id);
    try {
      await apiFetch(`/api/v1/cross-promotions/${cp.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      toast.success("Đã cập nhật trạng thái quảng bá chéo.");
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật quảng bá chéo"
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionHeading>
          <ArrowLeftRight className="w-4 h-4 text-[var(--c-icon)]" /> Quảng bá chéo giữa các kênh
        </SectionHeading>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={loading}
          onClick={() => void reload()}
        >
          <RefreshCw className="w-3.5 h-3.5" /> Làm mới
        </Button>
      </div>

      <p className="text-[12.5px] text-[var(--text-muted)]">
        Mỗi kênh nguồn tự sản xuất tối đa 1 video tăng trưởng mỗi tuần theo giọng điệu riêng để kêu gọi khán giả theo dõi kênh đích.
      </p>

      <form
        onSubmit={handleCreate}
        className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3.5"
      >
        <div>
          <FieldLabel htmlFor="cp-source">Kênh nguồn (tạo video)</FieldLabel>
          <SelectBox
            id="cp-source"
            value={sourceWsId}
            onChange={(e) => setSourceWsId(e.target.value)}
          >
            <option value="">Chọn kênh nguồn</option>
            {channels.map((ch) => (
              <option key={ch.workspace_id} value={String(ch.workspace_id)}>
                {ch.name}
              </option>
            ))}
          </SelectBox>
        </div>

        <div>
          <FieldLabel htmlFor="cp-target">Kênh đích (được giới thiệu)</FieldLabel>
          <SelectBox
            id="cp-target"
            value={targetWsId}
            onChange={(e) => setTargetWsId(e.target.value)}
          >
            <option value="">Chọn kênh đích</option>
            {channels.map((ch) => (
              <option key={ch.workspace_id} value={String(ch.workspace_id)}>
                {ch.name}
              </option>
            ))}
          </SelectBox>
        </div>

        <div className="flex justify-end">
          <Button type="submit" disabled={creating || channels.length < 2}>
            {creating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Đang tạo...
              </>
            ) : (
              <>
                <Plus className="w-4 h-4" /> Thêm quảng bá chéo
              </>
            )}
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

      {items.length === 0 ? (
        <div className="text-[12.5px] text-[var(--text-muted)] py-3 text-center">
          Chưa có cặp quảng bá chéo nào.
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((cp) => {
            const stMeta = CP_STATUS_META[cp.status] || CP_STATUS_META.active;
            const busy = busyId === cp.id;
            return (
              <div
                key={cp.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 px-3.5 py-2.5"
              >
                <div className="flex flex-wrap items-center gap-2 text-[13px]">
                  <strong className="text-[var(--text-primary)]">
                    {cp.source_workspace_name || `Kênh #${cp.source_workspace_id}`}
                  </strong>
                  <span className="text-[var(--text-muted)]">→</span>
                  <strong className="text-[var(--text-primary)]">
                    {cp.target_workspace_name || `Kênh #${cp.target_workspace_id}`}
                  </strong>
                  <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                </div>

                {cp.status !== "ended" && (
                  <div className="flex items-center gap-1.5">
                    {cp.status === "active" ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleStatus(cp, "paused")}
                      >
                        <Pause className="w-3.5 h-3.5" /> Tạm dừng
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void handleStatus(cp, "active")}
                      >
                        <Play className="w-3.5 h-3.5" /> Tiếp tục
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="danger"
                      disabled={busy}
                      onClick={() => void handleStatus(cp, "ended")}
                    >
                      <Square className="w-3.5 h-3.5" /> Kết thúc
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
