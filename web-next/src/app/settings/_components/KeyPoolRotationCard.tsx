"use client";

import React, { useState } from "react";
import { Eye, EyeOff, KeyRound, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { PooledKeyRow } from "@/app/settings/types";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import { EmptyState } from "@/components/vc/StatCard";

export function KeyPoolRotationCard({
  poolKeys,
  onReload,
  onMessage,
  onError,
}: {
  poolKeys: PooledKeyRow[];
  onReload: () => Promise<void>;
  onMessage: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [poolProvider, setPoolProvider] = useState("gemini");
  const [poolLabel, setPoolLabel] = useState("");
  const [poolSecret, setPoolSecret] = useState("");
  const [showPoolSecret, setShowPoolSecret] = useState(false);

  const addPoolKey = async () => {
    if (!poolSecret.trim()) return;
    onError?.("");
    try {
      await apiFetch("/api/v1/key-pool", {
        method: "POST",
        body: JSON.stringify({
          provider: poolProvider,
          label: poolLabel,
          raw_secret: poolSecret,
        }),
      });
      setPoolLabel("");
      setPoolSecret("");
      const m = "Đã thêm khóa mới vào bể xoay vòng tự động.";
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg = e2 instanceof Error ? e2.message : "Không thể thêm khóa vào bể";
      onError?.(msg);
      toast.error(msg);
    }
  };

  return (
    <Card className="space-y-3.5">
      <SectionHeading className="tabular-nums">
        <KeyRound className="w-4 h-4 text-[var(--c-icon)]" /> Bể Xoay Vòng Nhiều
        Khóa API ({poolKeys.length})
      </SectionHeading>

      <div className="grid md:grid-cols-4 gap-2.5 items-end">
        <div>
          <FieldLabel htmlFor="pool-prov">Nhà cung cấp</FieldLabel>
          <SelectBox
            id="pool-prov"
            value={poolProvider}
            onChange={(e) => setPoolProvider(e.target.value)}
          >
            <option value="gemini">Gemini</option>
            <option value="claude">Claude (Chính hãng)</option>
            <option value="openai_compat">OpenAI tương thích</option>
            <option value="fal">fal.ai</option>
            <option value="elevenlabs">ElevenLabs</option>
            <option value="muse">Muse Spark</option>
          </SelectBox>
        </div>
        <div>
          <FieldLabel htmlFor="pool-lbl">Nhãn gợi nhớ</FieldLabel>
          <TextInput
            id="pool-lbl"
            value={poolLabel}
            onChange={(e) => setPoolLabel(e.target.value)}
            placeholder="VD: Tài khoản 1"
          />
        </div>
        <div>
          <FieldLabel htmlFor="pool-sec">Khóa API mới</FieldLabel>
          <div className="relative">
            <TextInput
              id="pool-sec"
              type={showPoolSecret ? "text" : "password"}
              value={poolSecret}
              onChange={(e) => setPoolSecret(e.target.value)}
              placeholder="Dán khóa API..."
              className="pr-10"
            />
            <button
              type="button"
              onClick={() => setShowPoolSecret((v) => !v)}
              aria-label={showPoolSecret ? "Ẩn khóa" : "Hiện khóa"}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              {showPoolSecret ? (
                <EyeOff className="w-4 h-4" />
              ) : (
                <Eye className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>
        <Button
          type="button"
          variant="emerald"
          onClick={() => void addPoolKey()}
        >
          <Plus className="w-4 h-4" /> Thêm vào Bể
        </Button>
      </div>

      {poolKeys.length === 0 ? (
        <EmptyState
          title="Chưa có khóa nào trong bể xoay vòng"
          description="Thêm nhiều khóa Gemini hoặc Claude để tự động luân phiên khi chạm giới hạn tần suất."
        />
      ) : (
        <div className="space-y-2">
          {poolKeys.map((k) => (
            <div
              key={k.id}
              className="flex items-center justify-between gap-2 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2.5"
            >
              <div className="flex flex-wrap items-center gap-2 text-[13px]">
                <Badge tone="sky" className="uppercase">
                  {k.provider}
                </Badge>
                <strong className="text-[var(--text-primary)]">
                  {k.label || `Khóa #${k.id}`}
                </strong>
                <span className="font-mono text-[12px] text-[var(--text-muted)]">
                  ({k.masked_preview})
                </span>
                <span className="text-[12px] text-[var(--text-muted)] tabular-nums">
                  • Đã gọi: {k.use_count} lần
                </span>
                {k.is_cooling_down && (
                  <Badge tone="amber">Đang nghỉ hồi hạn mức</Badge>
                )}
              </div>
              <Button
                type="button"
                size="icon"
                variant="ghost"
                aria-label={`Xóa khóa ${k.label || k.id}`}
                onClick={async () => {
                  onError?.("");
                  try {
                    await apiFetch(`/api/v1/key-pool/${k.id}`, {
                      method: "DELETE",
                    });
                    await onReload();
                  } catch (e2) {
                    const msg =
                      e2 instanceof Error
                        ? e2.message
                        : "Không thể xóa khóa API";
                    onError?.(msg);
                    toast.error(msg);
                  }
                }}
              >
                <Trash2 className="w-4 h-4 text-rose-400" />
              </Button>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
