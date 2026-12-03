"use client";

import React, { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Flame,
  Languages,
  Layers,
  Loader2,
  Music,
  Play,
  RotateCcw,
  Scissors,
  Sparkles,
  Type,
} from "lucide-react";
import type { TrendAnalysis, TrendBeat, TrendItem } from "@/app/trends/types";
import { trendAnalysisView } from "@/app/trends/readiness-utils";
import { EmptyState } from "@/components/vc/StatCard";
import { Card, CardTitleRow, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const SOURCE_LABELS: Record<string, string> = {
  youtube: "YouTube Shorts",
  tiktok: "TikTok",
  facebook: "Facebook Reels",
  ig_discovery: "IG Khám phá",
  ig_hashtag: "IG Hashtag",
  ad_library: "Quảng cáo Meta",
};

const BEAT_ROLE_LABELS: Record<string, string> = {
  hook: "Mở đầu giữ chân",
  problem: "Nêu vấn đề",
  process: "Quá trình chế tác",
  closeup: "Cận cảnh sản phẩm",
  wearing: "Đeo / Dùng thực tế",
  payoff: "Thành phẩm nổi bật",
  cta: "Kêu gọi hành động",
};

const AUDIO_MODE_LABELS: Record<string, string> = {
  voiceover: "Giọng đọc thuyết minh",
  music_only: "Chỉ dùng nhạc nền",
  asmr_original: "Giữ âm thanh gốc (ASMR)",
};

const ENERGY_LABELS: Record<string, string> = {
  calm: "Nhịp nhẹ nhàng",
  moderate: "Nhịp vừa phải",
  energetic: "Nhịp nhanh, sôi động",
};

const HOOK_LAYOUT_LABELS: Record<string, string> = {
  big_center_title: "Tiêu đề lớn giữa khung",
  top_banner: "Tiêu đề thanh phía trên",
  kinetic_words: "Chữ nhảy theo nhịp nói",
  clean_bottom: "Phụ đề gọn phía dưới",
};

function renderStatusBadge(item: TrendItem) {
  const view = trendAnalysisView(item.analysis_status, Boolean(item.analysis));
  if (view === "running") {
    return (
      <Badge tone="sky" className="text-[11px]">
        <Loader2 className="w-3 h-3 animate-spin" /> AI đang phân tích...
      </Badge>
    );
  }
  if (view === "queued") {
    return (
      <Badge tone="amber" className="text-[11px]">
        <Clock className="w-3 h-3" /> Đang chờ tới lượt phân tích
      </Badge>
    );
  }
  if (view === "failed") {
    return (
      <Badge tone="rose" className="text-[11px]">
        <AlertCircle className="w-3 h-3" /> Phân tích lỗi
      </Badge>
    );
  }
  if (view === "done") {
    return (
      <Badge tone="emerald" className="text-[11px]">
        <CheckCircle2 className="w-3 h-3" /> Đã bóc tách công thức
      </Badge>
    );
  }
  return (
    <Badge tone="neutral" className="text-[11px]">
      Chưa phân tích
    </Badge>
  );
}

function TrendAnalysisCard({ analysis }: { analysis: TrendAnalysis }) {
  const [showAllBeats, setShowAllBeats] = useState(false);

  const beats: TrendBeat[] = Array.isArray(analysis.structure)
    ? analysis.structure
    : [];
  const visibleBeats = showAllBeats ? beats : beats.slice(0, 4);
  const hiddenCount = Math.max(0, beats.length - visibleBeats.length);

  const isVideoMode = analysis.analysis_mode !== "metadata_only";
  const audioLabel = analysis.audio_mode
    ? AUDIO_MODE_LABELS[analysis.audio_mode] || analysis.audio_mode
    : null;
  const energyLabel = analysis.energy_level
    ? ENERGY_LABELS[analysis.energy_level] || analysis.energy_level
    : null;
  const hookLayoutLabel = analysis.hook_layout
    ? HOOK_LAYOUT_LABELS[analysis.hook_layout] || analysis.hook_layout
    : null;

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-input)] p-3 space-y-2.5 text-[12.5px]">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={isVideoMode ? "emerald" : "neutral"} className="text-[11px]">
          {isVideoMode
            ? "Đã xem & mổ xẻ video gốc"
            : "Tóm tắt từ tiêu đề & số liệu"}
        </Badge>
        {typeof analysis.reference_duration_s === "number" &&
          analysis.reference_duration_s > 0 && (
            <Badge tone="cluster" className="text-[11px] tabular-nums">
              <Clock className="w-3 h-3" /> ~
              {Math.round(analysis.reference_duration_s)}s
            </Badge>
          )}
        {typeof analysis.cut_pace_s === "number" && analysis.cut_pace_s > 0 && (
          <Badge tone="cluster" className="text-[11px] tabular-nums">
            <Scissors className="w-3 h-3" /> Chuyển cảnh ~
            {analysis.cut_pace_s.toFixed(1)}s/nhịp
          </Badge>
        )}
        {audioLabel && (
          <Badge tone="neutral" className="text-[11px]">
            {audioLabel}
          </Badge>
        )}
        {energyLabel && (
          <Badge tone="neutral" className="text-[11px]">
            {energyLabel}
          </Badge>
        )}
      </div>

      {analysis.hook && (
        <div className="rounded-[8px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)]/45 px-3 py-2 space-y-0.5">
          <div className="text-[11px] font-bold uppercase tracking-wide text-[var(--st-amber-tx)]">
            Mở đầu giữ chân (3 giây đầu)
          </div>
          <div className="text-[13px] font-medium text-[var(--text-primary)]">
            {analysis.hook}
          </div>
        </div>
      )}

      {analysis.why_it_works && (
        <div className="space-y-0.5">
          <div className="text-[11.5px] font-semibold text-[var(--text-secondary)]">
            Vì sao công thức này hút người xem:
          </div>
          <p className="text-[12.5px] text-[var(--text-primary)] leading-relaxed">
            {analysis.why_it_works}
          </p>
        </div>
      )}

      {beats.length > 0 && (
        <div className="space-y-1.5 pt-0.5">
          <div className="text-[11.5px] font-semibold text-[var(--text-secondary)]">
            Cấu trúc kịch bản theo từng nhịp ({beats.length} cảnh):
          </div>
          <div className="space-y-1.5">
            {visibleBeats.map((b, idx) => {
              const roleKey = String(b.role || "");
              const roleVi = BEAT_ROLE_LABELS[roleKey] || roleKey || `Nhịp ${idx + 1}`;
              return (
                <div
                  key={`${b.t || idx}-${idx}`}
                  className="flex items-start gap-2 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5"
                >
                  <span className="shrink-0 rounded bg-[var(--c-soft)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--c-tx)] tabular-nums">
                    {b.t ||
                      (typeof b.duration_s === "number"
                        ? `${b.duration_s}s`
                        : `#${idx + 1}`)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <span className="font-semibold text-[var(--text-primary)]">
                      {roleVi}:{" "}
                    </span>
                    <span className="text-[var(--text-secondary)]">
                      {b.what || ""}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
          {beats.length > 4 && (
            <button
              type="button"
              onClick={() => setShowAllBeats((prev) => !prev)}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--c-tx)] hover:underline cursor-pointer"
            >
              {showAllBeats ? (
                <>
                  <ChevronUp className="w-3.5 h-3.5" /> Thu gọn kịch bản
                </>
              ) : (
                <>
                  <ChevronDown className="w-3.5 h-3.5" /> Xem thêm {hiddenCount}{" "}
                  nhịp còn lại
                </>
              )}
            </button>
          )}
        </div>
      )}

      {(analysis.text_style || analysis.music_mood || hookLayoutLabel) && (
        <div className="grid sm:grid-cols-2 gap-2 border-t border-[var(--border-subtle)] pt-2 text-[11.5px] text-[var(--text-muted)]">
          {(analysis.text_style || hookLayoutLabel) && (
            <div className="flex items-start gap-1.5">
              <Type className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[var(--c-icon)]" />
              <span>
                <strong className="text-[var(--text-secondary)]">Chữ trên video:</strong>{" "}
                {hookLayoutLabel ? `${hookLayoutLabel} — ` : ""}
                {analysis.text_style || ""}
              </span>
            </div>
          )}
          {analysis.music_mood && (
            <div className="flex items-start gap-1.5">
              <Music className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[var(--c-icon)]" />
              <span>
                <strong className="text-[var(--text-secondary)]">Âm nhạc:</strong>{" "}
                {analysis.music_mood}
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function TrendItemsGrid({
  trends,
  onAnalyse,
  onRetryFailed,
  retryingFailed = false,
  onSendToLocalize,
  onSendToBatch,
  onMuseRemix,
}: {
  trends: TrendItem[];
  onAnalyse: (id: number) => Promise<void>;
  onRetryFailed?: () => Promise<void>;
  retryingFailed?: boolean;
  onSendToLocalize: (id: number) => Promise<void>;
  onSendToBatch: (id: number) => Promise<void>;
  onMuseRemix?: (trend: TrendItem) => void;
}) {
  const failedCount = trends.filter(
    (t) => (t.analysis_status || "").toLowerCase() === "failed" && !t.analysis
  ).length;

  return (
    <Card className="space-y-3.5">
      <CardTitleRow>
        <SectionHeading className="tabular-nums">
          Danh sách Video Xu hướng ({trends.length})
        </SectionHeading>
        {failedCount > 0 && onRetryFailed && (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={retryingFailed}
            onClick={() => void onRetryFailed()}
          >
            {retryingFailed ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang thử lại...
              </>
            ) : (
              <>
                <RotateCcw className="w-3.5 h-3.5" /> Thử lại các phân tích lỗi ({failedCount})
              </>
            )}
          </Button>
        )}
      </CardTitleRow>

      {trends.length === 0 ? (
        <EmptyState
          icon={<Flame className="w-5 h-5" />}
          title="Chưa thu thập được video xu hướng nào"
          description="Thêm từ khóa theo dõi rồi bấm Quét Xu hướng Ngay ở góc phải trên."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-3.5">
          {trends.map((t) => {
            const rawViews = Number(
              t.metrics?.views ??
                t.metrics?.view_count ??
                t.metrics?.eu_reach ??
                0
            );
            const outlierMult = Number(t.metrics?.outlier_mult ?? 1);
            const view = trendAnalysisView(t.analysis_status, Boolean(t.analysis));
            const isAnalysing = view === "running" || view === "queued";
            const isDone = view === "done";

            return (
              <article
                key={t.id}
                className={`rounded-[12px] border p-3.5 space-y-2.5 ${
                  t.is_hot
                    ? "border-[var(--st-amber-bd)] bg-[var(--bg-elevated)]"
                    : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <Badge tone="sky" className="text-[11px]">
                        {SOURCE_LABELS[t.source] || t.source.toUpperCase()}
                      </Badge>
                      {t.is_hot && (
                        <Badge tone="amber" className="text-[11px]">
                          <Flame className="w-3 h-3" /> HOT
                        </Badge>
                      )}
                      {t.author && (
                        <span className="text-[12px] text-[var(--text-muted)] truncate">
                          @{t.author}
                        </span>
                      )}
                    </div>
                    <div className="font-semibold text-[13.5px] text-[var(--text-primary)] line-clamp-2">
                      {t.title || t.url}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <Badge tone="amber" className="tabular-nums">
                      Điểm: {t.score.toFixed(1)}
                    </Badge>
                    {(rawViews > 0 || outlierMult > 1.02) && (
                      <span className="text-[11px] text-[var(--text-muted)] tabular-nums">
                        {rawViews > 0
                          ? `${rawViews.toLocaleString("vi-VN")} views`
                          : ""}
                        {rawViews > 0 && outlierMult > 1.02 ? " • " : ""}
                        {outlierMult > 1.02 ? `${outlierMult.toFixed(2)}x` : ""}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                  {renderStatusBadge(t)}
                  <div className="flex flex-wrap items-center gap-1.5">
                    {t.url && (
                      <Button asChild size="sm" variant="ghost">
                        <a href={t.url} target="_blank" rel="noreferrer">
                          <ExternalLink className="w-3.5 h-3.5" /> Mở gốc
                        </a>
                      </Button>
                    )}
                    {!isDone && (
                      <Button
                        type="button"
                        size="sm"
                        variant="emerald"
                        disabled={isAnalysing}
                        onClick={() => void onAnalyse(t.id)}
                      >
                        {isAnalysing ? (
                          <>
                            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang
                            bóc tách...
                          </>
                        ) : view === "failed" ? (
                          <>
                            <Play className="w-3.5 h-3.5" /> Phân tích lại
                          </>
                        ) : (
                          <>
                            <Play className="w-3.5 h-3.5" /> Phân tích
                          </>
                        )}
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => void onSendToLocalize(t.id)}
                    >
                      <Languages className="w-3.5 h-3.5" /> Việt hóa
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="amber"
                      onClick={() => void onSendToBatch(t.id)}
                    >
                      <Layers className="w-3.5 h-3.5" /> Tạo A/B
                    </Button>
                    {onMuseRemix && (
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => onMuseRemix(t)}
                      >
                        <Sparkles className="w-3.5 h-3.5" /> Remix Muse
                      </Button>
                    )}
                  </div>
                </div>

                {view === "failed" && t.analysis_error && (
                  <div className="rounded-[8px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3 py-2 text-[12px] text-[var(--st-rose-tx)]">
                    {t.analysis_error}
                  </div>
                )}

                {t.analysis && (
                  <TrendAnalysisCard analysis={t.analysis as TrendAnalysis} />
                )}
              </article>
            );
          })}
        </div>
      )}
    </Card>
  );
}
