"use client";

import React from "react";
import {
  ArrowRightCircle,
  CheckCircle2,
  Loader2,
  Radio,
  Sparkles,
} from "lucide-react";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextInput } from "@/components/ui/form-controls";
import {
  ChannelStage,
  DEFAULT_GOAL_MIX,
  STAGE_LABELS,
  STAGE_OPTIONS,
  StageGoalMix,
} from "@/app/settings/_components/channel-profile-types";

export function ChannelStageMixCard({
  workspaceName,
  workspaceNiche,
  stage,
  setStage,
  stageSuggestion,
  confirming,
  onConfirmStage,
  onOpenBootstrap,
  goalMix,
  currentStageMix,
  onGrowthChange,
  onPromoChange,
  dailyPostCap,
  setDailyPostCap,
  growthMinPosts,
  setGrowthMinPosts,
  monetizeMinPosts,
  setMonetizeMinPosts,
}: {
  workspaceName: string;
  workspaceNiche?: string;
  stage: ChannelStage;
  setStage: (s: ChannelStage) => void;
  stageSuggestion: "" | ChannelStage;
  confirming: boolean;
  onConfirmStage: () => Promise<void>;
  onOpenBootstrap: () => void;
  goalMix: Record<ChannelStage, StageGoalMix>;
  currentStageMix: StageGoalMix;
  onGrowthChange: (raw: string) => void;
  onPromoChange: (raw: string) => void;
  dailyPostCap: number;
  setDailyPostCap: (n: number) => void;
  growthMinPosts: string;
  setGrowthMinPosts: (v: string) => void;
  monetizeMinPosts: string;
  setMonetizeMinPosts: (v: string) => void;
}) {
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-2.5 text-[13px]">
        <div className="flex flex-wrap items-center gap-2">
          <Radio className="w-4 h-4 text-[var(--c-icon)]" />
          <span className="text-[var(--text-secondary)]">Đang cấu hình kênh:</span>
          <strong className="text-[var(--text-primary)]">{workspaceName}</strong>
          {workspaceNiche && workspaceNiche !== "general" && (
            <Badge tone="cluster">Ngách: {workspaceNiche}</Badge>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={onOpenBootstrap}
          >
            <Sparkles className="w-3.5 h-3.5 text-[var(--c-icon)]" /> Khởi tạo kênh bằng AI
          </Button>
          <Badge tone="emerald">{STAGE_LABELS[stage]}</Badge>
        </div>
      </div>

      {stageSuggestion && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 text-[13px] text-[var(--st-amber-tx)]"
        >
          <div className="flex items-center gap-2">
            <ArrowRightCircle className="w-4 h-4 shrink-0" />
            <span>
              <strong>
                Đề xuất chuyển sang giai đoạn {STAGE_LABELS[stageSuggestion]}
              </strong>{" "}
              — kênh đã đạt ngưỡng bài đăng đã xuất bản theo quy tắc chuyển giai đoạn.
            </span>
          </div>
          <Button
            type="button"
            size="sm"
            disabled={confirming}
            onClick={() => void onConfirmStage()}
          >
            {confirming ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang xác nhận...
              </>
            ) : (
              <>
                <CheckCircle2 className="w-3.5 h-3.5" /> Xác nhận chuyển giai đoạn
              </>
            )}
          </Button>
        </div>
      )}

      <Card tinted className="space-y-4">
        <SectionHeading>
          <Radio className="w-4 h-4 text-[var(--c-icon)]" /> Giai đoạn kênh &amp; Tỷ lệ nội dung
        </SectionHeading>

        <div className="grid md:grid-cols-3 gap-3">
          {STAGE_OPTIONS.map((opt) => {
            const active = stage === opt.value;
            const mix = goalMix[opt.value] || DEFAULT_GOAL_MIX[opt.value];
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => setStage(opt.value)}
                className={`text-left rounded-[11px] border p-3.5 transition-colors cursor-pointer ${
                  active
                    ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                    : "border-[var(--border-subtle)] bg-[var(--bg-card)] hover:border-[var(--border-strong)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13.5px] font-bold text-[var(--text-primary)]">
                    {opt.label}
                  </span>
                  <Badge tone={active ? "emerald" : "neutral"} className="tabular-nums">
                    {mix.growth}/{mix.promo}
                  </Badge>
                </div>
                <p className="mt-1.5 text-[12px] text-[var(--text-secondary)] leading-relaxed">
                  {opt.hint}
                </p>
              </button>
            );
          })}
        </div>

        <div className="grid md:grid-cols-3 gap-3.5 pt-1">
          <div>
            <FieldLabel htmlFor="ch-growth-pct">
              Tỷ lệ Growth của {STAGE_LABELS[stage]} (%)
            </FieldLabel>
            <TextInput
              id="ch-growth-pct"
              type="number"
              min={0}
              max={100}
              value={currentStageMix.growth}
              onChange={(e) => onGrowthChange(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-promo-pct">
              Tỷ lệ Promo của {STAGE_LABELS[stage]} (%)
            </FieldLabel>
            <TextInput
              id="ch-promo-pct"
              type="number"
              min={0}
              max={100}
              value={currentStageMix.promo}
              onChange={(e) => onPromoChange(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-daily-cap">Giới hạn đăng mỗi ngày (1–20)</FieldLabel>
            <TextInput
              id="ch-daily-cap"
              type="number"
              min={1}
              max={20}
              value={dailyPostCap}
              onChange={(e) => setDailyPostCap(Number(e.target.value) || 1)}
            />
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-3.5 pt-1">
          <div>
            <FieldLabel htmlFor="ch-rule-growth">
              Đề xuất lên Tăng trưởng khi đạt số bài đã đăng (tùy chọn)
            </FieldLabel>
            <TextInput
              id="ch-rule-growth"
              type="number"
              min={1}
              value={growthMinPosts}
              onChange={(e) => setGrowthMinPosts(e.target.value)}
              placeholder="VD: 30"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-rule-monetize">
              Đề xuất lên Chuyển đổi khi đạt số bài đã đăng (tùy chọn)
            </FieldLabel>
            <TextInput
              id="ch-rule-monetize"
              type="number"
              min={1}
              value={monetizeMinPosts}
              onChange={(e) => setMonetizeMinPosts(e.target.value)}
              placeholder="VD: 100"
            />
          </div>
        </div>
      </Card>
    </>
  );
}
