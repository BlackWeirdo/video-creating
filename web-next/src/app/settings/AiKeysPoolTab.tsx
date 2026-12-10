"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { PooledKeyRow, SecretMeta } from "@/app/settings/types";
import {
  RECOMMENDED_WRITER_ROUTES,
  RestingProvidersNotice,
  WriterSubscriptionHint,
} from "@/app/settings/_components/ProviderNotices";
import { KeyPoolRotationCard } from "@/app/settings/_components/KeyPoolRotationCard";
import { SecretsVaultCard } from "@/app/settings/_components/SecretsVaultCard";
import {
  AnthropicConfigCard,
  ClaudeProviderMode,
} from "@/components/vc/AnthropicConfigCard";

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
  const [claudeOfficialKey, setClaudeOfficialKey] = useState("");
  const [claudeThirdPartyKey, setClaudeThirdPartyKey] = useState("");
  const [savingClaude, setSavingClaude] = useState(false);
  const [claudeSavedNotice, setClaudeSavedNotice] = useState("");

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

      <SecretsVaultCard
        secrets={secrets}
        settingsLoaded={settingsLoaded}
        r2Bucket={r2Bucket}
        setR2Bucket={setR2Bucket}
        r2PublicBase={r2PublicBase}
        setR2PublicBase={setR2PublicBase}
        onReload={onReload}
        onMessage={onMessage}
        onError={onError}
      />

      <KeyPoolRotationCard
        poolKeys={poolKeys}
        onReload={onReload}
        onMessage={onMessage}
        onError={onError}
      />
    </div>
  );
}
