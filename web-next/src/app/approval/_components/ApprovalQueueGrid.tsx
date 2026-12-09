"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Download,
  Mic,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  ApprovalVideo,
  HARD_GATE_LABELS,
  REJECT_REASONS,
  RejectReasonCode,
} from "@/app/approval/types";
import { EmptyState } from "@/components/vc/StatCard";
import { Card, CardTitleRow, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TextInput } from "@/components/ui/form-controls";

export function ApprovalQueueGrid({
  pending,
  selectedIds,
  onToggleSelect,
  onToggleSelectAll,
  onApprove,
  onReject,
  onRedo,
  onRevoice,
}: {
  pending: ApprovalVideo[];
  selectedIds: number[];
  onToggleSelect: (id: number) => void;
  onToggleSelectAll: () => void;
  onApprove: (id: number) => Promise<void>;
  onReject: (id: number, reasonCode: RejectReasonCode, note: string) => Promise<void>;
  onRedo: (id: number) => Promise<void>;
  onRevoice: (id: number) => Promise<void>;
}) {
  const [rejectingId, setRejectingId] = useState<number | null>(null);
  const [selectedCode, setSelectedCode] = useState<RejectReasonCode>("boring_hook");
  const [rejectNote, setRejectNote] = useState("");
  const [submittingReject, setSubmittingReject] = useState(false);
  const [redoingId, setRedoingId] = useState<number | null>(null);
  const [revoicingId, setRevoicingId] = useState<number | null>(null);

  const handleRedo = async (id: number) => {
    setRedoingId(id);
    try {
      await onRedo(id);
    } finally {
      setRedoingId(null);
    }
  };

  const handleRevoice = async (id: number) => {
    setRevoicingId(id);
    try {
      await onRevoice(id);
    } finally {
      setRevoicingId(null);
    }
  };

  const openRejectPicker = (id: number) => {
    if (rejectingId === id) {
      setRejectingId(null);
      return;
    }
    setRejectingId(id);
    setSelectedCode("boring_hook");
    setRejectNote("");
  };

  const confirmReject = async (id: number) => {
    setSubmittingReject(true);
    try {
      await onReject(id, selectedCode, rejectNote);
      setRejectingId(null);
      setRejectNote("");
    } finally {
      setSubmittingReject(false);
    }
  };

  return (
    <Card tinted className="space-y-4">
      <CardTitleRow>
        <SectionHeading className="tabular-nums">
          Video Chờ Duyệt ({pending.length})
        </SectionHeading>
        {pending.length > 0 && (
          <button
            type="button"
            onClick={onToggleSelectAll}
            className="text-[12.5px] font-semibold text-[var(--c-tx)] hover:underline cursor-pointer"
          >
            {selectedIds.length === pending.length
              ? "Bỏ chọn tất cả"
              : "Chọn tất cả"}
          </button>
        )}
      </CardTitleRow>

      {pending.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="w-5 h-5" />}
          title="Không có video chờ duyệt"
          description="Tất cả video hoàn tất trong Workspace này đã được kiểm duyệt."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {pending.map((v) => {
            const hardGates = Array.isArray(v.qc?.hard_gates)
              ? v.qc.hard_gates
              : null;
            const isRejectOpen = rejectingId === v.id;

            return (
              <article
                key={v.id}
                className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <label className="flex items-center gap-2.5 font-semibold text-[14px] text-[var(--text-primary)] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(v.id)}
                      onChange={() => onToggleSelect(v.id)}
                      className="h-4 w-4 accent-[var(--c-solid)]"
                    />
                    <span>
                      #{v.id} — {v.plan?.title || "Chưa đặt tiêu đề"}
                    </span>
                  </label>
                  <div className="flex flex-wrap items-center justify-end gap-1.5">
                    {hardGates !== null && hardGates.length === 0 && (
                      <Badge tone="emerald" className="text-[11px]">
                        <ShieldCheck className="w-3 h-3" /> Đạt cổng cứng
                      </Badge>
                    )}
                    <Badge tone="neutral">
                      {v.aspect_ratio} • {v.style_preset}
                    </Badge>
                  </div>
                </div>

                {v.output_url && (
                  <div className="aspect-video w-full overflow-hidden rounded-[9px] bg-black border border-[var(--border-subtle)]">
                    <video
                      controls
                      src={v.output_url}
                      className="h-full w-full object-contain"
                    />
                  </div>
                )}

                {hardGates && hardGates.length > 0 && (
                  <div className="rounded-[9px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3 py-2 text-[12.5px] text-[var(--st-rose-tx)] space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <ShieldAlert className="w-4 h-4 shrink-0" />
                      <span>Vi phạm cổng kiểm định cứng (chặn tự động duyệt):</span>
                    </div>
                    <ul className="list-disc pl-5 space-y-0.5 text-[12px]">
                      {hardGates.map((g) => (
                        <li key={g}>{HARD_GATE_LABELS[g] || g}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {v.unsupported_claims?.length > 0 && (
                  <div className="flex items-start gap-2 rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12.5px] text-[var(--st-amber-tx)]">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>
                      Cảnh báo tuyên bố chưa đối chiếu dữ kiện:{" "}
                      {v.unsupported_claims.join(", ")}
                    </span>
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => void onApprove(v.id)}
                  >
                    <Check className="w-3.5 h-3.5" /> Duyệt đăng
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="danger"
                    onClick={() => openRejectPicker(v.id)}
                  >
                    <X className="w-3.5 h-3.5" /> Từ chối
                  </Button>
                  {v.engine !== "studio" && (
                    <>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={redoingId === v.id}
                        onClick={() => void handleRedo(v.id)}
                      >
                        <RefreshCw className="w-3.5 h-3.5" />{" "}
                        {redoingId === v.id ? "Đang gửi…" : "Làm lại"}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={revoicingId === v.id}
                        onClick={() => void handleRevoice(v.id)}
                      >
                        <Mic className="w-3.5 h-3.5" />{" "}
                        {revoicingId === v.id ? "Đang gửi…" : "Lồng tiếng lại"}
                      </Button>
                    </>
                  )}
                  {v.output_url && (
                    <Button asChild size="sm" variant="secondary">
                      <a href={`/api/v1/videos/${v.id}/publish-pack`}>
                        <Download className="w-3.5 h-3.5" /> Gói 5 MXH (.zip)
                      </a>
                    </Button>
                  )}
                </div>

                {isRejectOpen && (
                  <div className="rounded-[10px] border border-[var(--st-rose-bd)] bg-[var(--bg-card)] p-3 space-y-2.5">
                    <div className="text-[12.5px] font-semibold text-[var(--text-primary)]">
                      Chọn lý do từ chối để AI rút kinh nghiệm cho kịch bản sau:
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {REJECT_REASONS.map((item) => {
                        const active = selectedCode === item.code;
                        return (
                          <button
                            key={item.code}
                            type="button"
                            onClick={() => setSelectedCode(item.code)}
                            className={`rounded-full border px-2.5 py-1 text-[12px] font-medium transition-colors cursor-pointer ${
                              active
                                ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] text-[var(--st-rose-tx)] font-semibold"
                                : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--c-bd)]"
                            }`}
                          >
                            {item.label}
                          </button>
                        );
                      })}
                    </div>
                    <TextInput
                      value={rejectNote}
                      onChange={(e) => setRejectNote(e.target.value)}
                      placeholder="Ghi chú chi tiết thêm (tùy chọn)..."
                      className="text-[12.5px]"
                    />
                    <div className="flex justify-end gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={submittingReject}
                        onClick={() => setRejectingId(null)}
                      >
                        Hủy
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        disabled={submittingReject}
                        onClick={() => void confirmReject(v.id)}
                      >
                        {submittingReject ? "Đang lưu..." : "Xác nhận từ chối"}
                      </Button>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </Card>
  );
}
