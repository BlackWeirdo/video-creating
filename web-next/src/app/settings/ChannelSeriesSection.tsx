"use client";

import React, { useState } from "react";
import {
  CalendarClock,
  Loader2,
  Pencil,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";

export type SeriesCadence = "daily" | "weekdays" | "weekly";

export interface SeriesRecord {
  id: number;
  workspace_id: number;
  name: string;
  format_id: number | null;
  format_name: string | null;
  cadence: SeriesCadence;
  title_template: string;
  next_number: number;
  enabled: boolean;
  created_at: string;
}

interface WorkspaceFormatOption {
  id: number;
  name: string;
  status: string;
}

const CADENCE_LABELS: Record<SeriesCadence, string> = {
  daily: "Hàng ngày",
  weekdays: "Thứ 2–6",
  weekly: "Hàng tuần",
};

interface ChannelSeriesSectionProps {
  onError: (msg: string) => void;
  onMessage: (msg: string) => void;
}

export function ChannelSeriesSection({
  onError,
  onMessage,
}: ChannelSeriesSectionProps) {
  const { activeWorkspaceId } = useWorkspace();

  const [editingId, setEditingId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [formatId, setFormatId] = useState("");
  const [cadence, setCadence] = useState<SeriesCadence>("daily");
  const [titleTemplate, setTitleTemplate] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const { data: seriesList, loading, reload } = useApiQuery<SeriesRecord[]>(
    async (signal) => {
      const res = await apiFetch<{ series: SeriesRecord[] }>(
        `/api/v1/workspaces/${activeWorkspaceId}/series`,
        { signal }
      );
      return res.series || [];
    },
    [activeWorkspaceId],
    { fallbackError: "Không thể tải danh sách series" }
  );

  const { data: formatsList } = useApiQuery<WorkspaceFormatOption[]>(
    async (signal) => {
      const res = await apiFetch<{ formats: WorkspaceFormatOption[] }>(
        `/api/v1/formats?workspace_id=${activeWorkspaceId}`,
        { signal }
      );
      return res.formats || [];
    },
    [activeWorkspaceId],
    { fallbackError: "Không thể tải danh sách format" }
  );

  const resetForm = () => {
    setEditingId(null);
    setName("");
    setFormatId("");
    setCadence("daily");
    setTitleTemplate("");
  };

  const startEdit = (item: SeriesRecord) => {
    setEditingId(item.id);
    setName(item.name);
    setFormatId(item.format_id ? String(item.format_id) : "");
    setCadence(item.cadence || "daily");
    setTitleTemplate(item.title_template || "");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onError("");
    onMessage("");

    if (!name.trim()) {
      const msg = "Vui lòng nhập tên series.";
      onError(msg);
      toast.error(msg);
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        name: name.trim(),
        format_id: formatId ? Number(formatId) : null,
        cadence,
        title_template: titleTemplate.trim(),
      };
      if (editingId !== null) {
        await apiFetch(`/api/v1/series/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        toast.success("Đã cập nhật series.");
        onMessage("Đã cập nhật series.");
      } else {
        await apiFetch(`/api/v1/workspaces/${activeWorkspaceId}/series`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        toast.success("Đã thêm series cố định mới.");
        onMessage("Đã thêm series cố định mới.");
      }
      resetForm();
      await reload();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Không thể lưu series";
      onError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleEnabled = async (item: SeriesRecord) => {
    onError("");
    setBusyId(item.id);
    try {
      await apiFetch(`/api/v1/series/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled: !item.enabled }),
      });
      toast.success(
        item.enabled ? `Đã tạm tắt series "${item.name}".` : `Đã bật lại series "${item.name}".`
      );
      await reload();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Không thể cập nhật trạng thái series";
      onError(msg);
      toast.error(msg);
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (item: SeriesRecord) => {
    onError("");
    setBusyId(item.id);
    try {
      await apiFetch(`/api/v1/series/${item.id}`, { method: "DELETE" });
      if (editingId === item.id) {
        resetForm();
      }
      toast.success(`Đã xóa series "${item.name}".`);
      await reload();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Không thể xóa series";
      onError(msg);
      toast.error(msg);
    } finally {
      setBusyId(null);
    }
  };

  const items = seriesList || [];
  const formats = (formatsList || []).filter((f) => f.status !== "retired");

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionHeading>
          <CalendarClock className="w-4 h-4 text-[var(--c-icon)]" /> Series
        </SectionHeading>
        <Badge tone="neutral" className="tabular-nums">
          {items.filter((s) => s.enabled).length} đang bật
        </Badge>
      </div>

      <p className="text-[12.5px] text-[var(--text-secondary)]">
        Các series cố định (nhịp hằng ngày, thứ 2–6 hoặc hằng tuần) được chiến dịch chính của kênh ưu tiên lên lịch như nội dung tăng trưởng (growth) và đánh số tập tự động bằng <code className="text-[11.5px]">{`{n}`}</code>.
      </p>

      <form onSubmit={handleSubmit} className="space-y-3 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
        <div className="grid md:grid-cols-2 gap-3">
          <div>
            <FieldLabel htmlFor="series-name">Tên series *</FieldLabel>
            <TextInput
              id="series-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="VD: Mẹo chăm da 30 giây"
            />
          </div>
          <div>
            <FieldLabel htmlFor="series-tpl">Mẫu tiêu đề tập (cần có {`{n}`} nếu nhập)</FieldLabel>
            <TextInput
              id="series-tpl"
              value={titleTemplate}
              onChange={(e) => setTitleTemplate(e.target.value)}
              placeholder="VD: Mẹo 30 giây #{n}"
            />
          </div>
          <div>
            <FieldLabel htmlFor="series-cadence">Nhịp lên lịch</FieldLabel>
            <SelectBox
              id="series-cadence"
              value={cadence}
              onChange={(e) => setCadence(e.target.value as SeriesCadence)}
            >
              <option value="daily">Hàng ngày (daily)</option>
              <option value="weekdays">Thứ 2–6 (weekdays)</option>
              <option value="weekly">Hàng tuần (weekly)</option>
            </SelectBox>
          </div>
          <div>
            <FieldLabel htmlFor="series-format">Format ưu tiên (tùy chọn)</FieldLabel>
            <SelectBox
              id="series-format"
              value={formatId}
              onChange={(e) => setFormatId(e.target.value)}
            >
              <option value="">Tự chọn theo xu hướng</option>
              {formats.map((fmt) => (
                <option key={fmt.id} value={String(fmt.id)}>
                  {fmt.name}
                </option>
              ))}
            </SelectBox>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2">
          {editingId !== null && (
            <Button type="button" size="sm" variant="secondary" onClick={resetForm}>
              <X className="w-3.5 h-3.5" /> Hủy sửa
            </Button>
          )}
          <Button type="submit" size="sm" disabled={submitting}>
            {submitting ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Plus className="w-3.5 h-3.5" />
            )}
            {editingId !== null ? "Lưu thay đổi series" : "Thêm series"}
          </Button>
        </div>
      </form>

      {loading && !seriesList ? (
        <div className="flex items-center gap-2 text-[12.5px] text-[var(--text-muted)] py-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang tải series...
        </div>
      ) : items.length === 0 ? (
        <div className="text-[12.5px] text-[var(--text-muted)] py-1">
          Chưa có series cố định nào cho kênh này.
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((item) => {
            const isBusy = busyId === item.id;
            return (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2.5 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-[12.5px]"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <strong className="text-[var(--text-primary)]">{item.name}</strong>
                    <Badge tone={item.enabled ? "emerald" : "neutral"}>
                      {item.enabled ? "Đang bật" : "Đang tắt"}
                    </Badge>
                    <Badge tone="sky">
                      {CADENCE_LABELS[item.cadence] || item.cadence}
                    </Badge>
                    <Badge tone="cluster" className="tabular-nums">
                      Tập kế: #{item.next_number}
                    </Badge>
                  </div>
                  <div className="text-[11.5px] text-[var(--text-muted)] flex flex-wrap gap-3">
                    {item.title_template && (
                      <span>Mẫu tiêu đề: {item.title_template}</span>
                    )}
                    <span>Format: {item.format_name || "Tự động"}</span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={isBusy}
                    onClick={() => void handleToggleEnabled(item)}
                  >
                    {item.enabled ? "Tắt" : "Bật"}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={isBusy}
                    onClick={() => startEdit(item)}
                  >
                    <Pencil className="w-3.5 h-3.5" /> Sửa
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="danger"
                    disabled={isBusy}
                    onClick={() => void handleDelete(item)}
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Xóa
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
