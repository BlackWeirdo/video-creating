"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  HelpCircle,
  Loader2,
  PlugZap,
  Save,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextInput } from "@/components/ui/form-controls";
import { cn } from "@/lib/utils";

export type ClaudeProviderMode = "official" | "third_party";

export interface ClaudeProbeResponse {
  ok: boolean;
  mode: string;
  endpoint: string;
  status_code: number;
  message: string;
}

export function AnthropicConfigCard({
  mode,
  onModeChange,
  baseUrl,
  onBaseUrlChange,
  officialKey,
  onOfficialKeyChange,
  officialConfigured,
  thirdPartyKey,
  onThirdPartyKeyChange,
  thirdPartyConfigured,
  writerModel,
  onWriterModelChange,
  checkerModel,
  onCheckerModelChange,
  showModels = false,
  showSaveButton = false,
  saving = false,
  onSave,
  savedNotice,
  compact = false,
}: {
  mode: ClaudeProviderMode;
  onModeChange: (next: ClaudeProviderMode) => void;
  baseUrl: string;
  onBaseUrlChange: (v: string) => void;
  officialKey: string;
  onOfficialKeyChange: (v: string) => void;
  officialConfigured: boolean;
  thirdPartyKey: string;
  onThirdPartyKeyChange: (v: string) => void;
  thirdPartyConfigured: boolean;
  writerModel?: string;
  onWriterModelChange?: (v: string) => void;
  checkerModel?: string;
  onCheckerModelChange?: (v: string) => void;
  showModels?: boolean;
  showSaveButton?: boolean;
  saving?: boolean;
  onSave?: () => void | Promise<void>;
  savedNotice?: string;
  compact?: boolean;
}) {
  const [revealKey, setRevealKey] = useState(false);
  const [showGuide, setShowGuide] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probeRes, setProbeRes] = useState<ClaudeProbeResponse | null>(null);

  const isOfficial = mode === "official";
  const activeKeyVal = isOfficial ? officialKey : thirdPartyKey;
  const activeConfigured = isOfficial
    ? officialConfigured
    : thirdPartyConfigured;

  const canTest = isOfficial
    ? Boolean(officialKey.trim() || officialConfigured)
    : Boolean(baseUrl.trim() && (thirdPartyKey.trim() || thirdPartyConfigured));

  const runProbe = async () => {
    setProbing(true);
    setProbeRes(null);
    try {
      const res = await apiFetch<ClaudeProbeResponse>(
        "/api/v1/ai/check-claude-api",
        {
          method: "POST",
          body: JSON.stringify({
            mode,
            base_url: isOfficial ? "" : baseUrl.trim(),
            api_key: activeKeyVal.trim() || undefined,
            model: checkerModel?.trim() || writerModel?.trim() || undefined,
          }),
        }
      );
      setProbeRes(res);
      if (res.ok) {
        toast.success(res.message);
      } else {
        toast.error(res.message);
      }
    } catch (err) {
      const m =
        err instanceof Error
          ? err.message
          : "Không thể kiểm tra kết nối Claude API";
      setProbeRes({
        ok: false,
        mode,
        endpoint: isOfficial ? "https://api.anthropic.com" : baseUrl,
        status_code: 0,
        message: m,
      });
      toast.error(m);
    } finally {
      setProbing(false);
    }
  };

  const inner = (
    <div className="space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="space-y-0.5">
          {compact ? (
            <div className="text-[13.5px] font-bold text-[var(--text-primary)]">
              Nguồn API Anthropic Claude (Chính hãng / Bên thứ 3)
            </div>
          ) : (
            <SectionHeading className="mb-0">
              <ShieldCheck className="w-4 h-4 text-[var(--c-icon)]" /> Cấu hình
              Anthropic Claude (Chính hãng / Bên thứ 3)
            </SectionHeading>
          )}
          <p className="text-[12px] text-[var(--text-muted)]">
            Khóa chính hãng và khóa bên thứ 3 được mã hóa tách riêng — bạn có thể
            đổi qua lại bất cứ lúc nào mà không bị mất hay gửi nhầm khóa.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={officialConfigured ? "emerald" : "neutral"}>
            Chính hãng: {officialConfigured ? "✓ Đã lưu" : "Chưa đặt"}
          </Badge>
          <Badge tone={thirdPartyConfigured ? "emerald" : "neutral"}>
            Bên thứ 3: {thirdPartyConfigured ? "✓ Đã lưu" : "Chưa đặt"}
          </Badge>
        </div>
      </div>

      {/* 2-way mode switcher */}
      <div
        role="radiogroup"
        aria-label="Chọn nguồn API Anthropic Claude"
        className="grid sm:grid-cols-2 gap-2"
      >
        <button
          type="button"
          role="radio"
          aria-checked={isOfficial}
          onClick={() => {
            onModeChange("official");
            setProbeRes(null);
          }}
          className={cn(
            "flex items-start gap-2.5 rounded-[10px] border p-3 text-left transition-colors cursor-pointer",
            isOfficial
              ? "border-[var(--c-bd)] bg-[var(--c-soft)] text-[var(--text-primary)] shadow-[var(--shadow-sm)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--c-bd)]"
          )}
        >
          <ShieldCheck
            className={cn(
              "w-4 h-4 shrink-0 mt-0.5",
              isOfficial ? "text-[var(--c-icon)]" : "text-[var(--text-muted)]"
            )}
          />
          <div className="min-w-0">
            <div className="text-[13px] font-bold">
              Anthropic chính hãng
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)]">
              Gọi trực tiếp <code>https://api.anthropic.com</code> bằng khóa{" "}
              <code>sk-ant-...</code>
            </div>
          </div>
        </button>

        <button
          type="button"
          role="radio"
          aria-checked={!isOfficial}
          onClick={() => {
            onModeChange("third_party");
            setProbeRes(null);
          }}
          className={cn(
            "flex items-start gap-2.5 rounded-[10px] border p-3 text-left transition-colors cursor-pointer",
            !isOfficial
              ? "border-[var(--c-bd)] bg-[var(--c-soft)] text-[var(--text-primary)] shadow-[var(--shadow-sm)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--c-bd)]"
          )}
        >
          <Globe
            className={cn(
              "w-4 h-4 shrink-0 mt-0.5",
              !isOfficial ? "text-[var(--c-icon)]" : "text-[var(--text-muted)]"
            )}
          />
          <div className="min-w-0">
            <div className="text-[13px] font-bold">
              Bên thứ 3 (Proxy / Reseller)
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)]">
              Dùng Base URL tương thích Anthropic API và khóa riêng từ nhà cung
              cấp thứ 3
            </div>
          </div>
        </button>
      </div>

      {isOfficial ? (
        <div className="grid md:grid-cols-2 gap-3">
          <div>
            <FieldLabel htmlFor="cl-official-ep">Máy chủ đích</FieldLabel>
            <div
              id="cl-official-ep"
              className="flex items-center justify-between gap-2 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[13px] text-[var(--text-secondary)]"
            >
              <span className="font-mono text-[12.5px] truncate">
                https://api.anthropic.com
              </span>
              <Badge tone="emerald" className="text-[11px]">
                Chính chủ
              </Badge>
            </div>
          </div>
          <div>
            <div className="flex items-center justify-between gap-2 mb-1">
              <FieldLabel htmlFor="cl-official-key" className="mb-0">
                Khóa Anthropic chính hãng (ANTHROPIC_API_KEY)
              </FieldLabel>
              <Badge tone={officialConfigured ? "emerald" : "neutral"}>
                {officialConfigured ? "✓ Đã lưu" : "Chưa đặt"}
              </Badge>
            </div>
            <div className="relative">
              <TextInput
                id="cl-official-key"
                type={revealKey ? "text" : "password"}
                value={officialKey}
                onChange={(e) => onOfficialKeyChange(e.target.value)}
                placeholder={
                  officialConfigured
                    ? "Đã lưu trên máy — để trống nếu giữ nguyên"
                    : "sk-ant-api03-..."
                }
                className="pr-10"
              />
              <button
                type="button"
                onClick={() => setRevealKey((v) => !v)}
                aria-label={revealKey ? "Ẩn khóa Claude" : "Hiện khóa Claude"}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                {revealKey ? (
                  <EyeOff className="w-4 h-4" />
                ) : (
                  <Eye className="w-4 h-4" />
                )}
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-3">
          <div>
            <FieldLabel htmlFor="cl-3p-url">
              Base URL bên thứ 3 (bắt buộc, https://...) *
            </FieldLabel>
            <TextInput
              id="cl-3p-url"
              type="url"
              value={baseUrl}
              onChange={(e) => onBaseUrlChange(e.target.value)}
              placeholder="https://api.ten-nha-cung-cap.com/v1"
            />
          </div>
          <div>
            <div className="flex items-center justify-between gap-2 mb-1">
              <FieldLabel htmlFor="cl-3p-key" className="mb-0">
                Khóa API bên thứ 3 (ANTHROPIC_THIRD_PARTY_API_KEY)
              </FieldLabel>
              <Badge tone={thirdPartyConfigured ? "emerald" : "neutral"}>
                {thirdPartyConfigured ? "✓ Đã lưu" : "Chưa đặt"}
              </Badge>
            </div>
            <div className="relative">
              <TextInput
                id="cl-3p-key"
                type={revealKey ? "text" : "password"}
                value={thirdPartyKey}
                onChange={(e) => onThirdPartyKeyChange(e.target.value)}
                placeholder={
                  thirdPartyConfigured
                    ? "Đã lưu trên máy — để trống nếu giữ nguyên"
                    : "Dán khóa API của bên thứ 3..."
                }
                className="pr-10"
              />
              <button
                type="button"
                onClick={() => setRevealKey((v) => !v)}
                aria-label={
                  revealKey ? "Ẩn khóa bên thứ 3" : "Hiện khóa bên thứ 3"
                }
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                {revealKey ? (
                  <EyeOff className="w-4 h-4" />
                ) : (
                  <Eye className="w-4 h-4" />
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {showModels &&
        onWriterModelChange &&
        onCheckerModelChange && (
          <div className="grid md:grid-cols-2 gap-3">
            <div>
              <FieldLabel htmlFor="cl-writer-model">
                Model viết kịch bản (Writer)
              </FieldLabel>
              <TextInput
                id="cl-writer-model"
                value={writerModel || ""}
                onChange={(e) => onWriterModelChange(e.target.value)}
                placeholder="VD: claude-sonnet-4-5 hoặc claude-opus-5-5"
              />
            </div>
            <div>
              <FieldLabel htmlFor="cl-checker-model">
                Model kiểm tra nhanh (Checker)
              </FieldLabel>
              <TextInput
                id="cl-checker-model"
                value={checkerModel || ""}
                onChange={(e) => onCheckerModelChange(e.target.value)}
                placeholder="VD: claude-haiku-4-5 hoặc claude-haiku-5-5"
              />
            </div>
          </div>
        )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
        <button
          type="button"
          onClick={() => setShowGuide((v) => !v)}
          aria-expanded={showGuide}
          className="inline-flex items-center gap-1 text-[12px] font-semibold text-[var(--c-tx)] hover:underline cursor-pointer"
        >
          <HelpCircle className="w-3.5 h-3.5" />
          <span>
            {isOfficial
              ? "Cách lấy khóa Anthropic chính hãng"
              : "Cách lấy Base URL & khóa từ bên thứ 3"}
          </span>
          {showGuide ? (
            <ChevronUp className="w-3.5 h-3.5" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5" />
          )}
        </button>

        {isOfficial && (
          <a
            href="https://console.anthropic.com/settings/keys"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[var(--text-secondary)] hover:text-[var(--c-tx)] hover:underline"
          >
            <span>Mở Anthropic Console</span>
            <ExternalLink className="w-3 h-3" />
          </a>
        )}
      </div>

      {showGuide && (
        <ol className="list-decimal pl-5 space-y-1 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[12px] text-[var(--text-secondary)]">
          {isOfficial ? (
            <>
              <li>
                Truy cập <strong>console.anthropic.com</strong>, đăng nhập và nạp
                tối thiểu $5 credit ở mục <strong>Billing</strong>.
              </li>
              <li>
                Vào mục <strong>API Keys</strong> → bấm{" "}
                <strong>+ Create Key</strong>, đặt tên gợi nhớ.
              </li>
              <li>
                Sao chép ngay chuỗi bắt đầu bằng <code>sk-ant-api03-...</code>{" "}
                (chỉ hiển thị 1 lần) rồi dán vào ô trên và bấm{" "}
                <strong>Lưu</strong>.
              </li>
            </>
          ) : (
            <>
              <li>
                Mua gói / nạp số dư tại nhà cung cấp proxy tương thích Anthropic
                API (VD: ShopDonk, proxy nội bộ, reseller).
              </li>
              <li>
                Lấy đúng <strong>Base URL</strong> do nhà cung cấp gửi (phải bắt
                đầu bằng <code>https://</code>, thường kết thúc bằng{" "}
                <code>/v1</code>) và dán vào ô <strong>Base URL bên thứ 3</strong>.
              </li>
              <li>
                Tạo / sao chép API Key trên trang quản trị của nhà cung cấp đó,
                dán vào ô <strong>Khóa API bên thứ 3</strong>, kiểm tra lại tên
                model nếu họ dùng mã khác, rồi bấm <strong>Lưu</strong> và{" "}
                <strong>Kiểm tra kết nối Claude</strong>.
              </li>
            </>
          )}
        </ol>
      )}

      {probeRes && (
        <div
          role={probeRes.ok ? "status" : "alert"}
          className={cn(
            "rounded-[9px] border px-3 py-2 text-[12.5px] flex items-start gap-2",
            probeRes.ok
              ? "border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] text-[var(--st-emerald-tx)]"
              : "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] text-[var(--st-rose-tx)]"
          )}
        >
          {probeRes.ok ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
          ) : (
            <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
          )}
          <span>{probeRes.message}</span>
        </div>
      )}

      {savedNotice && (
        <div
          role="status"
          className="rounded-[9px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-3 py-2 text-[12.5px] text-[var(--st-emerald-tx)] flex items-center gap-2 font-medium"
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{savedNotice}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {showSaveButton && onSave && (
          <Button
            type="button"
            disabled={saving || (!isOfficial && !baseUrl.trim())}
            onClick={() => void onSave()}
          >
            {saving ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Save className="w-4 h-4" />
            )}
            {saving ? "Đang lưu..." : "Lưu cấu hình Anthropic"}
          </Button>
        )}
        <Button
          type="button"
          size={showSaveButton ? "md" : "sm"}
          variant="secondary"
          disabled={probing || !canTest}
          title={
            !canTest
              ? isOfficial
                ? "Nhập hoặc lưu khóa Anthropic chính hãng trước khi kiểm tra"
                : "Nhập Base URL và khóa bên thứ 3 trước khi kiểm tra"
              : undefined
          }
          onClick={() => void runProbe()}
        >
          {probing ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <PlugZap className="w-3.5 h-3.5" />
          )}
          Kiểm tra kết nối Claude
          {activeConfigured && !activeKeyVal.trim() ? " (khóa đã lưu)" : ""}
        </Button>
      </div>
    </div>
  );

  if (compact) {
    return (
      <div className="rounded-[12px] border border-[var(--border-strong)] bg-[var(--bg-card)] p-3.5">
        {inner}
      </div>
    );
  }

  return <Card tinted>{inner}</Card>;
}
