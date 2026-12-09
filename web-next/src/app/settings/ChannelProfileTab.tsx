"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowRightCircle,
  CheckCircle2,
  ExternalLink,
  Globe,
  Layers,
  Loader2,
  Radio,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { PapercraftStatus } from "@/app/footage/types";
import type { Offer } from "@/app/offers/types";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  TextareaBox,
  TextInput,
} from "@/components/ui/form-controls";
import { ModalDialog } from "@/components/ui/overlays";
import { ChannelSeriesSection } from "@/app/settings/ChannelSeriesSection";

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

export type BioCtaKind = "zalo" | "telegram" | "email";

export interface BioCtaItem {
  kind: BioCtaKind;
  label: string;
  url: string;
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
  bio_url?: string;
  bio_published_at?: string | null;
  bio_ctas?: BioCtaItem[];
  presenter_character_id?: number | null;
  papercraft_worlds?: string[];
  updated_at: string;
}

interface CharacterOption {
  id: number;
  name: string;
}

interface BootstrapWatchItem {
  source: string;
  kind: string;
  value: string;
}

interface ChannelBootstrapDraft {
  workspace_id: number;
  niche: string;
  offer_id: number | null;
  ready_sources: string[];
  watch_items: BootstrapWatchItem[];
  hot_thresholds: {
    min_views: number;
    min_outlier_mult: number;
  };
  persona: ChannelPersona;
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
  const { activeWorkspaceId, activeWorkspace, refreshWorkspaces } = useWorkspace();

  // WP-4.7 Channel basic info form state (sibling form, synced only when not dirty)
  const [channelName, setChannelName] = useState("");
  const [channelNiche, setChannelNiche] = useState("");
  const [channelTgChatId, setChannelTgChatId] = useState("");
  const [infoDirty, setInfoDirty] = useState(false);
  const [savingInfo, setSavingInfo] = useState(false);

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
  const [bioUrl, setBioUrl] = useState("");
  const [bioPublishedAt, setBioPublishedAt] = useState<string | null>(null);
  const [bioCtas, setBioCtas] = useState<BioCtaItem[]>([]);
  const [presenterCharacterId, setPresenterCharacterId] = useState("");
  const [papercraftWorlds, setPapercraftWorlds] = useState<string[]>([]);
  const [publishingBio, setPublishingBio] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);

  // WP-1.4 AI Channel Bootstrap modal state
  const [bootstrapOpen, setBootstrapOpen] = useState(false);
  const [bootstrapNiche, setBootstrapNiche] = useState("");
  const [bootstrapOfferId, setBootstrapOfferId] = useState("");
  const [bootstrapGenerating, setBootstrapGenerating] = useState(false);
  const [bootstrapApplying, setBootstrapApplying] = useState(false);
  const [bootstrapDraft, setBootstrapDraft] = useState<ChannelBootstrapDraft | null>(null);
  const [tickedIndices, setTickedIndices] = useState<Record<number, boolean>>({});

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
    setBioUrl(p.bio_url || "");
    setBioPublishedAt(p.bio_published_at || null);
    setBioCtas(Array.isArray(p.bio_ctas) ? p.bio_ctas : []);
    setPresenterCharacterId(
      p.presenter_character_id ? String(p.presenter_character_id) : ""
    );
    setPapercraftWorlds(
      Array.isArray(p.papercraft_worlds) ? p.papercraft_worlds : []
    );
  };

  const isFullAi = activeWorkspace?.content_policy === "full_ai";

  const { data: papercraftStatus } = useApiQuery<PapercraftStatus | null>(
    async (signal) => {
      if (!isFullAi) {
        return null;
      }
      return apiFetch<PapercraftStatus>("/api/v1/papercraft/status", { signal });
    },
    [isFullAi],
    { fallbackError: "Không thể tải danh sách thế giới cảnh giấy" }
  );

  const { data: workspaceCharacters } = useApiQuery<CharacterOption[]>(
    async (signal) => {
      const res = await apiFetch<{ characters: CharacterOption[] }>(
        `/api/v1/characters?workspace_id=${activeWorkspaceId}`,
        { signal }
      );
      return res.characters || [];
    },
    [activeWorkspaceId],
    { fallbackError: "Không thể tải danh sách nhân vật của kênh" }
  );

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

  const { data: workspaceOffers } = useApiQuery<Offer[]>(
    async (signal) => {
      const res = await apiFetch<{ offers: Offer[] }>(
        `/api/v1/offers?workspace_id=${activeWorkspaceId}`,
        { signal }
      );
      return res.offers || [];
    },
    [activeWorkspaceId],
    { fallbackError: "Không thể tải danh sách Offer của kênh" }
  );

  useEffect(() => {
    onMessage("");
  }, [activeWorkspaceId, onMessage]);

  useEffect(() => {
    setInfoDirty(false);
    if (activeWorkspace && activeWorkspace.id === activeWorkspaceId) {
      setChannelName(activeWorkspace.name || "");
      setChannelNiche(activeWorkspace.niche || "general");
      setChannelTgChatId(activeWorkspace.tg_chat_id || "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspaceId]);

  useEffect(() => {
    if (infoDirty || !activeWorkspace || activeWorkspace.id !== activeWorkspaceId) {
      return;
    }
    setChannelName(activeWorkspace.name || "");
    setChannelNiche(activeWorkspace.niche || "general");
    setChannelTgChatId(activeWorkspace.tg_chat_id || "");
  }, [activeWorkspace, activeWorkspaceId, infoDirty]);

  const handleSaveChannelInfo = async (e: React.FormEvent) => {
    e.preventDefault();
    onError("");
    onMessage("");
    const cleanName = channelName.trim();
    if (!cleanName) {
      const m = "Tên kênh không được để trống.";
      onError(m);
      toast.error(m);
      return;
    }
    setSavingInfo(true);
    try {
      await apiFetch(`/api/v1/workspaces/${activeWorkspaceId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: cleanName,
          niche: channelNiche.trim() || "general",
          tg_chat_id: channelTgChatId.trim(),
        }),
      });
      setInfoDirty(false);
      await refreshWorkspaces();
      const msg = `Đã cập nhật thông tin kênh "${cleanName}".`;
      onMessage(msg);
      toast.success(msg);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể cập nhật thông tin kênh";
      onError(m);
      toast.error(m);
    } finally {
      setSavingInfo(false);
    }
  };

  const handlePublishBioPage = async () => {
    onError("");
    onMessage("");
    setPublishingBio(true);
    try {
      const res = await apiFetch<{
        url: string;
        profile?: ChannelProfileData;
      }>(`/api/v1/workspaces/${activeWorkspaceId}/bio-page/publish`, {
        method: "POST",
      });
      if (res.profile) {
        hydrateFromProfile(res.profile);
      } else if (res.url) {
        setBioUrl(res.url);
      }
      const msg = "Đã đăng lại trang bio tĩnh lên Cloudflare R2.";
      onMessage(msg);
      toast.success(msg);
      await reload();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể đăng trang bio";
      onError(m);
      toast.error(m);
    } finally {
      setPublishingBio(false);
    }
  };

  const openBootstrapModal = () => {
    const initialNiche =
      activeWorkspace?.niche && activeWorkspace.niche !== "general"
        ? activeWorkspace.niche
        : "";
    setBootstrapNiche(initialNiche);
    setBootstrapOfferId("");
    setBootstrapDraft(null);
    setTickedIndices({});
    setBootstrapOpen(true);
  };

  const handleGenerateBootstrap = async () => {
    onError("");
    if (!bootstrapNiche.trim()) {
      const m = "Vui lòng nhập ngách nội dung của kênh trước khi tạo bản nháp.";
      onError(m);
      toast.error(m);
      return;
    }
    setBootstrapGenerating(true);
    try {
      const res = await apiFetch<{ draft: ChannelBootstrapDraft }>(
        `/api/v1/workspaces/${activeWorkspaceId}/bootstrap`,
        {
          method: "POST",
          body: JSON.stringify({
            niche: bootstrapNiche.trim(),
            offer_id: bootstrapOfferId ? Number(bootstrapOfferId) : null,
          }),
        }
      );
      const draft = res.draft;
      setBootstrapDraft(draft);
      const initialTicks: Record<number, boolean> = {};
      (draft.watch_items || []).forEach((_, idx) => {
        initialTicks[idx] = true;
      });
      setTickedIndices(initialTicks);
      toast.success("Đã sinh bản nháp khởi tạo kênh. Hãy tick chọn các mục muốn áp dụng.");
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể sinh nháp khởi tạo kênh";
      onError(m);
      toast.error(m);
    } finally {
      setBootstrapGenerating(false);
    }
  };

  const handleApplyBootstrap = async () => {
    if (!bootstrapDraft) return;
    onError("");
    setBootstrapApplying(true);
    try {
      const selected = (bootstrapDraft.watch_items || []).filter(
        (_, idx) => Boolean(tickedIndices[idx])
      );
      const res = await apiFetch<{
        profile: ChannelProfileData;
        watch_items_applied: number;
      }>(`/api/v1/workspaces/${activeWorkspaceId}/bootstrap/apply`, {
        method: "POST",
        body: JSON.stringify({
          draft: bootstrapDraft,
          selected_watch_items: selected,
        }),
      });
      if (res.profile) {
        hydrateFromProfile(res.profile);
      }
      await refreshWorkspaces();
      await reload();
      setBootstrapOpen(false);
      const msgText = `Đã khởi tạo kênh với ${res.watch_items_applied} mục theo dõi xu hướng, ngưỡng Hot và Persona mới.`;
      onMessage(msgText);
      toast.success(msgText);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Không thể áp dụng nháp khởi tạo kênh";
      onError(m);
      toast.error(m);
    } finally {
      setBootstrapApplying(false);
    }
  };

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
            bio_ctas: bioCtas.map((c) => ({
              kind: c.kind,
              label: c.label.trim(),
              url: c.url.trim(),
            })),
            presenter_character_id: presenterCharacterId
              ? Number(presenterCharacterId)
              : null,
            ...(isFullAi ? { papercraft_worlds: papercraftWorlds } : {}),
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
    <>
      <form onSubmit={handleSaveChannelInfo} className="mb-4">
        <Card className="space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <SectionHeading>
              <Radio className="w-4 h-4 text-[var(--c-icon)]" /> Thông tin kênh
            </SectionHeading>
            <Button type="submit" size="sm" disabled={savingInfo}>
              {savingInfo ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang lưu...
                </>
              ) : (
                <>
                  <Save className="w-3.5 h-3.5" /> Lưu thông tin kênh
                </>
              )}
            </Button>
          </div>

          <div className="grid md:grid-cols-3 gap-3.5">
            <div>
              <FieldLabel htmlFor="ch-info-name">Tên kênh *</FieldLabel>
              <TextInput
                id="ch-info-name"
                value={channelName}
                onChange={(e) => {
                  setInfoDirty(true);
                  setChannelName(e.target.value);
                }}
                placeholder="VD: Kênh Chăm Sóc Da"
              />
            </div>
            <div>
              <FieldLabel htmlFor="ch-info-niche">Ngách nội dung</FieldLabel>
              <TextInput
                id="ch-info-niche"
                value={channelNiche}
                onChange={(e) => {
                  setInfoDirty(true);
                  setChannelNiche(e.target.value);
                }}
                placeholder="VD: Gia dụng, Làm đẹp, general..."
              />
            </div>
            <div>
              <FieldLabel htmlFor="ch-info-tg-chat">Telegram Chat ID</FieldLabel>
              <TextInput
                id="ch-info-tg-chat"
                value={channelTgChatId}
                onChange={(e) => {
                  setInfoDirty(true);
                  setChannelTgChatId(e.target.value);
                }}
                placeholder="VD: -1001234567890"
              />
              <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
                ID nhóm chat Telegram gắn với kênh; lệnh /link trong nhóm này thêm video vào đúng kênh
              </p>
            </div>
          </div>
        </Card>
      </form>

      <form onSubmit={handleSave} className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-2.5 text-[13px]">
          <div className="flex flex-wrap items-center gap-2">
            <Radio className="w-4 h-4 text-[var(--c-icon)]" />
            <span className="text-[var(--text-secondary)]">Đang cấu hình kênh:</span>
            <strong className="text-[var(--text-primary)]">
              {activeWorkspace?.name || `Workspace #${activeWorkspaceId}`}
            </strong>
            {activeWorkspace?.niche && activeWorkspace.niche !== "general" && (
              <Badge tone="cluster">Ngách: {activeWorkspace.niche}</Badge>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={openBootstrapModal}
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

          <div className="max-w-md">
            <FieldLabel htmlFor="ch-presenter">Người dẫn AI của kênh (tùy chọn)</FieldLabel>
            <SelectBox
              id="ch-presenter"
              value={presenterCharacterId}
              onChange={(e) => setPresenterCharacterId(e.target.value)}
            >
              <option value="">Không dùng</option>
              {(workspaceCharacters || []).map((ch) => (
                <option key={ch.id} value={String(ch.id)}>
                  {ch.name}
                </option>
              ))}
            </SelectBox>
            <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
              Khi kịch bản có nhịp người dẫn (presenter), Muse sẽ giữ đồng bộ ngoại hình theo ảnh nhân vật này.
            </p>
          </div>

          {isFullAi && (
            <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-3">
              <div>
                <div className="flex items-center gap-1.5 text-[13.5px] font-bold text-[var(--text-primary)]">
                  <Layers className="w-4 h-4 text-[var(--c-icon)]" />
                  <span>Cảnh giấy tự dựng</span>
                </div>
                <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                  AI sẽ tự xếp tối đa 2 cảnh giấy mỗi video, không bao giờ ở cảnh mở đầu.
                </p>
              </div>

              {papercraftStatus && !papercraftStatus.available && papercraftStatus.reason && (
                <div
                  role="alert"
                  className="rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)]"
                >
                  {papercraftStatus.reason}
                </div>
              )}

              <div className="grid md:grid-cols-2 gap-2.5">
                {(papercraftStatus?.worlds || []).map((w) => {
                  const checked = papercraftWorlds.includes(w.id);
                  return (
                    <label
                      key={w.id}
                      className={`flex items-start gap-2.5 rounded-[9px] border p-2.5 cursor-pointer transition-colors ${
                        checked
                          ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                          : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
                      }`}
                    >
                      <input
                        type="checkbox"
                        className="mt-0.5 h-4 w-4 accent-[var(--c-solid)] cursor-pointer"
                        checked={checked}
                        onChange={(e) => {
                          const on = e.target.checked;
                          setPapercraftWorlds((prev) =>
                            on
                              ? prev.includes(w.id)
                                ? prev
                                : [...prev, w.id]
                              : prev.filter((id) => id !== w.id)
                          );
                        }}
                      />
                      <div className="min-w-0">
                        <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                          {w.label}
                        </div>
                        {w.description && (
                          <p className="text-[11.5px] text-[var(--text-secondary)] mt-0.5 leading-snug">
                            {w.description}
                          </p>
                        )}
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-[13.5px] font-bold text-[var(--text-primary)]">
                  Nút trên trang bio (tối đa 3)
                </div>
                <p className="text-[12px] text-[var(--text-muted)]">
                  Gắn tối đa 3 nút Zalo / Telegram / Email ở đầu trang Link-in-Bio, tự gắn UTM đo lượt bấm về kênh.
                </p>
              </div>
              {bioCtas.length < 3 && (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    const used = new Set(bioCtas.map((c) => c.kind));
                    const nextKind =
                      (["zalo", "telegram", "email"] as BioCtaKind[]).find(
                        (k) => !used.has(k)
                      ) || "zalo";
                    setBioCtas((prev) => [
                      ...prev,
                      { kind: nextKind, label: "", url: "" },
                    ]);
                  }}
                >
                  + Thêm nút CTA
                </Button>
              )}
            </div>

            {bioCtas.length > 0 && (
              <div className="space-y-2">
                {bioCtas.map((cta, idx) => (
                  <div
                    key={idx}
                    className="grid md:grid-cols-12 gap-2 items-end rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5"
                  >
                    <div className="md:col-span-3">
                      <FieldLabel>Kênh liên hệ</FieldLabel>
                      <SelectBox
                        value={cta.kind}
                        onChange={(e) => {
                          const k = e.target.value as BioCtaKind;
                          setBioCtas((prev) =>
                            prev.map((item, i) =>
                              i === idx ? { ...item, kind: k } : item
                            )
                          );
                        }}
                      >
                        <option value="zalo">Zalo OA</option>
                        <option value="telegram">Telegram</option>
                        <option value="email">Email / Form</option>
                      </SelectBox>
                    </div>
                    <div className="md:col-span-4">
                      <FieldLabel>Nhãn nút (1–40 ký tự)</FieldLabel>
                      <TextInput
                        maxLength={40}
                        value={cta.label}
                        onChange={(e) => {
                          const v = e.target.value;
                          setBioCtas((prev) =>
                            prev.map((item, i) =>
                              i === idx ? { ...item, label: v } : item
                            )
                          );
                        }}
                        placeholder="VD: Nhận tư vấn qua Zalo"
                      />
                    </div>
                    <div className="md:col-span-4">
                      <FieldLabel>Đường dẫn đích (https://...)</FieldLabel>
                      <TextInput
                        value={cta.url}
                        onChange={(e) => {
                          const v = e.target.value;
                          setBioCtas((prev) =>
                            prev.map((item, i) =>
                              i === idx ? { ...item, url: v } : item
                            )
                          );
                        }}
                        placeholder="https://zalo.me/..."
                      />
                    </div>
                    <div className="md:col-span-1 flex justify-end">
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        onClick={() =>
                          setBioCtas((prev) => prev.filter((_, i) => i !== idx))
                        }
                      >
                        Xóa
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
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

        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <SectionHeading>
              <Globe className="w-4 h-4 text-[var(--c-icon)]" /> Trang Link-in-Bio tĩnh (Cloudflare R2)
            </SectionHeading>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={publishingBio}
              onClick={() => void handlePublishBioPage()}
            >
              {publishingBio ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang đăng lại...
                </>
              ) : (
                <>
                  <RefreshCw className="w-3.5 h-3.5" /> Đăng lại trang bio
                </>
              )}
            </Button>
          </div>

          <p className="text-[12.5px] text-[var(--text-secondary)]">
            Dùng đặt vào phần Tiểu sử (Bio) trên TikTok, Instagram và YouTube Shorts. Khi kênh đã có trang bio, bài đăng quảng bá trên các nền tảng này sẽ tự ghi mã tham chiếu ngắn để người xem mở đúng sản phẩm.
          </p>

          {bioUrl ? (
            <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2.5 text-[12.5px] flex flex-wrap items-center justify-between gap-2">
              <a
                href={bioUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 font-semibold text-[var(--c-icon)] hover:underline truncate max-w-full"
              >
                <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{bioUrl}</span>
              </a>
              {bioPublishedAt && (
                <span className="text-[11.5px] text-[var(--text-muted)] tabular-nums">
                  Cập nhật: {new Date(bioPublishedAt).toLocaleString("vi-VN")}
                </span>
              )}
            </div>
          ) : (
            <div className="text-[12px] text-[var(--text-muted)]">
              Chưa đăng trang bio công khai cho kênh này. Cấu hình Cloudflare R2 rồi bấm <strong>Đăng lại trang bio</strong> để khởi tạo URL cố định.
            </div>
          )}
        </Card>
      </form>

      <ChannelSeriesSection onError={onError} onMessage={onMessage} />

      <ModalDialog
        open={bootstrapOpen}
        onOpenChange={setBootstrapOpen}
        title="Khởi tạo kênh bằng AI"
        description="AI sẽ đề xuất từ khóa/hashtag theo đúng các nguồn xu hướng đang Sẵn sàng (ready), ngưỡng lọc video Hot và Persona mẫu để bạn duyệt chọn trước khi lưu."
      >
        <div className="space-y-4 max-h-[72vh] overflow-y-auto pr-1">
          <div className="grid md:grid-cols-2 gap-3">
            <div>
              <FieldLabel htmlFor="bs-niche">Ngách nội dung của kênh *</FieldLabel>
              <TextInput
                id="bs-niche"
                value={bootstrapNiche}
                onChange={(e) => setBootstrapNiche(e.target.value)}
                placeholder="VD: Chăm sóc da dầu mụn, Đồ gia dụng thông minh..."
              />
            </div>
            <div>
              <FieldLabel htmlFor="bs-offer">Gắn kèm Offer (tùy chọn)</FieldLabel>
              <SelectBox
                id="bs-offer"
                value={bootstrapOfferId}
                onChange={(e) => setBootstrapOfferId(e.target.value)}
              >
                <option value="">Chỉ khởi tạo theo ngách chung</option>
                {(workspaceOffers || []).map((o) => (
                  <option key={o.id} value={String(o.id)}>
                    {o.name} ({o.kind === "affiliate" ? "Affiliate" : "Own"})
                  </option>
                ))}
              </SelectBox>
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              type="button"
              size="sm"
              disabled={bootstrapGenerating || bootstrapApplying}
              onClick={() => void handleGenerateBootstrap()}
            >
              {bootstrapGenerating ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang sinh bản nháp...
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5" />{" "}
                  {bootstrapDraft ? "Sinh lại bản nháp" : "Sinh bản nháp bằng AI"}
                </>
              )}
            </Button>
          </div>

          {bootstrapDraft && (
            <div className="space-y-3.5 border-t border-[var(--border-subtle)] pt-3.5">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-bold text-[var(--text-primary)]">
                    Mục theo dõi xu hướng đề xuất ({bootstrapDraft.watch_items.length})
                  </span>
                  {bootstrapDraft.watch_items.length > 0 && (
                    <button
                      type="button"
                      className="text-[12px] text-[var(--c-icon)] hover:underline cursor-pointer"
                      onClick={() => {
                        const allSelected = bootstrapDraft.watch_items.every(
                          (_, idx) => Boolean(tickedIndices[idx])
                        );
                        const next: Record<number, boolean> = {};
                        bootstrapDraft.watch_items.forEach((_, idx) => {
                          next[idx] = !allSelected;
                        });
                        setTickedIndices(next);
                      }}
                    >
                      Đảo chọn tất cả
                    </button>
                  )}
                </div>

                {bootstrapDraft.watch_items.length === 0 ? (
                  <p className="text-[12px] text-[var(--st-amber-tx)] rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2">
                    Hiện chưa có nguồn xu hướng nào ở trạng thái Sẵn sàng (ready). Bạn vẫn có thể áp dụng Ngách, ngưỡng Hot và Persona ngay bây giờ, sau đó thêm khóa YouTube / Apify ở thẻ Kho Khóa API.
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {bootstrapDraft.watch_items.map((item, idx) => (
                      <label
                        key={`${item.source}-${item.kind}-${item.value}-${idx}`}
                        className="flex items-center gap-2.5 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[12.5px] cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(tickedIndices[idx])}
                          onChange={(e) =>
                            setTickedIndices((prev) => ({
                              ...prev,
                              [idx]: e.target.checked,
                            }))
                          }
                        />
                        <Badge tone="cluster">
                          {item.source} • {item.kind}
                        </Badge>
                        <span className="font-medium text-[var(--text-primary)]">
                          {item.value}
                        </span>
                      </label>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-[12.5px] space-y-1">
                <div className="font-semibold text-[var(--text-primary)]">
                  Ngưỡng lọc video Hot &amp; Persona dự kiến:
                </div>
                <div className="text-[var(--text-secondary)]">
                  Lượt xem tối thiểu:{" "}
                  <strong>
                    {bootstrapDraft.hot_thresholds.min_views.toLocaleString("vi-VN")}
                  </strong>{" "}
                  • Outlier:{" "}
                  <strong>{bootstrapDraft.hot_thresholds.min_outlier_mult}x</strong>
                </div>
                {bootstrapDraft.persona.voice && (
                  <div className="text-[var(--text-secondary)]">
                    Giọng điệu: {bootstrapDraft.persona.voice}
                  </div>
                )}
                {bootstrapDraft.persona.audience && (
                  <div className="text-[var(--text-secondary)]">
                    Khán giả: {bootstrapDraft.persona.audience}
                  </div>
                )}
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <Button
                  type="button"
                  variant="secondary"
                  disabled={bootstrapApplying}
                  onClick={() => setBootstrapOpen(false)}
                >
                  Đóng
                </Button>
                <Button
                  type="button"
                  disabled={bootstrapApplying}
                  onClick={() => void handleApplyBootstrap()}
                >
                  {bootstrapApplying ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang áp dụng...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="w-3.5 h-3.5" /> Áp dụng cho kênh
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </div>
      </ModalDialog>
    </>
  );
}
