"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  EyeOff,
  HelpCircle,
  KeyRound,
  Loader2,
  Pencil,
  Plus,
  Save,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import {
  AiRoutesResponse,
  PooledKeyRow,
  SecretMeta,
  WakeProviderResponse,
} from "@/app/settings/types";
import {
  SECRET_GROUPS,
  SecretGroupId,
  getSecretGuide,
} from "@/app/settings/secret-guides";
import {
  AnthropicConfigCard,
  ClaudeProviderMode,
} from "@/components/vc/AnthropicConfigCard";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import { EmptyState } from "@/components/vc/StatCard";

const RECOMMENDED_WRITER_ROUTES = ["claude_cli", "claude_api", "gemini_api"];

export function WriterSubscriptionHint({
  writerRoutes,
  onReload,
  onMessage,
  onError,
}: {
  writerRoutes: string[];
  onReload: () => Promise<void>;
  onMessage: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [applying, setApplying] = useState(false);

  if (writerRoutes[0] === "claude_cli") {
    return null;
  }

  const applyClaudeSubscription = async () => {
    setApplying(true);
    onError?.("");
    try {
      await apiFetch("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          ai: {
            routes: {
              writer: RECOMMENDED_WRITER_ROUTES,
            },
          },
        }),
      });
      const m =
        "Đã chuyển vai viết kịch bản (writer) sang ưu tiên thuê bao Claude CLI (claude_cli → claude_api → gemini_api).";
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const errMsg =
        e2 instanceof Error
          ? e2.message
          : "Không thể cập nhật thứ tự nhà cung cấp cho vai viết kịch bản";
      onError?.(errMsg);
      toast.error(errMsg);
    } finally {
      setApplying(false);
    }
  };

  return (
    <div
      role="region"
      aria-label="Gợi ý tối ưu chi phí viết kịch bản"
      className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 flex flex-wrap items-center justify-between gap-3"
    >
      <div className="space-y-0.5 min-w-0 flex-1">
        <div className="flex items-center gap-2 text-[13.5px] font-bold text-[var(--st-amber-tx)]">
          <Sparkles className="w-4 h-4 shrink-0" />
          <span>Dùng thuê bao Claude cho viết kịch bản</span>
        </div>
        <p className="text-[12.5px] text-[var(--text-secondary)]">
          Vai <code>writer</code> hiện đang đặt{" "}
          <code>{writerRoutes.join(" → ") || "chưa cấu hình"}</code>. Chuyển sang{" "}
          <code>claude_cli → claude_api → gemini_api</code> để ưu tiên gói thuê
          bao Claude không tốn phí theo lượt, chỉ rơi về API khi CLI nghỉ hạn
          mức.
        </p>
      </div>
      <Button
        type="button"
        size="sm"
        disabled={applying}
        onClick={() => void applyClaudeSubscription()}
      >
        {applying ? (
          <>
            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang áp dụng...
          </>
        ) : (
          "Áp dụng"
        )}
      </Button>
    </div>
  );
}

function formatRestingUntilLocal(untilSec: number): string {
  const dt = new Date(untilSec * 1000);
  const pad2 = (n: number) => String(n).padStart(2, "0");
  return `${pad2(dt.getHours())}:${pad2(dt.getMinutes())} ${pad2(dt.getDate())}/${pad2(dt.getMonth() + 1)}`;
}

function truncateProviderError(
  lastError: string | null | undefined,
  maxChars = 160
): string {
  const cleaned = (lastError ?? "").replace(/\s+/g, " ").trim();
  const chars = Array.from(cleaned);
  if (chars.length <= maxChars) {
    return cleaned;
  }
  return `${chars.slice(0, maxChars - 1).join("").trimEnd()}…`;
}

export function RestingProvidersNotice({
  onMessage,
  onError,
}: {
  onMessage?: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [wakingName, setWakingName] = useState<string | null>(null);
  const { data, reload } = useApiQuery(
    (signal) => apiFetch<AiRoutesResponse>("/api/v1/ai/routes", { signal }),
    [],
    {
      fallbackError: "Không thể tải trạng thái các nhà cung cấp AI",
    }
  );

  const nowSec = Date.now() / 1000;
  const restingProviders = (data?.provider_states ?? []).filter((item) => {
    if (
      item.resting_until === null ||
      item.resting_until === undefined ||
      item.resting_until === ""
    ) {
      return false;
    }
    const until = Number(item.resting_until);
    return Number.isFinite(until) && until > nowSec;
  });

  if (restingProviders.length === 0) {
    return null;
  }

  const wakeProvider = async (providerName: string) => {
    setWakingName(providerName);
    onError?.("");
    try {
      const res = await apiFetch<WakeProviderResponse>(
        `/api/v1/ai/providers/${encodeURIComponent(providerName)}/wake`,
        { method: "POST" }
      );
      const requeued = res?.requeued_jobs ?? 0;
      const m =
        requeued > 0
          ? `Đã kích hoạt lại ${providerName} và đưa ${requeued} tác vụ chờ hạn mức về hàng đợi.`
          : `Đã kích hoạt lại ${providerName}.`;
      onMessage?.(m);
      toast.success(m);
      await reload();
    } catch (err) {
      const errMsg =
        err instanceof Error
          ? err.message
          : `Không thể kích hoạt lại nhà cung cấp ${providerName}`;
      onError?.(errMsg);
      toast.error(errMsg);
    } finally {
      setWakingName(null);
    }
  };

  return (
    <div
      role="region"
      aria-label="Nhà cung cấp AI đang tạm nghỉ"
      className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 space-y-2.5"
    >
      <div className="flex flex-wrap items-center gap-2 text-[13.5px] font-bold text-[var(--st-amber-tx)]">
        <AlertTriangle className="w-4 h-4 shrink-0" />
        <span>Nhà cung cấp AI đang tạm nghỉ</span>
        <Badge tone="amber" className="text-[11px] tabular-nums">
          {restingProviders.length}
        </Badge>
      </div>

      <div className="space-y-2">
        {restingProviders.map((prov) => {
          const untilText = formatRestingUntilLocal(Number(prov.resting_until));
          const errText = truncateProviderError(prov.last_error, 160);
          const summaryLine = errText
            ? `${prov.name} đang tạm nghỉ đến ${untilText}: ${errText}`
            : `${prov.name} đang tạm nghỉ đến ${untilText}`;
          const isWaking = wakingName === prov.name;
          return (
            <div
              key={prov.name}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--bg-card)] px-3 py-2"
            >
              <p className="text-[12.5px] text-[var(--text-primary)] min-w-0 flex-1 break-words">
                {summaryLine}
              </p>
              <Button
                type="button"
                size="sm"
                disabled={wakingName !== null}
                onClick={() => void wakeProvider(prov.name)}
              >
                {isWaking ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang mở lại...
                  </>
                ) : (
                  "Dùng lại ngay"
                )}
              </Button>
            </div>
          );
        })}
      </div>

      <p className="text-[12px] text-[var(--text-secondary)]">
        Chỉ bấm khi lỗi phía nhà cung cấp đã được xử lý; nếu vẫn lỗi, provider sẽ
        tạm nghỉ lại 2 giờ.
      </p>
    </div>
  );
}

export function AiKeysPoolTab({
  secrets,
  poolKeys,
  writerRoutes = RECOMMENDED_WRITER_ROUTES,
  settingsLoaded = true,
  claudeMode,
  setClaudeMode,
  claudeBaseUrl,
  setClaudeBaseUrl,
  claudeWriterModel,
  setClaudeWriterModel,
  claudeCheckerModel,
  setClaudeCheckerModel,
  r2Bucket = "",
  setR2Bucket,
  r2PublicBase = "",
  setR2PublicBase,
  onReload,
  onMessage,
  onError,
}: {
  secrets: SecretMeta[];
  poolKeys: PooledKeyRow[];
  writerRoutes?: string[];
  settingsLoaded?: boolean;
  claudeMode: ClaudeProviderMode;
  setClaudeMode: (v: ClaudeProviderMode) => void;
  claudeBaseUrl: string;
  setClaudeBaseUrl: (v: string) => void;
  claudeWriterModel: string;
  setClaudeWriterModel: (v: string) => void;
  claudeCheckerModel: string;
  setClaudeCheckerModel: (v: string) => void;
  r2Bucket?: string;
  setR2Bucket?: (v: string) => void;
  r2PublicBase?: string;
  setR2PublicBase?: (v: string) => void;
  onReload: () => Promise<void>;
  onMessage: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [secretInputs, setSecretInputs] = useState<Record<string, string>>({});
  const [editingKeys, setEditingKeys] = useState<Record<string, boolean>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [openGuides, setOpenGuides] = useState<Record<string, boolean>>({});
  const [expandAllGuides, setExpandAllGuides] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [secretsSavedNotice, setSecretsSavedNotice] = useState("");
  const [savingSecrets, setSavingSecrets] = useState(false);

  const [claudeOfficialKey, setClaudeOfficialKey] = useState("");
  const [claudeThirdPartyKey, setClaudeThirdPartyKey] = useState("");
  const [savingClaude, setSavingClaude] = useState(false);
  const [claudeSavedNotice, setClaudeSavedNotice] = useState("");
  const [savingR2, setSavingR2] = useState(false);
  const [r2SavedNotice, setR2SavedNotice] = useState("");

  const [poolProvider, setPoolProvider] = useState("gemini");
  const [poolLabel, setPoolLabel] = useState("");
  const [poolSecret, setPoolSecret] = useState("");
  const [showPoolSecret, setShowPoolSecret] = useState(false);

  const officialConfigured = Boolean(
    secrets.find((s) => s.name === "ANTHROPIC_API_KEY")?.configured
  );
  const thirdPartyConfigured = Boolean(
    secrets.find((s) => s.name === "ANTHROPIC_THIRD_PARTY_API_KEY")?.configured
  );
  const r2SecretsConfiguredCount = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"].filter(
    (name) => secrets.find((s) => s.name === name)?.configured
  ).length;
  const r2TotalConfiguredCount =
    r2SecretsConfiguredCount +
    (r2Bucket.trim() ? 1 : 0) +
    (r2PublicBase.trim() ? 1 : 0);

  const saveR2Config = async () => {
    const cleanBucket = r2Bucket.trim();
    const cleanBase = r2PublicBase.trim().replace(/\/+$/, "");
    if ((cleanBucket && !cleanBase) || (!cleanBucket && cleanBase)) {
      toast.info("Hãy nhập cả Tên Bucket R2 và URL công khai R2.");
      return;
    }
    setSavingR2(true);
    setR2SavedNotice("");
    onError?.("");
    try {
      await apiFetch("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          r2: {
            bucket: cleanBucket,
            public_base: cleanBase,
          },
        }),
      });
      setR2Bucket?.(cleanBucket);
      setR2PublicBase?.(cleanBase);
      const m = cleanBucket
        ? `Đã lưu cấu hình Bucket R2 (${cleanBucket}).`
        : "Đã xóa cấu hình Bucket R2.";
      setR2SavedNotice(m);
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg =
        e2 instanceof Error ? e2.message : "Không thể lưu cấu hình Bucket R2";
      onError?.(msg);
      toast.error(msg);
    } finally {
      setSavingR2(false);
    }
  };

  const saveClaudeConfig = async () => {
    setSavingClaude(true);
    setClaudeSavedNotice("");
    onError?.("");
    try {
      await apiFetch("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          ai: {
            claude_provider_mode: claudeMode,
            claude_base_url: claudeBaseUrl.trim(),
            claude_writer_model: claudeWriterModel.trim() || "claude-opus-5-5",
            claude_checker_model: claudeCheckerModel.trim() || "claude-haiku-5-5",
          },
        }),
      });

      const toSave: Record<string, string> = {};
      if (claudeOfficialKey.trim()) {
        toSave.ANTHROPIC_API_KEY = claudeOfficialKey.trim();
      }
      if (claudeThirdPartyKey.trim()) {
        toSave.ANTHROPIC_THIRD_PARTY_API_KEY = claudeThirdPartyKey.trim();
      }
      if (Object.keys(toSave).length > 0) {
        await apiFetch("/api/v1/secrets", {
          method: "PUT",
          body: JSON.stringify({ secrets: toSave }),
        });
      }

      setClaudeOfficialKey("");
      setClaudeThirdPartyKey("");
      const modeDesc =
        claudeMode === "official"
          ? "Anthropic chính hãng (https://api.anthropic.com)"
          : `Bên thứ 3 (${claudeBaseUrl.trim()})`;
      const m = `Đã lưu cấu hình Claude: ${modeDesc}${Object.keys(toSave).length > 0 ? " và mã hóa khóa API mới" : ""}.`;
      setClaudeSavedNotice(m);
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg =
        e2 instanceof Error ? e2.message : "Không thể lưu cấu hình Anthropic";
      onError?.(msg);
      toast.error(msg);
    } finally {
      setSavingClaude(false);
    }
  };

  const pendingSecretCount = useMemo(
    () => Object.values(secretInputs).filter((v) => v.trim().length > 0).length,
    [secretInputs]
  );

  const saveSecrets = async (e: React.FormEvent) => {
    e.preventDefault();
    onError?.("");
    setSecretsSavedNotice("");
    const nonEmpty: Record<string, string> = {};
    for (const [k, v] of Object.entries(secretInputs)) {
      if (v.trim()) nonEmpty[k] = v.trim();
    }
    if (Object.keys(nonEmpty).length === 0) {
      toast.info("Hãy nhập ít nhất một khóa API mới trước khi lưu.");
      return;
    }
    setSavingSecrets(true);
    try {
      await apiFetch("/api/v1/secrets", {
        method: "PUT",
        body: JSON.stringify({ secrets: nonEmpty }),
      });
      setSecretInputs({});
      setEditingKeys({});
      const m = `Đã mã hóa và lưu thành công: ${Object.keys(nonEmpty).join(", ")}.`;
      setSecretsSavedNotice(m);
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg = e2 instanceof Error ? e2.message : "Không thể lưu khóa API";
      onError?.(msg);
      toast.error(msg);
    } finally {
      setSavingSecrets(false);
    }
  };

  const saveSingleSecret = async (keyName: string) => {
    const val = (secretInputs[keyName] || "").trim();
    if (!val) {
      toast.info("Hãy dán khóa API mới vào ô trước khi bấm Lưu.");
      return;
    }
    onError?.("");
    setSecretsSavedNotice("");
    setBusyKey(keyName);
    try {
      await apiFetch("/api/v1/secrets", {
        method: "PUT",
        body: JSON.stringify({ secrets: { [keyName]: val } }),
      });
      setSecretInputs((prev) => {
        const next = { ...prev };
        delete next[keyName];
        return next;
      });
      setEditingKeys((prev) => ({ ...prev, [keyName]: false }));
      const m = `Đã cập nhật và mã hóa khóa ${keyName} thành công!`;
      setSecretsSavedNotice(m);
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg = e2 instanceof Error ? e2.message : `Không thể lưu ${keyName}`;
      onError?.(msg);
      toast.error(msg);
    } finally {
      setBusyKey(null);
    }
  };

  const deleteSingleSecret = async (keyName: string) => {
    onError?.("");
    setSecretsSavedNotice("");
    setBusyKey(keyName);
    try {
      await apiFetch("/api/v1/secrets", {
        method: "PUT",
        body: JSON.stringify({ delete_keys: [keyName] }),
      });
      setSecretInputs((prev) => {
        const next = { ...prev };
        delete next[keyName];
        return next;
      });
      setEditingKeys((prev) => ({ ...prev, [keyName]: false }));
      const m = `Đã xóa khóa cũ của ${keyName}. Bạn có thể dán khóa mới ngay.`;
      setSecretsSavedNotice(m);
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const msg = e2 instanceof Error ? e2.message : `Không thể xóa ${keyName}`;
      onError?.(msg);
      toast.error(msg);
    } finally {
      setBusyKey(null);
    }
  };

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

  // Show Anthropic keys in the dedicated card above so the user always sees mode + URL + key together
  const otherSecrets = useMemo(
    () =>
      secrets.filter(
        (s) =>
          s.name !== "ANTHROPIC_API_KEY" &&
          s.name !== "ANTHROPIC_THIRD_PARTY_API_KEY"
      ),
    [secrets]
  );

  const groupedSecrets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const byGroup: Record<SecretGroupId, SecretMeta[]> = {
      trends: [],
      ai: [],
      publishing: [],
      muse: [],
      ops: [],
    };
    for (const item of otherSecrets) {
      const guide = getSecretGuide(item.name, item.label);
      if (q) {
        const hay =
          `${item.name} ${item.label} ${guide.title} ${guide.purpose} ${guide.steps.join(" ")}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }
      byGroup[guide.group].push(item);
    }
    return SECRET_GROUPS.map((g) => ({
      ...g,
      items: byGroup[g.id],
    })).filter((g) => g.items.length > 0);
  }, [otherSecrets, searchQuery]);

  const toggleAllGuides = () => {
    const next = !expandAllGuides;
    setExpandAllGuides(next);
    const map: Record<string, boolean> = {};
    for (const s of otherSecrets) {
      map[s.name] = next;
    }
    setOpenGuides(map);
  };

  return (
    <div className="space-y-4">
      {settingsLoaded && (
        <WriterSubscriptionHint
          writerRoutes={writerRoutes}
          onReload={onReload}
          onMessage={onMessage}
          onError={onError}
        />
      )}

      <RestingProvidersNotice onMessage={onMessage} onError={onError} />

      <AnthropicConfigCard
        mode={claudeMode}
        onModeChange={setClaudeMode}
        baseUrl={claudeBaseUrl}
        onBaseUrlChange={setClaudeBaseUrl}
        officialKey={claudeOfficialKey}
        onOfficialKeyChange={setClaudeOfficialKey}
        officialConfigured={officialConfigured}
        thirdPartyKey={claudeThirdPartyKey}
        onThirdPartyKeyChange={setClaudeThirdPartyKey}
        thirdPartyConfigured={thirdPartyConfigured}
        writerModel={claudeWriterModel}
        onWriterModelChange={setClaudeWriterModel}
        checkerModel={claudeCheckerModel}
        onCheckerModelChange={setClaudeCheckerModel}
        showModels
        showSaveButton
        saving={savingClaude}
        onSave={saveClaudeConfig}
        savedNotice={claudeSavedNotice}
      />

      <Card tinted>
        <form onSubmit={saveSecrets} className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <SectionHeading className="mb-0">
                <KeyRound className="w-4 h-4 text-[var(--c-icon)]" /> Kho Khóa
                API Khác &amp; Hướng Dẫn Lấy Khóa (Mã hóa Windows DPAPI)
              </SectionHeading>
              <p className="text-[12.5px] text-[var(--text-muted)]">
                Bạn <strong>không cần nhập tất cả</strong> — chỉ cần cài những
                nhóm tính năng mình sử dụng. Bấm{" "}
                <strong>&ldquo;Cách lấy khóa&rdquo;</strong> ở từng ô để xem
                hướng dẫn từng bước và mở thẳng trang đăng ký.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-56">
                <Search className="w-3.5 h-3.5 text-[var(--text-muted)] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <TextInput
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Tìm khóa hoặc nền tảng..."
                  className="pl-8 min-h-[34px] py-1 text-[12.5px]"
                />
              </div>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={toggleAllGuides}
              >
                <BookOpen className="w-3.5 h-3.5" />
                {expandAllGuides ? "Thu gọn hướng dẫn" : "Mở tất cả hướng dẫn"}
              </Button>
            </div>
          </div>

          <div className="space-y-5">
            {groupedSecrets.length === 0 ? (
              <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-5 text-center text-[13px] text-[var(--text-muted)]">
                Không tìm thấy khóa API nào khớp với &ldquo;{searchQuery}&rdquo;.
              </div>
            ) : (
              groupedSecrets.map((group) => {
                const configuredInGroup = group.items.filter(
                  (i) => i.configured
                ).length;
                return (
                  <div
                    key={group.id}
                    className="space-y-3 rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-card)]/70 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-[13.5px] font-bold text-[var(--text-primary)]">
                            {group.title}
                          </h3>
                          <Badge tone={group.badgeTone} className="text-[11px]">
                            {group.badgeText}
                          </Badge>
                          <Badge
                            tone={configuredInGroup > 0 ? "emerald" : "neutral"}
                            className="text-[11px] tabular-nums"
                          >
                            {configuredInGroup}/{group.items.length} đã cấu hình
                          </Badge>
                        </div>
                        <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                          {group.subtitle}
                        </p>
                      </div>
                    </div>

                    <div className="grid md:grid-cols-2 gap-3.5">
                      {group.items.map((item) => {
                        const isVis = Boolean(revealed[item.name]);
                        const guide = getSecretGuide(item.name, item.label);
                        const guideOpen = Boolean(openGuides[item.name]);
                        const draftVal = secretInputs[item.name] || "";
                        const isEditing =
                          !item.configured ||
                          Boolean(editingKeys[item.name]) ||
                          draftVal.length > 0;
                        const isBusy = busyKey === item.name;
                        return (
                          <div
                            key={item.name}
                            className={`rounded-[10px] border p-3 space-y-2 flex flex-col justify-between ${
                              item.warning
                                ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]"
                                : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]/65"
                            }`}
                          >
                            <div className="space-y-2">
                              <div className="flex items-start justify-between gap-2">
                                <div className="min-w-0">
                                  <FieldLabel
                                    htmlFor={`sec-${item.name}`}
                                    className="mb-0 text-[13px] font-bold text-[var(--text-primary)]"
                                  >
                                    {guide.title}
                                  </FieldLabel>
                                  <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
                                    <code className="text-[11px] px-1.5 py-0.5 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)] text-[var(--text-muted)]">
                                      {item.name}
                                    </code>
                                    <Badge
                                      tone={guide.costTone}
                                      className="text-[10.5px] px-2 py-0"
                                    >
                                      {guide.costLabel}
                                    </Badge>
                                  </div>
                                </div>
                                <Badge
                                  tone={
                                    item.warning
                                      ? "rose"
                                      : item.configured
                                        ? "emerald"
                                        : "neutral"
                                  }
                                >
                                  {item.warning
                                    ? "⚠ Sai loại khóa"
                                    : item.configured
                                      ? "✓ Đã cấu hình"
                                      : "Chưa đặt"}
                                </Badge>
                              </div>

                              <p className="text-[12px] text-[var(--text-secondary)] leading-relaxed">
                                {guide.purpose}
                              </p>

                              {item.warning && (
                                <div className="rounded-[8px] border border-[var(--st-rose-bd)] bg-[var(--bg-card)] px-2.5 py-2 text-[11.5px] text-[var(--st-rose-tx)] flex items-start gap-1.5">
                                  <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                                  <span>{item.warning}</span>
                                </div>
                              )}

                              {item.configured && !isEditing ? (
                                <div className="flex flex-wrap items-center justify-between gap-2 rounded-[9px] border border-[var(--border-strong)] bg-[var(--bg-card)] px-3 py-2">
                                  <div className="text-[12px] text-[var(--text-secondary)] min-w-0">
                                    <span>Đang lưu: </span>
                                    <code className="font-mono font-semibold text-[var(--text-primary)]">
                                      {item.masked_hint || "••••••••"}
                                    </code>
                                  </div>
                                  <div className="flex items-center gap-1.5 shrink-0">
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="secondary"
                                      disabled={isBusy}
                                      onClick={() => {
                                        setEditingKeys((prev) => ({
                                          ...prev,
                                          [item.name]: true,
                                        }));
                                        setTimeout(() => {
                                          document
                                            .getElementById(`sec-${item.name}`)
                                            ?.focus();
                                        }, 20);
                                      }}
                                    >
                                      <Pencil className="w-3.5 h-3.5" /> Thay khóa mới
                                    </Button>
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="danger"
                                      disabled={isBusy}
                                      title={`Xóa khóa ${item.name} đang lưu`}
                                      onClick={() => void deleteSingleSecret(item.name)}
                                    >
                                      <Trash2 className="w-3.5 h-3.5" /> Xóa
                                    </Button>
                                  </div>
                                </div>
                              ) : (
                                <div className="space-y-1.5">
                                  <div className="flex items-center gap-1.5">
                                    <div className="relative flex-1 min-w-0">
                                      <TextInput
                                        id={`sec-${item.name}`}
                                        type={isVis ? "text" : "password"}
                                        placeholder={
                                          item.configured
                                            ? `Dán khóa mới (VD: ${guide.formatExample || "AIzaSy..."}) để thay thế khóa cũ...`
                                            : guide.formatExample
                                              ? `VD: ${guide.formatExample}`
                                              : item.label
                                        }
                                        value={draftVal}
                                        onChange={(e) =>
                                          setSecretInputs((prev) => ({
                                            ...prev,
                                            [item.name]: e.target.value,
                                          }))
                                        }
                                        className="pr-9"
                                      />
                                      <button
                                        type="button"
                                        onClick={() =>
                                          setRevealed((prev) => ({
                                            ...prev,
                                            [item.name]: !prev[item.name],
                                          }))
                                        }
                                        aria-label={
                                          isVis
                                            ? `Ẩn ${item.name}`
                                            : `Hiện ${item.name}`
                                        }
                                        className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                                      >
                                        {isVis ? (
                                          <EyeOff className="w-4 h-4" />
                                        ) : (
                                          <Eye className="w-4 h-4" />
                                        )}
                                      </button>
                                    </div>
                                    {draftVal.trim().length > 0 && (
                                      <Button
                                        type="button"
                                        size="sm"
                                        disabled={isBusy}
                                        onClick={() => void saveSingleSecret(item.name)}
                                      >
                                        <Save className="w-3.5 h-3.5" />
                                        {isBusy ? "Đang lưu..." : "Lưu ngay"}
                                      </Button>
                                    )}
                                    {item.configured && (
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="secondary"
                                        disabled={isBusy}
                                        onClick={() => {
                                          setSecretInputs((prev) => {
                                            const next = { ...prev };
                                            delete next[item.name];
                                            return next;
                                          });
                                          setEditingKeys((prev) => ({
                                            ...prev,
                                            [item.name]: false,
                                          }));
                                        }}
                                      >
                                        <X className="w-3.5 h-3.5" /> Hủy
                                      </Button>
                                    )}
                                  </div>
                                  {item.configured && item.masked_hint && (
                                    <p className="text-[11px] text-[var(--text-muted)]">
                                      Khóa cũ đang lưu: <code>{item.masked_hint}</code> — dán khóa mới rồi bấm <strong>Lưu ngay</strong> để ghi đè.
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>

                            <div className="space-y-2 pt-0.5">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setOpenGuides((prev) => ({
                                      ...prev,
                                      [item.name]: !prev[item.name],
                                    }))
                                  }
                                  aria-expanded={guideOpen}
                                  className="inline-flex items-center gap-1 text-[12px] font-semibold text-[var(--c-tx)] hover:underline cursor-pointer"
                                >
                                  <HelpCircle className="w-3.5 h-3.5" />
                                  <span>Cách lấy khóa</span>
                                  {guideOpen ? (
                                    <ChevronUp className="w-3.5 h-3.5" />
                                  ) : (
                                    <ChevronDown className="w-3.5 h-3.5" />
                                  )}
                                </button>

                                {guide.portalUrl && (
                                  <a
                                    href={guide.portalUrl}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[var(--text-secondary)] hover:text-[var(--c-tx)] hover:underline"
                                  >
                                    <span>
                                      {guide.portalLabel || "Mở trang lấy khóa"}
                                    </span>
                                    <ExternalLink className="w-3 h-3" />
                                  </a>
                                )}
                              </div>

                              {guideOpen && (
                                <ol className="list-decimal pl-5 space-y-1 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-[12px] text-[var(--text-secondary)]">
                                  {guide.steps.map((st, idx) => (
                                    <li key={idx} className="leading-relaxed">
                                      {st}
                                    </li>
                                  ))}
                                </ol>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {group.id === "publishing" && (
                      <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/65 p-3.5 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-0.5">
                            <div className="text-[13px] font-bold text-[var(--text-primary)]">
                              Thông số Bucket Cloudflare R2 (đi kèm 3 khóa R2 ở trên)
                            </div>
                            <p className="text-[12px] text-[var(--text-secondary)]">
                              R2 cần đủ cả 3 khóa bí mật ở trên + tên Bucket và URL công khai dưới đây để lưu video tạm và đăng trang Link-in-Bio.
                            </p>
                          </div>
                          <Badge
                            tone={
                              r2TotalConfiguredCount === 5
                                ? "emerald"
                                : r2TotalConfiguredCount > 0
                                  ? "amber"
                                  : "neutral"
                            }
                            className="tabular-nums shrink-0"
                          >
                            {r2TotalConfiguredCount === 5
                              ? "✓ Đủ 5/5 thông số R2"
                              : `${r2TotalConfiguredCount}/5 thông số R2`}
                          </Badge>
                        </div>

                        <div className="grid md:grid-cols-2 gap-3">
                          <div>
                            <FieldLabel htmlFor="r2-bucket">
                              Tên Bucket R2 (<code>r2.bucket</code>)
                            </FieldLabel>
                            <TextInput
                              id="r2-bucket"
                              value={r2Bucket}
                              onChange={(e) => setR2Bucket?.(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  void saveR2Config();
                                }
                              }}
                              placeholder="VD: videocreator-media"
                              disabled={!settingsLoaded || savingR2}
                            />
                          </div>
                          <div>
                            <FieldLabel htmlFor="r2-public-base">
                              URL công khai Bucket (<code>r2.public_base</code>)
                            </FieldLabel>
                            <TextInput
                              id="r2-public-base"
                              value={r2PublicBase}
                              onChange={(e) => setR2PublicBase?.(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  void saveR2Config();
                                }
                              }}
                              placeholder="VD: https://pub-xxxxxxxxxxxxxxxx.r2.dev"
                              disabled={!settingsLoaded || savingR2}
                            />
                          </div>
                        </div>

                        <p className="text-[11.5px] text-[var(--text-muted)] leading-relaxed">
                          Trong Cloudflare → <strong>R2 Object Storage</strong> → chọn Bucket bạn đã tạo → tab <strong>Settings</strong> → bật <strong>Public Development URL</strong> (hoặc gắn Custom Domain) rồi dán link <code>https://...</code> vào ô bên phải.
                        </p>

                        {r2SavedNotice && (
                          <div
                            role="status"
                            className="rounded-[8px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-2.5 py-1.5 text-[12px] text-[var(--st-emerald-tx)] flex items-center gap-1.5 font-medium"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                            <span>{r2SavedNotice}</span>
                          </div>
                        )}

                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            disabled={!settingsLoaded || savingR2}
                            onClick={() => void saveR2Config()}
                          >
                            <Save className="w-3.5 h-3.5" />
                            {savingR2 ? "Đang lưu..." : "Lưu Bucket & Public URL"}
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {secretsSavedNotice && (
            <div
              role="status"
              className="rounded-[9px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-3 py-2 text-[12.5px] text-[var(--st-emerald-tx)] flex items-center gap-2 font-medium"
            >
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{secretsSavedNotice}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={savingSecrets}>
              <Save className="w-4 h-4" />{" "}
              {savingSecrets
                ? "Đang lưu..."
                : pendingSecretCount > 0
                  ? `Lưu ${pendingSecretCount} Khóa API Mới`
                  : "Lưu Khóa API Mới"}
            </Button>
            {pendingSecretCount > 0 && (
              <span className="text-[12px] text-[var(--c-tx)] font-medium">
                Đang có {pendingSecretCount} khóa chưa lưu — bấm nút để mã hóa
                xuống máy.
              </span>
            )}
          </div>
        </form>
      </Card>

      <Card className="space-y-3.5">
        <SectionHeading className="tabular-nums">
          <KeyRound className="w-4 h-4 text-[var(--c-icon)]" /> Bể Xoay Vòng
          Nhiều Khóa API ({poolKeys.length})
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
    </div>
  );
}
