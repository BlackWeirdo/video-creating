"use client";

import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { PapercraftStatus } from "@/app/footage/types";
import type { Offer } from "@/app/offers/types";
import { ChannelSeriesSection } from "@/app/settings/ChannelSeriesSection";
import { ChannelBasicInfoCard } from "@/app/settings/_components/ChannelBasicInfoCard";
import { ChannelBootstrapModal } from "@/app/settings/_components/ChannelBootstrapModal";
import { ChannelPersonaAndBioCard } from "@/app/settings/_components/ChannelPersonaAndBioCard";
import { ChannelStageMixCard } from "@/app/settings/_components/ChannelStageMixCard";
import {
  BioCtaItem,
  ChannelBootstrapDraft,
  ChannelProfileData,
  ChannelStage,
  CharacterOption,
  DEFAULT_GOAL_MIX,
  STAGE_LABELS,
  StageGoalMix,
} from "@/app/settings/_components/channel-profile-types";

interface ChannelProfileTabProps {
  onMessage: (msg: string) => void;
  onError: (err: string) => void;
}

export function ChannelProfileTab({ onMessage, onError }: ChannelProfileTabProps) {
  const { activeWorkspaceId, activeWorkspace, refreshWorkspaces } = useWorkspace();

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
      <ChannelBasicInfoCard
        channelName={channelName}
        channelNiche={channelNiche}
        channelTgChatId={channelTgChatId}
        savingInfo={savingInfo}
        onChangeName={(v) => {
          setInfoDirty(true);
          setChannelName(v);
        }}
        onChangeNiche={(v) => {
          setInfoDirty(true);
          setChannelNiche(v);
        }}
        onChangeTgChatId={(v) => {
          setInfoDirty(true);
          setChannelTgChatId(v);
        }}
        onSubmit={handleSaveChannelInfo}
      />

      <form onSubmit={handleSave} className="space-y-4">
        <ChannelStageMixCard
          workspaceName={activeWorkspace?.name || `Workspace #${activeWorkspaceId}`}
          workspaceNiche={activeWorkspace?.niche}
          stage={stage}
          setStage={setStage}
          stageSuggestion={stageSuggestion}
          confirming={confirming}
          onConfirmStage={handleConfirmStage}
          onOpenBootstrap={openBootstrapModal}
          goalMix={goalMix}
          currentStageMix={currentStageMix}
          onGrowthChange={handleCurrentGrowthChange}
          onPromoChange={handleCurrentPromoChange}
          dailyPostCap={dailyPostCap}
          setDailyPostCap={setDailyPostCap}
          growthMinPosts={growthMinPosts}
          setGrowthMinPosts={setGrowthMinPosts}
          monetizeMinPosts={monetizeMinPosts}
          setMonetizeMinPosts={setMonetizeMinPosts}
        />

        <ChannelPersonaAndBioCard
          voice={voice}
          setVoice={setVoice}
          audience={audience}
          setAudience={setAudience}
          visualStyle={visualStyle}
          setVisualStyle={setVisualStyle}
          doLines={doLines}
          setDoLines={setDoLines}
          dontLines={dontLines}
          setDontLines={setDontLines}
          presenterCharacterId={presenterCharacterId}
          setPresenterCharacterId={setPresenterCharacterId}
          workspaceCharacters={workspaceCharacters || []}
          isFullAi={isFullAi}
          papercraftStatus={papercraftStatus}
          papercraftWorlds={papercraftWorlds}
          setPapercraftWorlds={setPapercraftWorlds}
          bioCtas={bioCtas}
          setBioCtas={setBioCtas}
          saving={saving}
          loading={loading}
          bioUrl={bioUrl}
          bioPublishedAt={bioPublishedAt}
          publishingBio={publishingBio}
          onPublishBioPage={handlePublishBioPage}
        />
      </form>

      <ChannelSeriesSection onError={onError} onMessage={onMessage} />

      <ChannelBootstrapModal
        open={bootstrapOpen}
        onOpenChange={setBootstrapOpen}
        bootstrapNiche={bootstrapNiche}
        setBootstrapNiche={setBootstrapNiche}
        bootstrapOfferId={bootstrapOfferId}
        setBootstrapOfferId={setBootstrapOfferId}
        workspaceOffers={workspaceOffers || []}
        bootstrapGenerating={bootstrapGenerating}
        bootstrapApplying={bootstrapApplying}
        bootstrapDraft={bootstrapDraft}
        tickedIndices={tickedIndices}
        setTickedIndices={setTickedIndices}
        onGenerate={handleGenerateBootstrap}
        onApply={handleApplyBootstrap}
      />
    </>
  );
}
