"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Loader2,
  Network,
  RefreshCw,
  TrendingUp,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { PageHeader } from "@/components/vc/PageHeader";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PromotionsSection } from "@/app/network/PromotionsSection";
import { CrossPromotionsSection } from "@/app/network/CrossPromotionsSection";
import { CommentsSection } from "@/app/network/CommentsSection";

interface SeriesPoint {
  day: string;
  followers: number | null;
  posts: number;
  median_views_72h: number | null;
}

interface NetworkAlert {
  kind: "reach" | "followers" | string;
  message: string;
}

interface NetworkAccountHealth {
  account_id: number;
  platform: string;
  name: string;
  followers: number | null;
  followers_delta_28d: number | null;
  median_recent: number | null;
  median_baseline: number | null;
  series_28d: SeriesPoint[];
  alerts: NetworkAlert[];
}

interface NetworkChannelCard {
  workspace_id: number;
  name: string;
  niche: string;
  stage: "launch" | "growth" | "monetize" | string;
  stage_suggestion: string;
  mix: { growth: number; promo: number };
  accounts: NetworkAccountHealth[];
}

const STAGE_META: Record<
  string,
  { label: string; tone: "amber" | "sky" | "emerald" }
> = {
  launch: { label: "Khởi động", tone: "amber" },
  growth: { label: "Tăng trưởng", tone: "sky" },
  monetize: { label: "Khai thác", tone: "emerald" },
};

const PLATFORM_LABELS: Record<string, string> = {
  youtube: "YouTube",
  facebook: "Facebook Page",
  instagram: "Instagram",
  tiktok: "TikTok",
  threads: "Threads",
};

function fmtNum(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return Math.round(val).toLocaleString("vi-VN");
}

function FollowersSparkline({ points }: { points: SeriesPoint[] }) {
  const numeric = points.filter((p) => p.followers !== null) as Array<
    SeriesPoint & { followers: number }
  >;
  if (numeric.length < 2) {
    return (
      <span className="text-[11.5px] text-[var(--text-muted)]">
        Chưa đủ chuỗi 28 ngày
      </span>
    );
  }
  const vals = numeric.map((p) => p.followers);
  const minVal = Math.min(...vals);
  const maxVal = Math.max(...vals);
  const span = Math.max(1, maxVal - minVal);
  const width = 128;
  const height = 28;
  const coords = numeric
    .map((pt, idx) => {
      const x = (idx / Math.max(1, numeric.length - 1)) * width;
      const y = height - 3 - ((pt.followers - minVal) / span) * (height - 6);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-label="Xu hướng follower 28 ngày"
      className="overflow-visible text-[var(--c-icon)]"
    >
      <polyline
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
    </svg>
  );
}

export default function NetworkHealthPage() {
  const [refreshing, setRefreshing] = useState(false);

  const { data, loading, error, reload } = useApiQuery<{
    channels: NetworkChannelCard[];
  }>(
    (signal) => apiFetch("/api/v1/network", { signal }),
    [],
    { fallbackError: "Không thể tải tình trạng mạng lưới kênh" }
  );

  const channels = data?.channels || [];
  const totalAccounts = channels.reduce(
    (acc, ch) => acc + (ch.accounts?.length || 0),
    0
  );
  const totalAlerts = channels.reduce(
    (acc, ch) =>
      acc +
      ch.accounts.reduce((a2, acct) => a2 + (acct.alerts?.length || 0), 0),
    0
  );

  const handleRefreshNow = async () => {
    setRefreshing(true);
    try {
      const res = await apiFetch<{ accounts: number }>("/api/v1/network/refresh", {
        method: "POST",
      });
      toast.success(`Đã cập nhật số liệu cho ${res.accounts} tài khoản.`);
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể cập nhật số liệu mạng lưới"
      );
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <PageHeader
        icon={<Network className="w-5 h-5" />}
        title="Mạng lưới Kênh & Sức khỏe Tài sản"
        badges={
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone="cluster" className="tabular-nums">
              {channels.length} kênh · {totalAccounts} tài khoản
            </Badge>
            {totalAlerts > 0 ? (
              <Badge tone="rose" className="tabular-nums">
                {totalAlerts} cảnh báo
              </Badge>
            ) : (
              <Badge tone="emerald">Ổn định</Badge>
            )}
          </div>
        }
        description="Theo dõi follower 28 ngày, lượt xem trung vị mốc 72h, giai đoạn kênh và tỷ lệ Tăng trưởng / Quảng bá trên toàn bộ mạng lưới kênh đang hoạt động."
        actions={
          <Button
            type="button"
            disabled={refreshing || loading}
            onClick={() => void handleRefreshNow()}
          >
            {refreshing ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <RefreshCw className="w-4 h-4" />
            )}
            Cập nhật ngay
          </Button>
        }
      />

      {error && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      )}

      <div
        role="note"
        className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-2.5 text-[12.5px] text-[var(--text-secondary)]"
      >
        Tài khoản nối trước bản này cần nối lại để đọc follower TikTok/Threads và bình luận.
      </div>

      {loading && !data ? (
        <Card className="py-12 flex items-center justify-center gap-2 text-[13.5px] text-[var(--text-muted)]">
          <Loader2 className="w-4 h-4 animate-spin" /> Đang tải dữ liệu mạng lưới kênh...
        </Card>
      ) : channels.length === 0 ? (
        <Card className="py-12 px-6 text-center space-y-2.5">
          <Network className="w-8 h-8 mx-auto text-[var(--c-icon)]" />
          <div className="text-[15px] font-bold text-[var(--text-primary)]">
            Chưa có kênh nào đang hoạt động
          </div>
          <p className="text-[13px] text-[var(--text-muted)]">
            Hãy tạo Workspace và kết nối tài khoản đăng bài trong Cài đặt để theo dõi sức khỏe mạng lưới.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {channels.map((ch) => {
            const stMeta = STAGE_META[ch.stage] || {
              label: ch.stage,
              tone: "sky" as const,
            };
            const sugMeta = ch.stage_suggestion
              ? STAGE_META[ch.stage_suggestion]?.label || ch.stage_suggestion
              : "";

            return (
              <Card key={ch.workspace_id} className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2.5">
                  <div className="min-w-0">
                    <div className="text-[15.5px] font-bold text-[var(--text-primary)] truncate">
                      {ch.name}
                    </div>
                    <div className="text-[12.5px] text-[var(--text-muted)] mt-0.5">
                      Ngách: <strong className="text-[var(--text-secondary)]">{ch.niche || "Chung"}</strong>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                    <Badge tone="neutral" className="tabular-nums">
                      Mix {ch.mix.growth}/{ch.mix.promo}
                    </Badge>
                  </div>
                </div>

                {sugMeta && (
                  <div className="rounded-[9px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-3 py-2 text-[12px] text-[var(--st-emerald-tx)] flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5">
                      <TrendingUp className="w-3.5 h-3.5 shrink-0" />
                      Đề xuất chuyển sang giai đoạn <strong>{sugMeta}</strong>
                    </span>
                    <Link
                      href="/settings?tab=channel"
                      className="underline font-medium shrink-0"
                    >
                      Xác nhận
                    </Link>
                  </div>
                )}

                {ch.accounts.length === 0 ? (
                  <div className="rounded-[10px] border border-dashed border-[var(--border-subtle)] px-4 py-5 text-center text-[12.5px] text-[var(--text-muted)]">
                    Kênh chưa kết nối tài khoản đăng bài nào.{" "}
                    <Link href="/settings" className="underline text-[var(--c-tx)]">
                      Kết nối trong Cài đặt
                    </Link>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {ch.accounts.map((acc) => {
                      const delta = acc.followers_delta_28d;
                      return (
                        <div
                          key={acc.account_id}
                          className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3 space-y-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2 min-w-0">
                              <Badge tone="sky">
                                {PLATFORM_LABELS[acc.platform] || acc.platform}
                              </Badge>
                              <span className="text-[13.5px] font-semibold text-[var(--text-primary)] truncate">
                                {acc.name}
                              </span>
                            </div>

                            <FollowersSparkline points={acc.series_28d} />
                          </div>

                          <div className="grid grid-cols-3 gap-2 text-[12px] pt-1 border-t border-[var(--border-subtle)]">
                            <div>
                              <div className="text-[var(--text-muted)]">Follower</div>
                              <div className="font-semibold text-[var(--text-primary)] tabular-nums flex items-center gap-1">
                                <span>{fmtNum(acc.followers)}</span>
                                {delta !== null && delta !== 0 && (
                                  <span
                                    className={`inline-flex items-center text-[11px] ${
                                      delta > 0
                                        ? "text-[var(--st-emerald-tx)]"
                                        : "text-[var(--st-rose-tx)]"
                                    }`}
                                  >
                                    {delta > 0 ? (
                                      <ArrowUpRight className="w-3 h-3" />
                                    ) : (
                                      <ArrowDownRight className="w-3 h-3" />
                                    )}
                                    {delta > 0 ? `+${fmtNum(delta)}` : fmtNum(delta)}
                                  </span>
                                )}
                              </div>
                            </div>

                            <div>
                              <div className="text-[var(--text-muted)]">
                                Trung vị 72h (7 ngày)
                              </div>
                              <div className="font-semibold text-[var(--text-primary)] tabular-nums">
                                {fmtNum(acc.median_recent)}
                              </div>
                            </div>

                            <div>
                              <div className="text-[var(--text-muted)]">
                                Nền 28 ngày
                              </div>
                              <div className="font-semibold text-[var(--text-secondary)] tabular-nums">
                                {fmtNum(acc.median_baseline)}
                              </div>
                            </div>
                          </div>

                          {acc.alerts.length > 0 && (
                            <div className="space-y-1.5 pt-1">
                              {acc.alerts.map((al, idx) => (
                                <div
                                  key={`${acc.account_id}-${al.kind}-${idx}`}
                                  className="rounded-[8px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-2.5 py-1.5 text-[12px] text-[var(--st-amber-tx)] flex items-start gap-1.5"
                                >
                                  <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                                  <span>{al.message}</span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}

      <PromotionsSection
        channels={channels.map((ch) => ({
          workspace_id: ch.workspace_id,
          name: ch.name,
        }))}
      />

      <CrossPromotionsSection
        channels={channels.map((ch) => ({
          workspace_id: ch.workspace_id,
          name: ch.name,
        }))}
      />

      <CommentsSection
        channels={channels.map((ch) => ({
          workspace_id: ch.workspace_id,
          name: ch.name,
        }))}
      />
    </div>
  );
}
