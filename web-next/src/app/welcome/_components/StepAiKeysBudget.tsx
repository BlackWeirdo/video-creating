"use client";

import React, { useState } from "react";
import { CheckCircle2, Eye, EyeOff, Loader2, Save } from "lucide-react";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import {
  AnthropicConfigCard,
  ClaudeProviderMode,
} from "@/components/vc/AnthropicConfigCard";

export function StepAiKeysBudget({
  configuredSecrets,
  dailyUsd,
  setDailyUsd,
  apiFallback,
  setApiFallback,
  geminiKey,
  setGeminiKey,
  claudeMode,
  setClaudeMode,
  claudeBaseUrl,
  setClaudeBaseUrl,
  anthropicKey,
  setAnthropicKey,
  anthropicThirdPartyKey,
  setAnthropicThirdPartyKey,
  apifyToken,
  setApifyToken,
  savingKeys,
  savedNotice,
  onSaveNow,
  onBack,
  onNext,
}: {
  configuredSecrets: string[];
  dailyUsd: number;
  setDailyUsd: (v: number) => void;
  apiFallback: string;
  setApiFallback: (v: string) => void;
  geminiKey: string;
  setGeminiKey: (v: string) => void;
  claudeMode: ClaudeProviderMode;
  setClaudeMode: (v: ClaudeProviderMode) => void;
  claudeBaseUrl: string;
  setClaudeBaseUrl: (v: string) => void;
  anthropicKey: string;
  setAnthropicKey: (v: string) => void;
  anthropicThirdPartyKey: string;
  setAnthropicThirdPartyKey: (v: string) => void;
  apifyToken: string;
  setApifyToken: (v: string) => void;
  savingKeys: boolean;
  savedNotice: string;
  onSaveNow: () => Promise<boolean>;
  onBack: () => void;
  onNext: () => Promise<void>;
}) {
  const [showKeys, setShowKeys] = useState(false);

  const hasSecret = (name: string) => configuredSecrets.includes(name);
  const geminiSaved = hasSecret("GEMINI_API_KEY");
  const officialClaudeSaved = hasSecret("ANTHROPIC_API_KEY");
  const thirdPartyClaudeSaved = hasSecret("ANTHROPIC_THIRD_PARTY_API_KEY");
  const apifySaved = hasSecret("APIFY_API_TOKEN");

  const hasUnsavedKeyText = Boolean(
    geminiKey.trim() ||
      anthropicKey.trim() ||
      anthropicThirdPartyKey.trim() ||
      apifyToken.trim()
  );

  return (
    <Card tinted className="space-y-4">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <SectionHeading className="mb-0">
          Mã hóa Khóa API &amp; Hạn mức Chi tiêu Ngày
        </SectionHeading>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          onClick={() => setShowKeys((v) => !v)}
        >
          {showKeys ? (
            <>
              <EyeOff className="w-4 h-4" /> Ẩn khóa
            </>
          ) : (
            <>
              <Eye className="w-4 h-4" /> Hiện khóa
            </>
          )}
        </Button>
      </div>

      <p className="text-[12.5px] text-[var(--text-muted)]">
        Khóa đã lưu trên máy:{" "}
        {configuredSecrets.length > 0 ? (
          <strong className="text-[var(--text-secondary)]">
            {configuredSecrets.join(", ")}
          </strong>
        ) : (
          "Chưa đặt (có thể bỏ qua và dùng mô hình nội bộ trên CPU)."
        )}
      </p>

      <div className="grid md:grid-cols-2 gap-3.5">
        <div>
          <FieldLabel htmlFor="wz-usd">
            Hạn mức chi phí API / ngày (USD)
          </FieldLabel>
          <TextInput
            id="wz-usd"
            type="number"
            step="0.5"
            value={dailyUsd}
            onChange={(e) => setDailyUsd(Number(e.target.value))}
            className="tabular-nums"
          />
        </div>
        <div>
          <FieldLabel htmlFor="wz-fb">Chế độ vượt gói thuê bao</FieldLabel>
          <SelectBox
            id="wz-fb"
            value={apiFallback}
            onChange={(e) => setApiFallback(e.target.value)}
          >
            <option value="ask">
              Hỏi xác nhận trước khi gọi API trả phí
            </option>
            <option value="auto">
              Tự động chuyển sang API khi hết hạn mức
            </option>
            <option value="never">Không bao giờ gọi API ngoài gói</option>
          </SelectBox>
        </div>

        <div>
          <div className="flex items-center justify-between gap-2 mb-1">
            <FieldLabel htmlFor="wz-gem" className="mb-0">
              Khóa Gemini API (tùy chọn)
            </FieldLabel>
            <Badge tone={geminiSaved ? "emerald" : "neutral"}>
              {geminiSaved ? "✓ Đã lưu" : "Chưa đặt"}
            </Badge>
          </div>
          <TextInput
            id="wz-gem"
            type={showKeys ? "text" : "password"}
            value={geminiKey}
            onChange={(e) => setGeminiKey(e.target.value)}
            placeholder={
              geminiSaved
                ? "Đã lưu trên máy — để trống nếu giữ nguyên"
                : "AQ.... hoặc AIzaSy..."
            }
          />
        </div>

        <div>
          <div className="flex items-center justify-between gap-2 mb-1">
            <FieldLabel htmlFor="wz-apf" className="mb-0">
              Mã Apify (quét TikTok / FB / IG, tùy chọn)
            </FieldLabel>
            <Badge tone={apifySaved ? "emerald" : "neutral"}>
              {apifySaved ? "✓ Đã lưu" : "Chưa đặt"}
            </Badge>
          </div>
          <TextInput
            id="wz-apf"
            type={showKeys ? "text" : "password"}
            value={apifyToken}
            onChange={(e) => setApifyToken(e.target.value)}
            placeholder={
              apifySaved
                ? "Đã lưu trên máy — để trống nếu giữ nguyên"
                : "apify_api_..."
            }
          />
        </div>
      </div>

      <AnthropicConfigCard
        compact
        mode={claudeMode}
        onModeChange={setClaudeMode}
        baseUrl={claudeBaseUrl}
        onBaseUrlChange={setClaudeBaseUrl}
        officialKey={anthropicKey}
        onOfficialKeyChange={setAnthropicKey}
        officialConfigured={officialClaudeSaved}
        thirdPartyKey={anthropicThirdPartyKey}
        onThirdPartyKeyChange={setAnthropicThirdPartyKey}
        thirdPartyConfigured={thirdPartyClaudeSaved}
      />

      {savedNotice && (
        <div
          role="status"
          className="rounded-[10px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--st-emerald-tx)] flex items-center gap-2 font-semibold"
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{savedNotice}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <Button type="button" variant="secondary" onClick={onBack}>
          ← Quay lại
        </Button>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="emerald"
            disabled={
              savingKeys || (claudeMode === "third_party" && !claudeBaseUrl.trim())
            }
            onClick={() => void onSaveNow()}
          >
            {savingKeys ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Save className="w-4 h-4" />
            )}
            {savingKeys ? "Đang lưu..." : "Lưu khóa & cấu hình ngay"}
          </Button>
          <Button
            type="button"
            disabled={
              savingKeys || (claudeMode === "third_party" && !claudeBaseUrl.trim())
            }
            onClick={() => void onNext()}
          >
            {hasUnsavedKeyText
              ? "Lưu & Tiếp tục: Giọng đọc →"
              : "Tiếp tục: Giọng đọc →"}
          </Button>
        </div>
      </div>
    </Card>
  );
}
