"use client";

import React, { useState } from "react";
import { CheckCircle2, Eye, EyeOff, KeyRound, Plus, Save, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { PooledKeyRow, SecretMeta } from "@/app/settings/types";
import {
  AnthropicConfigCard,
  ClaudeProviderMode,
} from "@/components/vc/AnthropicConfigCard";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import { EmptyState } from "@/components/vc/StatCard";

export function AiKeysPoolTab({
  secrets,
  poolKeys,
  claudeMode,
  setClaudeMode,
  claudeBaseUrl,
  setClaudeBaseUrl,
  claudeWriterModel,
  setClaudeWriterModel,
  claudeCheckerModel,
  setClaudeCheckerModel,
  onReload,
  onMessage,
  onError,
}: {
  secrets: SecretMeta[];
  poolKeys: PooledKeyRow[];
  claudeMode: ClaudeProviderMode;
  setClaudeMode: (v: ClaudeProviderMode) => void;
  claudeBaseUrl: string;
  setClaudeBaseUrl: (v: string) => void;
  claudeWriterModel: string;
  setClaudeWriterModel: (v: string) => void;
  claudeCheckerModel: string;
  setClaudeCheckerModel: (v: string) => void;
  onReload: () => Promise<void>;
  onMessage: (m: string) => void;
  onError?: (m: string) => void;
}) {
  const [secretInputs, setSecretInputs] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [secretsSavedNotice, setSecretsSavedNotice] = useState("");
  const [savingSecrets, setSavingSecrets] = useState(false);

  const [claudeOfficialKey, setClaudeOfficialKey] = useState("");
  const [claudeThirdPartyKey, setClaudeThirdPartyKey] = useState("");
  const [savingClaude, setSavingClaude] = useState(false);
  const [claudeSavedNotice, setClaudeSavedNotice] = useState("");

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
  const otherSecrets = secrets.filter(
    (s) =>
      s.name !== "ANTHROPIC_API_KEY" &&
      s.name !== "ANTHROPIC_THIRD_PARTY_API_KEY"
  );

  return (
    <div className="space-y-4">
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
          <SectionHeading>
            <KeyRound className="w-4 h-4 text-[var(--c-icon)]" /> Kho Khóa API
            Khác (Mã hóa Windows DPAPI)
          </SectionHeading>

          <div className="grid md:grid-cols-2 gap-3.5">
            {otherSecrets.map((item) => {
              const isVis = Boolean(revealed[item.name]);
              return (
                <div key={item.name}>
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <FieldLabel htmlFor={`sec-${item.name}`} className="mb-0">
                      {item.name}
                    </FieldLabel>
                    <Badge tone={item.configured ? "emerald" : "neutral"}>
                      {item.configured ? "✓ Đã cấu hình" : "Chưa đặt"}
                    </Badge>
                  </div>
                  <div className="relative">
                    <TextInput
                      id={`sec-${item.name}`}
                      type={isVis ? "text" : "password"}
                      placeholder={
                        item.configured
                          ? `Đã lưu — để trống nếu giữ nguyên (${item.label})`
                          : item.label
                      }
                      value={secretInputs[item.name] || ""}
                      onChange={(e) =>
                        setSecretInputs((prev) => ({
                          ...prev,
                          [item.name]: e.target.value,
                        }))
                      }
                      className="pr-10"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setRevealed((prev) => ({
                          ...prev,
                          [item.name]: !prev[item.name],
                        }))
                      }
                      aria-label={isVis ? `Ẩn ${item.name}` : `Hiện ${item.name}`}
                      className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      {isVis ? (
                        <EyeOff className="w-4 h-4" />
                      ) : (
                        <Eye className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                </div>
              );
            })}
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

          <Button type="submit" disabled={savingSecrets}>
            <Save className="w-4 h-4" />{" "}
            {savingSecrets ? "Đang lưu..." : "Lưu Khóa API Mới"}
          </Button>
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
