"use client";

import React, { useEffect, useState } from "react";
import { ArrowRightCircle, CheckCircle2, Loader2, Radio, Save } from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextareaBox, TextInput } from "@/components/ui/form-controls";

export type ChannelStage = "launch" | "growth" | "monetize";

export interface ChannelPersona {
  voice: string;
  audience: string;
  visual_style: string;
  do: string[];
  dont: string[];
}

export interface StageGoalMix {
  growth: number;
  promo: number;
}

export interface ChannelProfileData {
  workspace_id: number;
  stage: ChannelStage;
  stage_suggestion: "" | ChannelStage;
  persona: ChannelPersona;
  goal_mix: Record<ChannelStage, StageGoalMix>;
  current_mix: StageGoalMix;
  stage_rules: Partial<Record<ChannelStage, { min_posts?: number }>>;
  daily_post_cap: number;
  updated_at: string;
}

const STAGE_OPTIONS: Array<{
  value: ChannelStage;
  label: string;
  hint: string;
}> = [
  {
    value: "launch",
    label: "Khởi động (Launch)",
    hint: "Ưu tiên nội dung kéo tương tác và xây tệp người xem nền tảng (mặc định 95% Growth / 5% Promo).",
  },
  {
    value: "growth",
    label: "Tăng trưởng (Growth)",
    hint: "Mở rộng tệp khán giả ổn định kết hợp lồng ghép sản phẩm chọn lọc (mặc định 80% Growth / 20% Promo).",
  },
  {
    value: "monetize",
    label: "Chuyển đổi (Monetize)",
    hint: "Tăng tần suất nội dung bán hàng/affiliate khi kênh đã có độ tin cậy (mặc định 60% Growth / 40% Promo).",
  },
];

const STAGE_LABELS: Record<ChannelStage, string> = {
  launch: "Khởi động (Launch)",
  growth: "Tăng trưởng (Growth)",
  monetize: "Chuyển đổi (Monetize)",
};

const DEFAULT_GOAL_MIX: Record<ChannelStage, StageGoalMix> = {
  launch: { growth: 95, promo: 5 },
  growth: { growth: 80, promo: 20 },
  monetize: { growth: 60, promo: 40 },
};

interface ChannelProfileTabProps {
  onMessage: (msg: string) => void;
  onError: (err: string) => void;
}

export function ChannelProfileTab({ onMessage, onError }: ChannelProfileTabProps) {
  const { activeWorkspaceId, activeWorkspace } = useWorkspace();

  const [stage, setStage] = useState<ChannelStage>("launch");
  const [stageSuggestion, setStageSuggestion] = useState<"" | ChannelStage>("");
  const [goalMix, setGoalMix] = useState<Record<ChannelStage, StageGoalMix>>(DEFAULT_GOAL_MIX);
  const [voice, setVoice] = useState("");
  const [audience, setAudience] = useState("");
  const [visualStyle, setVisualStyle] = useState("");
  const [doLines, setDoLines] = useState("");
  const [dontLines, setDontLines] = useState("");
  const [dailyPostCap, setDailyPostCap] = useState(3);
  const [growthMinPosts, setGrowthMinPosts] = useState("");
  const [monetizeMinPosts, setMonetizeMinPosts] = useState("");
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const hydrateFromProfile = (p: ChannelProfileData) => {
    setStage(p.stage || "launch");
    setStageSuggestion(p.stage_suggestion || "");
    setGoalMix(p.goal_mix || DEFAULT_GOAL_MIX);
    setVoice(p.persona?.voice || "");
    setAudience(p.persona?.audience || "");
    setVisualStyle(p.persona?.visual_style || "");
    setDoLines((p.persona?.do || []).join("\n"));
    setDontLines((p.persona?.dont || []).join("\n"));
    setDailyPostCap(p.daily_post_cap || 3);
    setGrowthMinPosts(
      p.stage_rules?.growth?.min_posts ? String(p.stage_rules.growth.min_posts) : ""
    );
    setMonetizeMinPosts(
      p.stage_rules?.monetize?.min_posts ? String(p.stage_rules.monetize.min_posts) : ""
    );
  };

  const { loading, reload } = useApiQuery(
    async (signal) => {
      const res = await apiFetch<{ profile: ChannelProfileData }>(
        `/api/v1/workspaces/${activeWorkspaceId}/channel-profile`,
        { signal }
      );
      if (res.profile) {
        hydrateFromProfile(res.profile);
      }
      return res.profile;
    },
    [activeWorkspaceId],
    { fallbackError: "Không thể tải hồ sơ kênh" }
  );

  useEffect(() => {
    onMessage("");
  }, [activeWorkspaceId, onMessage]);

  const currentStageMix = goalMix[stage] || DEFAULT_GOAL_MIX[stage];

  const handleCurrentGrowthChange = (raw: string) => {
    const num = Math.max(0, Math.min(100, Math.round(Number(raw) || 0)));
    setGoalMix((prev) => ({
      ...prev,
      [stage]: { growth: num, promo: 100 - num },
    }));
  };

  const handleCurrentPromoChange = (raw: string) => {
    const num = Math.max(0, Math.min(100, Math.round(Number(raw) || 0)));
    setGoalMix((prev) => ({
      ...prev,
      [stage]: { growth: 100 - num, promo: num },
    }));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    onError("");
    onMessage("");

    if (currentStageMix.growth + currentStageMix.promo !== 100) {
      const m = "Tổng tỷ lệ Growth và Promo phải bằng 100%.";
      onError(m);
      toast.error(m);
      return;
    }

    const stageRules: Record<string, { min_posts: number }> = {};
    if (growthMinPosts.trim()) {
      const gp = Number(growthMinPosts.trim());
      if (!Number.isInteger(gp) || gp < 1) {
        const m = "Ngưỡng bài đăng chuyển sang Tăng trưởng phải là số nguyên >= 1.";
        onError(m);
        toast.error(m);
        return;
      }
      stageRules.growth = { min_posts: gp };
    }
    if (monetizeMinPosts.trim()) {
      const mp = Number(monetizeMinPosts.trim());
      if (!Number.isInteger(mp) || mp < 1) {
        const m = "Ngưỡng bài đăng chuyển sang Chuyển đổi phải là số nguyên >= 1.";
        onError(m);
        toast.error(m);
        return;
      }
      stageRules.monetize = { min_posts: mp };
    }

    setSaving(true);
    try {
      const res = await apiFetch<{ profile: ChannelProfileData }>(
        `/api/v1/workspaces/${activeWorkspaceId}/channel-profile`,
        {
          method: "PUT",
          body: JSON.stringify({
            stage,
            goal_mix: goalMix,
            daily_post_cap: Number(dailyPostCap),
            stage_rules: stageRules,
            persona: {
              voice: voice.trim(),
              audience: audience.trim(),
              visual_style: visualStyle.trim(),
              do: doLines
                .split("\n")
                .map((s) => s.trim())
                .filter(Boolean),
              dont: dontLines
                .split("\n")
                .map((s) => s.trim())
                .filter(Boolean),
            },
          }),
        }
      );
      if (res.profile) {
        hydrateFromProfile(res.profile);
      }
      const successMsg = `Đã lưu hồ sơ kênh "${activeWorkspace?.name || `#${activeWorkspaceId}`}".`;
      onMessage(successMsg);
      toast.success(successMsg);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể lưu hồ sơ kênh";
      onError(m);
      toast.error(m);
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmStage = async () => {
    if (!stageSuggestion) return;
    onError("");
    onMessage("");
    setConfirming(true);
    try {
      const res = await apiFetch<{ profile: ChannelProfileData }>(
        `/api/v1/workspaces/${activeWorkspaceId}/channel-profile/confirm-stage`,
        { method: "POST" }
      );
      if (res.profile) {
        hydrateFromProfile(res.profile);
      }
      const successMsg = `Đã chuyển kênh sang giai đoạn ${STAGE_LABELS[stageSuggestion]}.`;
      onMessage(successMsg);
      toast.success(successMsg);
      await reload();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể xác nhận chuyển giai đoạn";
      onError(m);
      toast.error(m);
    } finally {
      setConfirming(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-2.5 text-[13px]">
        <div className="flex items-center gap-2">
          <Radio className="w-4 h-4 text-[var(--c-icon)]" />
          <span className="text-[var(--text-secondary)]">Đang cấu hình kênh:</span>
          <strong className="text-[var(--text-primary)]">
            {activeWorkspace?.name || `Workspace #${activeWorkspaceId}`}
          </strong>
          {activeWorkspace?.niche && activeWorkspace.niche !== "general" && (
            <Badge tone="cluster">Ngách: {activeWorkspace.niche}</Badge>
          )}
        </div>
        <Badge tone="emerald">{STAGE_LABELS[stage]}</Badge>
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
            onClick={() => void handleConfirmStage()}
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
              onChange={(e) => handleCurrentGrowthChange(e.target.value)}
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
              onChange={(e) => handleCurrentPromoChange(e.target.value)}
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

      <Card className="space-y-4">
        <SectionHeading>Bản sắc &amp; Persona của kênh</SectionHeading>

        <div className="grid md:grid-cols-3 gap-3.5">
          <div>
            <FieldLabel htmlFor="ch-voice">Giọng điệu thương hiệu (voice)</FieldLabel>
            <TextInput
              id="ch-voice"
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
              placeholder="VD: Thân thiện, súc tích, chuyên gia thực chiến"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-audience">Khán giả mục tiêu (audience)</FieldLabel>
            <TextInput
              id="ch-audience"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
              placeholder="VD: Nữ văn phòng 22–35 tuổi yêu thích chăm sóc da"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-visual">Phong cách hình ảnh (visual_style)</FieldLabel>
            <TextInput
              id="ch-visual"
              value={visualStyle}
              onChange={(e) => setVisualStyle(e.target.value)}
              placeholder="VD: Ánh sáng tự nhiên ấm, cận cảnh chi tiết thật"
            />
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-3.5">
          <div>
            <FieldLabel htmlFor="ch-do">Nguyên tắc nên làm (mỗi dòng 1 ý)</FieldLabel>
            <TextareaBox
              id="ch-do"
              rows={3}
              value={doLines}
              onChange={(e) => setDoLines(e.target.value)}
              placeholder={"Mở đầu bằng tình huống thực tế trong 2 giây đầu\nDùng từ ngữ đời thường dễ hiểu"}
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-dont">Điều cấm / tránh làm (mỗi dòng 1 ý)</FieldLabel>
            <TextareaBox
              id="ch-dont"
              rows={3}
              value={dontLines}
              onChange={(e) => setDontLines(e.target.value)}
              placeholder={"Không hứa hẹn công dụng thần tốc\nKhông mở đầu bằng câu chào dài dòng"}
            />
          </div>
        </div>

        <div className="flex justify-end pt-1">
          <Button type="submit" disabled={saving || loading}>
            {saving ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Đang lưu hồ sơ...
              </>
            ) : (
              <>
                <Save className="w-4 h-4" /> Lưu Hồ Sơ Kênh
              </>
            )}
          </Button>
        </div>
      </Card>
    </form>
  );
}
