"use client";

import React, { useEffect, useState } from "react";
import {
  Bell,
  Bot,
  CheckCircle2,
  Clock,
  Flame,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import type { AutoHunterStatus } from "@/app/trends/types";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  SwitchToggle,
  TextInput,
} from "@/components/ui/form-controls";

export function AutoTrendHunterPanel({
  workspaceId,
  autoHunter,
  onReload,
}: {
  workspaceId: number;
  autoHunter: AutoHunterStatus | null;
  onReload: () => Promise<void>;
}) {
  const cfg = autoHunter?.config;
  const [expanded, setExpanded] = useState(false);
  const [saving, setSaving] = useState(false);

  const [intervalHours, setIntervalHours] = useState<number>(12);
  const [dailyCap, setDailyCap] = useState<number>(2);
  const [reservePct, setReservePct] = useState<number>(20);
  const [minViews, setMinViews] = useState<string>("10000");
  const [minOutlier, setMinOutlier] = useState<string>("1.5");
  const [filterMode, setFilterMode] = useState<"or" | "and">("or");
  const [notifyTg, setNotifyTg] = useState<boolean>(true);

  // The page polls while analyses run; only sync from the server while the form is closed,
  // otherwise every poll would overwrite what the user is typing.
  useEffect(() => {
    if (!cfg || expanded) return;
    setIntervalHours(cfg.interval_hours || 12);
    setDailyCap(cfg.daily_auto_scan_cap || 2);
    setReservePct(cfg.quota_reserve_pct ?? 20);
    setMinViews(String(cfg.min_views ?? 10000));
    setMinOutlier(String(cfg.min_outlier_mult ?? 1.5));
    setFilterMode(cfg.hot_filter_mode === "and" ? "and" : "or");
    setNotifyTg(Boolean(cfg.notify_telegram));
  }, [cfg, expanded]);

  if (!autoHunter || !cfg) {
    return null;
  }

  const toggleMaster = async (nextEnabled: boolean) => {
    setSaving(true);
    try {
      await apiFetch("/api/v1/trends/auto-hunter", {
        method: "PUT",
        body: JSON.stringify({
          workspace_id: workspaceId,
          enabled: nextEnabled,
        }),
      });
      toast.success(
        nextEnabled
          ? "Đã bật Nhân viên Săn Xu Hướng Tự Động cho Workspace này."
          : "Đã tạm tắt tự động quét xu hướng cho Workspace này."
      );
      await onReload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể cập nhật trạng thái tự động"
      );
    } finally {
      setSaving(false);
    }
  };

  const saveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const parsedViews = Math.max(0, Math.round(Number(minViews) || 0));
      const parsedOutlier = Math.max(0, Number(minOutlier) || 0);
      await apiFetch("/api/v1/trends/auto-hunter", {
        method: "PUT",
        body: JSON.stringify({
          workspace_id: workspaceId,
          interval_hours: intervalHours,
          daily_auto_scan_cap: dailyCap,
          quota_reserve_pct: reservePct,
          min_views: parsedViews,
          min_outlier_mult: parsedOutlier,
          hot_filter_mode: filterMode,
          notify_telegram: notifyTg,
        }),
      });
      toast.success("Đã lưu cấu hình Săn Xu Hướng Tự Động.");
      setExpanded(false);
      await onReload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể lưu cấu hình tự động"
      );
    } finally {
      setSaving(false);
    }
  };

  const ackHotAlert = async () => {
    try {
      await apiFetch("/api/v1/trends/auto-hunter/ack-hot", {
        method: "POST",
        body: JSON.stringify({ workspace_id: workspaceId }),
      });
      await onReload();
    } catch {
      // ignore transient error
    }
  };

  const statusBadge = (() => {
    if (!cfg.enabled) {
      return { tone: "neutral" as const, label: "Đang tắt" };
    }
    if (autoHunter.next_run_state === "running") {
      return { tone: "sky" as const, label: "Đang quét ngầm..." };
    }
    if (
      autoHunter.next_run_state === "daily_cap_reached" ||
      autoHunter.next_run_state === "quota_guarded"
    ) {
      return { tone: "amber" as const, label: "Đang khóa bảo vệ hạn mức" };
    }
    if (autoHunter.next_run_state === "no_sources") {
      return { tone: "amber" as const, label: "Chờ bật kênh theo dõi" };
    }
    return { tone: "emerald" as const, label: "Đang trực tự động" };
  })();

  const guard = autoHunter.quota_guard;
  const unseenHot = cfg.unseen_hot_count || 0;

  return (
    <div className="space-y-3">
      {unseenHot > 0 && (
        <div
          role="status"
          className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 text-[13px] text-[var(--st-amber-tx)] flex flex-wrap items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <Flame className="w-4 h-4 shrink-0" />
            <span>
              <strong>Bắt trúng {unseenHot} video vượt ngưỡng Hot!</strong> Hệ
              thống đã tự động lọc đưa vào phân tích công thức giữ chân & đối
              chiếu Kho Shot.
            </span>
          </div>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => void ackHotAlert()}
          >
            <CheckCircle2 className="w-3.5 h-3.5" /> Đã xem
          </Button>
        </div>
      )}

      <Card className="space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0 flex-wrap">
            <div className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px] border border-[var(--c-bd)] bg-[var(--c-soft)] text-[var(--c-icon)]">
              <Bot className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-[14.5px] font-bold text-[var(--text-primary)]">
                  Nhân viên Săn Xu Hướng Tự Động
                </h2>
                <Badge tone={statusBadge.tone}>{statusBadge.label}</Badge>
                <Badge tone="cluster" className="tabular-nums">
                  Chu kỳ {cfg.interval_hours}h • Tự quét bù
                </Badge>
              </div>
              <p className="text-[12px] text-[var(--text-muted)]">
                Tự quét bù ngay khi vừa mở máy nếu lỡ lịch, chỉ phân tích AI khi
                video thực sự Hot và tự chừa {cfg.quota_reserve_pct}% hạn mức cho
                quét tay.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <SwitchToggle
                id="auto-hunter-master"
                aria-label="Bật hoặc tắt Nhân viên Săn Xu Hướng Tự Động"
                checked={cfg.enabled}
                disabled={saving}
                onCheckedChange={(next) => void toggleMaster(next)}
              />
              <label
                htmlFor="auto-hunter-master"
                className="text-[13px] font-medium text-[var(--text-primary)] cursor-pointer"
              >
                {cfg.enabled ? "Đang bật" : "Đang tắt"}
              </label>
            </div>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => setExpanded((prev) => !prev)}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              {expanded ? "Thu gọn cài đặt" : "Chu kỳ & Bộ lọc Hot"}
            </Button>
          </div>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2.5 space-y-0.5">
            <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--text-muted)]">
              <Clock className="w-3.5 h-3.5 text-[var(--c-icon)]" />
              <span>Lần quét tự động gần nhất</span>
            </div>
            <div className="text-[13px] font-semibold text-[var(--text-primary)] tabular-nums">
              {autoHunter.last_auto_scan_label}
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)] truncate">
              {cfg.last_trigger_kind === "startup_catchup"
                ? "Quét bù ngay khi mở ứng dụng"
                : cfg.last_auto_summary || "Chưa phát sinh lượt quét ngầm"}
            </div>
          </div>

          <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2.5 space-y-0.5">
            <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--text-muted)]">
              <Sparkles className="w-3.5 h-3.5 text-[var(--c-icon)]" />
              <span>Lần quét tự động kế tiếp</span>
            </div>
            <div className="text-[13px] font-semibold text-[var(--text-primary)] tabular-nums">
              {autoHunter.next_run_label}
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)]">
              Mỗi {cfg.interval_hours} tiếng (quét bù nếu tắt máy)
            </div>
          </div>

          <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2.5 space-y-0.5">
            <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--text-muted)]">
              <Flame className="w-3.5 h-3.5 text-amber-400" />
              <span>Kết quả bắt xu hướng gần nhất</span>
            </div>
            <div className="text-[13px] font-semibold text-[var(--text-primary)] tabular-nums">
              {cfg.last_new_items} video mới • {cfg.last_hot_items} video Hot
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)] truncate">
              Ngưỡng:{" "}
              {cfg.min_views > 0
                ? `≥ ${cfg.min_views.toLocaleString("vi-VN")} views`
                : "Mọi view"}
              {cfg.min_outlier_mult > 1
                ? ` ${cfg.hot_filter_mode === "and" ? "VÀ" : "HOẶC"} ≥ ${cfg.min_outlier_mult}x Outlier`
                : ""}
            </div>
          </div>

          <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2.5 space-y-0.5">
            <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--text-muted)]">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span>Trần bảo vệ lượt quét hôm nay</span>
            </div>
            <div className="text-[13px] font-semibold text-[var(--text-primary)] tabular-nums">
              {autoHunter.used_scans_today}/{cfg.daily_auto_scan_cap} lượt ngầm
              hôm nay
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)] truncate tabular-nums">
              YT: {guard.youtube_used.toLocaleString("vi-VN")}/
              {guard.youtube_auto_ceiling.toLocaleString("vi-VN")}u
              {guard.apify_used_usd !== null &&
              guard.apify_auto_ceiling_usd !== null
                ? ` • Apify: $${guard.apify_used_usd.toFixed(2)}/$${guard.apify_auto_ceiling_usd.toFixed(2)}`
                : ` • Dự phòng ${cfg.quota_reserve_pct}%`}
            </div>
          </div>
        </div>

        {expanded && (
          <form
            onSubmit={saveConfig}
            className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 space-y-3.5"
          >
            <div className="grid sm:grid-cols-3 gap-3">
              <div>
                <FieldLabel htmlFor="ah-interval">
                  Chu kỳ tự động quét (+ tự quét bù)
                </FieldLabel>
                <SelectBox
                  id="ah-interval"
                  value={String(intervalHours)}
                  onChange={(e) => setIntervalHours(Number(e.target.value))}
                >
                  <option value="4">Mỗi 4 tiếng / lần</option>
                  <option value="6">Mỗi 6 tiếng / lần</option>
                  <option value="12">Mỗi 12 tiếng / lần (Khuyên dùng)</option>
                  <option value="24">Mỗi 24 tiếng / lần (1 lần/ngày)</option>
                </SelectBox>
              </div>

              <div>
                <FieldLabel htmlFor="ah-cap">
                  Trần quét tự động tối đa / ngày
                </FieldLabel>
                <SelectBox
                  id="ah-cap"
                  value={String(dailyCap)}
                  onChange={(e) => setDailyCap(Number(e.target.value))}
                >
                  <option value="1">Tối đa 1 lần tự động / ngày</option>
                  <option value="2">Tối đa 2 lần tự động / ngày (Khuyên dùng)</option>
                  <option value="3">Tối đa 3 lần tự động / ngày</option>
                  <option value="4">Tối đa 4 lần tự động / ngày</option>
                  <option value="6">Tối đa 6 lần tự động / ngày</option>
                </SelectBox>
              </div>

              <div>
                <FieldLabel htmlFor="ah-reserve">
                  Chừa hạn mức API cho bấm quét tay
                </FieldLabel>
                <SelectBox
                  id="ah-reserve"
                  value={String(reservePct)}
                  onChange={(e) => setReservePct(Number(e.target.value))}
                >
                  <option value="20">
                    Chừa 20% dự phòng (dừng ngầm ở 80% quota)
                  </option>
                  <option value="30">
                    Chừa 30% dự phòng (dừng ngầm ở 70% quota)
                  </option>
                  <option value="10">
                    Chừa 10% dự phòng (dừng ngầm ở 90% quota)
                  </option>
                  <option value="0">Không khóa dự phòng (0%)</option>
                </SelectBox>
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-3">
              <div>
                <FieldLabel htmlFor="ah-views">
                  Lượt xem tối thiểu để coi là Hot (0 = tắt)
                </FieldLabel>
                <TextInput
                  id="ah-views"
                  type="number"
                  min={0}
                  step={1000}
                  value={minViews}
                  onChange={(e) => setMinViews(e.target.value)}
                  placeholder="VD: 10000"
                />
              </div>

              <div>
                <FieldLabel htmlFor="ah-outlier">
                  Hệ số bứt phá Outlier tối thiểu (0 = tắt)
                </FieldLabel>
                <TextInput
                  id="ah-outlier"
                  type="number"
                  min={0}
                  max={10}
                  step={0.1}
                  value={minOutlier}
                  onChange={(e) => setMinOutlier(e.target.value)}
                  placeholder="VD: 1.5"
                />
              </div>

              <div>
                <FieldLabel htmlFor="ah-mode">
                  Cách kết hợp Lượt xem & Outlier
                </FieldLabel>
                <SelectBox
                  id="ah-mode"
                  value={filterMode}
                  onChange={(e) =>
                    setFilterMode(e.target.value === "and" ? "and" : "or")
                  }
                >
                  <option value="or">
                    Đạt 1 trong 2 ngưỡng (Hoặc — Khuyên dùng)
                  </option>
                  <option value="and">Phải đạt đồng thời cả 2 ngưỡng (Và)</option>
                </SelectBox>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex items-center gap-2.5">
                <SwitchToggle
                  id="ah-tg"
                  checked={notifyTg}
                  onCheckedChange={setNotifyTg}
                />
                <label
                  htmlFor="ah-tg"
                  className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--text-secondary)] cursor-pointer"
                >
                  <Bell className="w-3.5 h-3.5 text-[var(--c-icon)]" />
                  Bắn thông báo về Telegram Bot ngay khi bắt trúng video vượt
                  ngưỡng Hot (tôn trọng giờ yên tĩnh)
                </label>
              </div>

              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setExpanded(false)}
                >
                  Hủy
                </Button>
                <Button type="submit" size="sm" disabled={saving}>
                  Lưu cấu hình Workspace
                </Button>
              </div>
            </div>
          </form>
        )}
      </Card>
    </div>
  );
}
