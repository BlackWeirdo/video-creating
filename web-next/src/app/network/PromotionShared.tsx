"use client";

import React from "react";
import { Pause, Play, RefreshCw, Square } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox } from "@/components/ui/form-controls";

export interface ChannelOption {
  workspace_id: number;
  name: string;
}

export const PROMOTION_STATUS_META: Record<
  string,
  { label: string; tone: "emerald" | "amber" | "neutral" }
> = {
  active: { label: "Đang chạy", tone: "emerald" },
  paused: { label: "Tạm dừng", tone: "amber" },
  ended: { label: "Đã kết thúc", tone: "neutral" },
};

export function PromotionStatusBadge({ status }: { status: string }) {
  const meta = PROMOTION_STATUS_META[status] || PROMOTION_STATUS_META.active;
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

export function ChannelSelectField({
  id,
  label,
  value,
  channels,
  placeholder,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  channels: ChannelOption[];
  placeholder?: string;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <SelectBox
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {channels.map((ch) => (
          <option key={ch.workspace_id} value={String(ch.workspace_id)}>
            {ch.name}
          </option>
        ))}
      </SelectBox>
    </div>
  );
}

export function PromotionStatusActions({
  status,
  busy,
  onReassign,
  onChangeStatus,
}: {
  status: string;
  busy: boolean;
  onReassign?: () => void;
  onChangeStatus: (nextStatus: "active" | "paused" | "ended") => void;
}) {
  if (status === "ended") return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {onReassign && (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={onReassign}
        >
          <RefreshCw className="w-3.5 h-3.5" /> Chấm lại
        </Button>
      )}
      {status === "active" && (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => onChangeStatus("paused")}
        >
          <Pause className="w-3.5 h-3.5" /> Tạm dừng
        </Button>
      )}
      {status === "paused" && (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => onChangeStatus("active")}
        >
          <Play className="w-3.5 h-3.5" /> Tiếp tục
        </Button>
      )}
      <Button
        type="button"
        size="sm"
        variant="danger"
        disabled={busy}
        onClick={() => onChangeStatus("ended")}
      >
        <Square className="w-3.5 h-3.5" /> Kết thúc
      </Button>
    </div>
  );
}
