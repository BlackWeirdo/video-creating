"use client";

import React, { useEffect, useState } from "react";
import { Archive, Cpu, KeyRound, Palette, Radio, Settings, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { PageHeader } from "@/components/vc/PageHeader";
import { Badge } from "@/components/ui/badge";
import { TabPanel, TabsBar, TabsRoot, TabTrigger } from "@/components/ui/overlays";
import {
  BackupSummary,
  LocalModelRow,
  PooledKeyRow,
  SecretMeta,
  VoiceOption,
} from "@/app/settings/types";
import { AppearanceAndWorkerTab } from "@/app/settings/AppearanceAndWorkerTab";
import { AiKeysPoolTab } from "@/app/settings/AiKeysPoolTab";
import { LocalModelsManagerTab } from "@/app/settings/LocalModelsManagerTab";
import { BackupRestoreTab } from "@/app/settings/BackupRestoreTab";
import {
  MuseGatewaySettingsShape,
  MuseGatewayTab,
} from "@/app/settings/MuseGatewayTab";
import { ChannelProfileTab } from "@/app/settings/ChannelProfileTab";

export default function SettingsPage() {
  const [ioConc, setIoConc] = useState(4);
  const [computeConc, setComputeConc] = useState(1);
  const [dailyUsd, setDailyUsd] = useState(5.0);
  const [apiFallback, setApiFallback] = useState("ask");
  const [writerRoutes, setWriterRoutes] = useState<string[]>([
    "claude_cli",
    "claude_api",
    "gemini_api",
  ]);
  const [claudeMode, setClaudeMode] = useState<"official" | "third_party">("official");
  const [claudeBaseUrl, setClaudeBaseUrl] = useState("https://api.shopdonk.com/v1");
  const [claudeWriterModel, setClaudeWriterModel] = useState("claude-opus-5-5");
  const [claudeCheckerModel, setClaudeCheckerModel] = useState("claude-haiku-5-5");
  const [timezone, setTimezone] = useState("Asia/Ho_Chi_Minh");
  const [mirrorBaseUrl, setMirrorBaseUrl] = useState("");
  const [r2Bucket, setR2Bucket] = useState("");
  const [r2PublicBase, setR2PublicBase] = useState("");

  const [viProvider, setViProvider] = useState("edge");
  const [viVoice, setViVoice] = useState("vi-VN-HoaiMyNeural-Female");
  const [catalog, setCatalog] = useState<VoiceOption[]>([]);

  const [secrets, setSecrets] = useState<SecretMeta[]>([]);
  const [localModels, setLocalModels] = useState<LocalModelRow[]>([]);
  const [poolKeys, setPoolKeys] = useState<PooledKeyRow[]>([]);
  const [spentToday, setSpentToday] = useState(0);
  const [backupSummary, setBackupSummary] = useState<BackupSummary | null>(null);
  const [museCfg, setMuseCfg] = useState<MuseGatewaySettingsShape>({
    enabled: false,
    mode: "local_sidecar",
    base_url: "http://127.0.0.1:1412",
    max_parallel: 8,
    renders_per_account: 2,
    daily_cap_video_per_account: 20,
    remote_hardened_confirmed: false,
    include_in_vcx_backup: false,
  });

  const [msg, setMsg] = useState("");
  const [settingsLoaded, setSettingsLoaded] = useState(false);
  const [museCfgVersion, setMuseCfgVersion] = useState(0);
  const [activeTab, setActiveTab] = useState("appearance");

  useEffect(() => {
    try {
      const tab = new URLSearchParams(window.location.search).get("tab");
      if (tab && ["appearance", "channel", "keys", "models", "muse", "backup"].includes(tab)) {
        setActiveTab(tab);
      }
    } catch {
      // ignore
    }
  }, []);

  const { error: err, setError: setErr, reload: load } = useApiQuery(
    async (signal) => {
      const results = await Promise.allSettled([
        apiFetch<{
          settings: {
            worker: { io_concurrency: number; compute_concurrency: number };
            budget: { daily_usd: number };
            ai: {
              routes?: { writer?: string[]; vision?: string[] };
              policy: { api_fallback: string };
              claude_provider_mode?: "official" | "third_party";
              claude_base_url?: string;
              claude_writer_model?: string;
              claude_checker_model?: string;
            };
            schedule: { timezone: string };
            models?: { mirror_base_url?: string };
            r2?: { bucket?: string; public_base?: string };
            muse_gateway?: MuseGatewaySettingsShape;
          };
        }>("/api/v1/settings", { signal }),
        apiFetch<{
          catalog: VoiceOption[];
          voice: { vi_provider: string; vi_voice: string };
        }>("/api/v1/voices", { signal }),
        apiFetch<{ secrets: SecretMeta[] }>("/api/v1/secrets", { signal }),
        apiFetch<{ spent_today_usd: number }>("/api/v1/ai/usage", { signal }),
        apiFetch<{ models: LocalModelRow[] }>("/api/v1/models", { signal }),
        apiFetch<{ keys: PooledKeyRow[] }>("/api/v1/key-pool", { signal }),
        apiFetch<BackupSummary>("/api/v1/backup/summary", { signal }),
      ]);
      const labels = [
        "cài đặt hệ thống",
        "giọng đọc",
        "kho khóa API",
        "chi tiêu AI",
        "mô hình CPU",
        "bể khóa API",
        "thông tin sao lưu",
      ];
      const errors: string[] = [];
      results.forEach((r, idx) => {
        if (r.status === "rejected") {
          const reason = r.reason;
          if (reason && typeof reason === "object" && "name" in reason && (reason as { name?: string }).name === "AbortError") {
            throw reason;
          }
          const detail = reason instanceof Error ? reason.message : "lỗi kết nối";
          errors.push(`Không tải được ${labels[idx]} (${detail})`);
        }
      });
      return {
        cfgRes: results[0].status === "fulfilled" ? results[0].value : null,
        vRes: results[1].status === "fulfilled" ? results[1].value : null,
        secRes: results[2].status === "fulfilled" ? results[2].value : null,
        usageRes: results[3].status === "fulfilled" ? results[3].value : null,
        modRes: results[4].status === "fulfilled" ? results[4].value : null,
        kpRes: results[5].status === "fulfilled" ? results[5].value : null,
        bkRes: results[6].status === "fulfilled" ? results[6].value : null,
        partialErrors: errors,
      };
    },
    [],
    {
      fallbackError: "Không thể tải cài đặt hệ thống",
      onSuccess: ({
        cfgRes,
        vRes,
        secRes,
        usageRes,
        modRes,
        kpRes,
        bkRes,
        partialErrors,
      }) => {
        if (cfgRes) {
          const s = cfgRes.settings;
          setIoConc(s.worker?.io_concurrency ?? 4);
          setComputeConc(s.worker?.compute_concurrency ?? 1);
          setDailyUsd(s.budget?.daily_usd ?? 5.0);
          setApiFallback(s.ai?.policy?.api_fallback ?? "ask");
          if (Array.isArray(s.ai?.routes?.writer)) {
            setWriterRoutes(s.ai.routes.writer);
          }
          if (
            s.ai?.claude_provider_mode === "official" ||
            s.ai?.claude_provider_mode === "third_party"
          ) {
            setClaudeMode(s.ai.claude_provider_mode);
          }
          if (typeof s.ai?.claude_base_url === "string") {
            setClaudeBaseUrl(s.ai.claude_base_url);
          }
          if (typeof s.ai?.claude_writer_model === "string") {
            setClaudeWriterModel(s.ai.claude_writer_model);
          }
          if (typeof s.ai?.claude_checker_model === "string") {
            setClaudeCheckerModel(s.ai.claude_checker_model);
          }
          setTimezone(s.schedule?.timezone ?? "Asia/Ho_Chi_Minh");
          setMirrorBaseUrl(s.models?.mirror_base_url ?? "");
          setR2Bucket(s.r2?.bucket ?? "");
          setR2PublicBase(s.r2?.public_base ?? "");
          if (s.muse_gateway) {
            setMuseCfg((prev) => ({ ...prev, ...s.muse_gateway }));
            setMuseCfgVersion((v) => v + 1);
          }
          setSettingsLoaded(true);
        }
        if (vRes) {
          setCatalog(vRes.catalog || []);
          setViProvider(vRes.voice?.vi_provider || "edge");
          setViVoice(vRes.voice?.vi_voice || "vi-VN-HoaiMyNeural-Female");
        }
        if (secRes) setSecrets(secRes.secrets || []);
        if (usageRes) setSpentToday(usageRes.spent_today_usd || 0);
        if (modRes) setLocalModels(modRes.models || []);
        if (kpRes) setPoolKeys(kpRes.keys || []);
        if (bkRes) setBackupSummary(bkRes);
        if (partialErrors.length > 0) {
          setErr(partialErrors.join(" • "));
        }
      },
    }
  );

  const readyModels = localModels.filter((m) => m.status === "ready").length;

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <PageHeader
        icon={<Settings className="w-5 h-5" />}
        title="Cài đặt Giao diện, Mô hình AI & Bảo mật"
        badges={
          <>
            <Badge tone="cluster" className="tabular-nums">
              Chi tiêu hôm nay: ${spentToday.toFixed(3)} / ${dailyUsd.toFixed(2)}
            </Badge>
            <Badge tone="emerald" className="tabular-nums">
              {readyModels}/{localModels.length} mô hình sẵn sàng
            </Badge>
          </>
        }
        description="Tùy chỉnh chế độ Sáng/Tối, luồng xử lý nền, kho khóa API mã hóa DPAPI cục bộ, mô hình AI chạy trên CPU và sao lưu định dạng .vcx."
      />

      {msg && (
        <div
          role="status"
          className="rounded-[11px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-4 py-2.5 text-[13px] text-[var(--st-emerald-tx)]"
        >
          {msg}
        </div>
      )}
      {err && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {err}
        </div>
      )}

      <TabsRoot value={activeTab} onValueChange={setActiveTab} className="space-y-4">
        <TabsBar aria-label="Các phân mục cài đặt">
          <TabTrigger value="appearance">
            <Palette className="w-4 h-4" /> Giao diện &amp; Hệ thống
          </TabTrigger>
          <TabTrigger value="channel">
            <Radio className="w-4 h-4" /> Hồ sơ kênh
          </TabTrigger>
          <TabTrigger value="keys">
            <KeyRound className="w-4 h-4" /> Kho Khóa API ({poolKeys.length})
          </TabTrigger>
          <TabTrigger value="models">
            <Cpu className="w-4 h-4" /> Mô hình AI CPU ({readyModels}/
            {localModels.length})
          </TabTrigger>
          <TabTrigger value="muse">
            <Sparkles className="w-4 h-4" /> Muse Gateway
          </TabTrigger>
          <TabTrigger value="backup">
            <Archive className="w-4 h-4" /> Sao lưu &amp; Khôi phục (.vcx)
          </TabTrigger>
        </TabsBar>

        <TabPanel value="appearance">
          <AppearanceAndWorkerTab
            ioConc={ioConc}
            setIoConc={setIoConc}
            computeConc={computeConc}
            setComputeConc={setComputeConc}
            dailyUsd={dailyUsd}
            setDailyUsd={setDailyUsd}
            apiFallback={apiFallback}
            setApiFallback={setApiFallback}
            writerRoutes={writerRoutes}
            timezone={timezone}
            setTimezone={setTimezone}
            mirrorBaseUrl={mirrorBaseUrl}
            viProvider={viProvider}
            setViProvider={setViProvider}
            viVoice={viVoice}
            setViVoice={setViVoice}
            catalog={catalog}
            disabled={!settingsLoaded}
            onReload={load}
            onMessage={setMsg}
            onError={setErr}
          />
        </TabPanel>

        <TabPanel value="channel" forceMount className="data-[state=inactive]:hidden">
          <ChannelProfileTab onMessage={setMsg} onError={setErr} />
        </TabPanel>

        <TabPanel value="keys">
          <AiKeysPoolTab
            secrets={secrets}
            poolKeys={poolKeys}
            writerRoutes={writerRoutes}
            settingsLoaded={settingsLoaded}
            claudeMode={claudeMode}
            setClaudeMode={setClaudeMode}
            claudeBaseUrl={claudeBaseUrl}
            setClaudeBaseUrl={setClaudeBaseUrl}
            claudeWriterModel={claudeWriterModel}
            setClaudeWriterModel={setClaudeWriterModel}
            claudeCheckerModel={claudeCheckerModel}
            setClaudeCheckerModel={setClaudeCheckerModel}
            r2Bucket={r2Bucket}
            setR2Bucket={setR2Bucket}
            r2PublicBase={r2PublicBase}
            setR2PublicBase={setR2PublicBase}
            onReload={load}
            onMessage={setMsg}
            onError={setErr}
          />
        </TabPanel>

        <TabPanel value="models">
          <LocalModelsManagerTab
            localModels={localModels}
            mirrorBaseUrl={mirrorBaseUrl}
            setMirrorBaseUrl={setMirrorBaseUrl}
            onReload={load}
            onMessage={setMsg}
            onError={setErr}
          />
        </TabPanel>

        <TabPanel value="muse">
          <MuseGatewayTab
            key={museCfgVersion}
            initialConfig={museCfg}
            disabled={!settingsLoaded}
            onReloadParent={load}
            onMessage={setMsg}
            onError={setErr}
          />
        </TabPanel>

        <TabPanel value="backup">
          <BackupRestoreTab
            backupSummary={backupSummary}
            onReload={load}
            onMessage={setMsg}
            onError={setErr}
          />
        </TabPanel>
      </TabsRoot>
    </div>
  );
}
