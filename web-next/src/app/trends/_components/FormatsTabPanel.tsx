"use client";

import React, { useState } from "react";
import { Check, Layers, Pencil, Sparkles, X } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import type { FormatItem, FormatStatus } from "@/app/trends/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectBox, TextInput } from "@/components/ui/form-controls";

interface FormatsTabPanelProps {
  formats: FormatItem[];
  onReload: () => Promise<void> | void;
}

const STATUS_META: Record<
  FormatStatus,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang mạnh", tone: "emerald" },
  fading: { label: "Đang giảm nhiệt", tone: "amber" },
  retired: { label: "Ngừng dùng", tone: "neutral" },
};

const AUDIO_LABELS: Record<string, string> = {
  voiceover: "Giọng đọc",
  music_only: "Nhạc nền",
  asmr_original: "Âm thanh gốc / ASMR",
};

export function FormatsTabPanel({ formats, onReload }: FormatsTabPanelProps) {
  const [filterStatus, setFilterStatus] = useState<"all" | FormatStatus>("all");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [draftName, setDraftName] = useState("");
  const [savingId, setSavingId] = useState<number | null>(null);

  const counts = {
    all: formats.length,
    active: formats.filter((f) => f.status === "active").length,
    fading: formats.filter((f) => f.status === "fading").length,
    retired: formats.filter((f) => f.status === "retired").length,
  };

  const visibleFormats =
    filterStatus === "all"
      ? formats
      : formats.filter((f) => f.status === filterStatus);

  const startRename = (fmt: FormatItem) => {
    setEditingId(fmt.id);
    setDraftName(fmt.name);
  };

  const saveRename = async (formatId: number) => {
    const clean = draftName.trim();
    if (!clean) {
      toast.error("Tên format không được để trống.");
      return;
    }
    setSavingId(formatId);
    try {
      await apiFetch(`/api/v1/formats/${formatId}`, {
        method: "PATCH",
        body: JSON.stringify({ name: clean }),
      });
      toast.success("Đã cập nhật tên format.");
      setEditingId(null);
      await onReload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể đổi tên format"
      );
    } finally {
      setSavingId(null);
    }
  };

  const changeStatus = async (formatId: number, nextStatus: FormatStatus) => {
    setSavingId(formatId);
    try {
      await apiFetch(`/api/v1/formats/${formatId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      toast.success("Đã cập nhật trạng thái format.");
      await onReload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật trạng thái format"
      );
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-[14px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-[var(--text-primary)]">
            <Layers className="w-4 h-4 text-[var(--c-icon)]" />
            <span>Thư viện Format của Kênh</span>
          </div>
          <p className="text-[12.5px] text-[var(--text-muted)]">
            Mỗi video xu hướng sau khi phân tích AI sẽ tự động khớp vào format có
            sẵn (tăng điểm nhiệt) hoặc tạo khuôn mẫu mới. Điểm nhiệt giảm 15%
            mỗi đêm để tự loại bỏ trào lưu nguội.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { key: "all", label: `Tất cả (${counts.all})` },
              { key: "active", label: `Đang mạnh (${counts.active})` },
              { key: "fading", label: `Giảm nhiệt (${counts.fading})` },
              { key: "retired", label: `Ngừng dùng (${counts.retired})` },
            ] as const
          ).map((tab) => {
            const active = filterStatus === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setFilterStatus(tab.key)}
                className={`px-3 py-1.5 rounded-[8px] text-[12.5px] font-medium transition-colors ${
                  active
                    ? "bg-[var(--c-solid)] text-[var(--c-on)]"
                    : "bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {visibleFormats.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-10 text-center space-y-2">
          <Sparkles className="w-7 h-7 mx-auto text-[var(--text-muted)]" />
          <div className="text-[14px] font-medium text-[var(--text-primary)]">
            Chưa có Format nào trong bộ lọc hiện tại
          </div>
          <p className="text-[12.5px] text-[var(--text-muted)] max-w-md mx-auto">
            Hãy quét xu hướng hoặc dán liên kết video công khai ở tab{" "}
            <strong>Xu hướng &amp; Đề xuất</strong> để hệ thống tự bóc tách và
            gom nhóm cấu trúc kể chuyện vào thư viện.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {visibleFormats.map((fmt) => {
            const meta = STATUS_META[fmt.status] ?? STATUS_META.active;
            const isEditing = editingId === fmt.id;
            const busy = savingId === fmt.id;
            return (
              <div
                key={fmt.id}
                className="rounded-[14px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3 flex flex-col justify-between"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2.5">
                    <div className="min-w-0 flex-1">
                      {isEditing ? (
                        <div className="flex items-center gap-1.5">
                          <TextInput
                            value={draftName}
                            onChange={(e) => setDraftName(e.target.value)}
                            aria-label="Tên format"
                            disabled={busy}
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={busy}
                            onClick={() => void saveRename(fmt.id)}
                            title="Lưu tên"
                          >
                            <Check className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            disabled={busy}
                            onClick={() => setEditingId(null)}
                            title="Hủy"
                          >
                            <X className="w-3.5 h-3.5" />
                          </Button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-1.5">
                          <h3 className="text-[14.5px] font-semibold text-[var(--text-primary)] truncate">
                            {fmt.name}
                          </h3>
                          <button
                            type="button"
                            onClick={() => startRename(fmt)}
                            className="p-1 rounded-[6px] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)]"
                            title="Đổi tên format"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      )}
                      {fmt.hook_type && (
                        <div className="text-[12px] text-[var(--text-muted)] mt-0.5">
                          Mở đầu: {fmt.hook_type}
                        </div>
                      )}
                    </div>
                    <Badge tone={meta.tone}>{meta.label}</Badge>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--text-secondary)]">
                    <Badge tone="sky" className="tabular-nums">
                      Điểm nhiệt: {fmt.trend_score.toFixed(2)}
                    </Badge>
                    <Badge tone="neutral" className="tabular-nums">
                      {fmt.trend_item_count} video mẫu
                    </Badge>
                    {fmt.cut_pace_s !== null && (
                      <span className="tabular-nums">
                        • Nhịp cắt ~{fmt.cut_pace_s}s
                      </span>
                    )}
                    {fmt.audio_mode && (
                      <span>
                        • {AUDIO_LABELS[fmt.audio_mode] || fmt.audio_mode}
                      </span>
                    )}
                  </div>

                  {fmt.structure && fmt.structure.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-0.5">
                      {fmt.structure.slice(0, 6).map((beat, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 rounded-[7px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5 text-[11.5px] text-[var(--text-secondary)]"
                        >
                          <strong className="text-[var(--text-primary)]">
                            {beat.role || `Nhịp ${idx + 1}`}
                          </strong>
                          {beat.duration_s ? `(${beat.duration_s}s)` : ""}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 overflow-hidden">
                    <table className="w-full text-left text-[11.5px]">
                      <thead>
                        <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                          <th className="px-2.5 py-1.5 font-medium">
                            Loại / Góc
                          </th>
                          <th className="px-2.5 py-1.5 font-medium text-right">
                            Bài (72h)
                          </th>
                          <th className="px-2.5 py-1.5 font-medium text-right">
                            Điểm
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {fmt.stats && fmt.stats.length > 0 ? (
                          fmt.stats.map((st, idx) => (
                            <tr
                              key={`${st.content_kind}-${st.angle}-${idx}`}
                              className="border-b last:border-b-0 border-[var(--border-subtle)] text-[var(--text-secondary)]"
                            >
                              <td className="px-2.5 py-1">
                                <span className="font-medium text-[var(--text-primary)]">
                                  {st.content_kind === "growth"
                                    ? "Tăng trưởng"
                                    : "Quảng bá"}
                                </span>
                                {st.angle ? (
                                  <span className="text-[var(--text-muted)]">
                                    {" "}
                                    · {st.angle}
                                  </span>
                                ) : null}
                              </td>
                              <td className="px-2.5 py-1 text-right tabular-nums">
                                {st.posts}
                              </td>
                              <td className="px-2.5 py-1 text-right tabular-nums font-medium text-[var(--text-primary)]">
                                {st.score.toFixed(2)}
                              </td>
                            </tr>
                          ))
                        ) : (
                          <tr className="text-[var(--text-muted)]">
                            <td className="px-2.5 py-1">
                              Chưa có bài đạt mốc 72h
                            </td>
                            <td className="px-2.5 py-1 text-right tabular-nums">
                              0
                            </td>
                            <td className="px-2.5 py-1 text-right tabular-nums">
                              —
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="pt-2 border-t border-[var(--border-subtle)] flex items-center justify-between gap-2 text-[12px] text-[var(--text-muted)]">
                  <span className="tabular-nums">
                    Gặp gần nhất:{" "}
                    {fmt.last_seen_at
                      ? new Date(fmt.last_seen_at).toLocaleDateString("vi-VN")
                      : "—"}
                  </span>
                  <div className="w-[155px]">
                    <SelectBox
                      aria-label={`Trạng thái format ${fmt.name}`}
                      value={fmt.status}
                      disabled={busy}
                      onChange={(e) =>
                        void changeStatus(
                          fmt.id,
                          e.target.value as FormatStatus
                        )
                      }
                    >
                      <option value="active">Đang mạnh</option>
                      <option value="fading">Đang giảm nhiệt</option>
                      <option value="retired">Ngừng dùng</option>
                    </SelectBox>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
