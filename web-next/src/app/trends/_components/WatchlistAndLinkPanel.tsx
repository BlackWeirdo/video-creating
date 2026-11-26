"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ExternalLink,
  Info,
  Link2,
  Lock,
  Plus,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import type {
  LinkReadiness,
  SuggestionItem,
  TrendSourceStatus,
  WatchItem,
} from "@/app/trends/types";
import {
  SOURCE_KIND_LABELS,
  isSourceHardLocked,
  resolveKindForSource,
} from "@/app/trends/readiness-utils";
import { SuggestionsList } from "@/app/trends/_components/SuggestionsList";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  SwitchToggle,
  TextInput,
} from "@/components/ui/form-controls";

export function WatchlistAndLinkPanel({
  workspaceId,
  watchlist,
  sources,
  linkReadiness,
  suggestions,
  onReload,
  onMessage,
  onError,
}: {
  workspaceId: number;
  watchlist: WatchItem[];
  sources: TrendSourceStatus[];
  linkReadiness: LinkReadiness | null;
  suggestions: SuggestionItem[];
  onReload: () => Promise<void>;
  onMessage: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [source, setSource] = useState("youtube");
  const [kind, setKind] = useState("keyword");
  const [watchVal, setWatchVal] = useState("");
  const [pasteUrl, setPasteUrl] = useState("");

  const sourceMap = useMemo(() => {
    const m = new Map<string, TrendSourceStatus>();
    for (const s of sources) m.set(s.name, s);
    return m;
  }, [sources]);

  const selectedSource = sourceMap.get(source);
  const hardLocked = sources.length > 0 && isSourceHardLocked(selectedSource);
  const tempLocked = selectedSource?.state === "temporarily_locked";
  const supportedKinds = useMemo(
    () =>
      selectedSource?.kinds?.length
        ? selectedSource.kinds
        : ["keyword", "hashtag", "account", "page"],
    [selectedSource]
  );

  // Auto-align `kind` whenever selected source only supports specific kinds
  useEffect(() => {
    const nextKind = resolveKindForSource(selectedSource, kind);
    if (nextKind !== kind) {
      setKind(nextKind);
    }
  }, [selectedSource, kind]);

  const addWatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (hardLocked) return;
    onError("");
    onMessage("");
    try {
      await apiFetch("/api/v1/watchlist", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: workspaceId,
          source,
          kind,
          value: watchVal,
        }),
      });
      setWatchVal("");
      onMessage("Đã thêm từ khóa / kênh theo dõi.");
      toast.success("Đã thêm vào danh sách theo dõi.");
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể thêm nguồn theo dõi";
      onError(m);
      toast.error(m);
    }
  };

  const [togglingId, setTogglingId] = useState<number | null>(null);

  const toggleWatchEnabled = async (id: number, nextEnabled: boolean) => {
    onError("");
    setTogglingId(id);
    try {
      await apiFetch(`/api/v1/watchlist/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled: nextEnabled }),
      });
      toast.success(
        nextEnabled
          ? "Đã bật tự động quét cho mục theo dõi này."
          : "Đã tạm tắt tự động quét cho mục theo dõi này."
      );
      await onReload();
    } catch (e2) {
      const m =
        e2 instanceof Error ? e2.message : "Không thể đổi trạng thái theo dõi";
      onError(m);
      toast.error(m);
    } finally {
      setTogglingId(null);
    }
  };

  const deleteWatch = async (id: number) => {
    onError("");
    try {
      await apiFetch(`/api/v1/watchlist/${id}`, { method: "DELETE" });
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể xóa nguồn theo dõi";
      onError(m);
      toast.error(m);
    }
  };

  const linkLocked = Boolean(linkReadiness && !linkReadiness.ready);

  const submitLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (linkLocked) return;
    onError("");
    onMessage("");
    try {
      await apiFetch("/api/v1/trends/link", {
        method: "POST",
        body: JSON.stringify({ workspace_id: workspaceId, url: pasteUrl }),
      });
      setPasteUrl("");
      const m = "Đã nạp liên kết tham khảo & đưa vào hàng đợi phân tích cấu trúc.";
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không đọc được liên kết";
      onError(m);
      toast.error(m);
    }
  };

  const handleSuggestion = async (id: number, action: "accept" | "dismiss") => {
    onError("");
    try {
      const res = await apiFetch<{ producing_assets?: boolean }>(
        `/api/v1/suggestions/${id}/${action}`,
        {
          method: "POST",
          body:
            action === "accept"
              ? JSON.stringify({ workspace_id: workspaceId })
              : undefined,
        }
      );
      const m =
        action === "accept"
          ? res.producing_assets
            ? `Đã nhận đề xuất #${id} — Muse AI đang tự sinh các cảnh còn thiếu trước khi lên kịch bản.`
            : `Đã nhận đề xuất #${id} — AI đang viết kịch bản chi tiết (xem tại mục Kịch bản & Sản xuất).`
          : `Đã bỏ qua đề xuất #${id}.`;
      onMessage(m);
      toast.success(m);
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể xử lý đề xuất";
      onError(m);
      toast.error(m);
    }
  };

  const sourceOptions =
    sources.length > 0
      ? sources
      : [
          { name: "youtube", label: "YouTube Shorts", state: "ready" as const },
          { name: "tiktok", label: "TikTok", state: "locked" as const },
          { name: "facebook", label: "Facebook Reels Page", state: "locked" as const },
          { name: "ig_discovery", label: "Instagram Khám phá", state: "locked" as const },
          { name: "ig_hashtag", label: "Instagram Hashtag", state: "locked" as const },
          { name: "ad_library", label: "Thư viện Quảng cáo Meta", state: "locked" as const },
        ];

  const linkUsed = linkReadiness?.used_today ?? 0;
  const linkLimit = linkReadiness?.daily_limit ?? 20;
  const linkTone = linkLocked
    ? "rose"
    : linkUsed >= Math.floor(linkLimit * 0.8)
      ? "amber"
      : "neutral";

  return (
    <div className="grid lg:grid-cols-2 gap-4">
      <Card tinted>
        <form onSubmit={addWatch} className="space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <SectionHeading className="mb-0">
              Theo dõi Kênh / Từ khóa tự động
            </SectionHeading>
            {watchlist.length > 0 && (
              <Badge tone="cluster" className="tabular-nums">
                Đang bật {watchlist.filter((w) => Number(w.enabled) === 1).length}/
                {watchlist.length} mục
              </Badge>
            )}
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <FieldLabel htmlFor="tr-src">Nguồn nền tảng</FieldLabel>
              <SelectBox
                id="tr-src"
                value={source}
                onChange={(e) => setSource(e.target.value)}
              >
                {sourceOptions.map((s) => {
                  const tag =
                    s.state === "locked"
                      ? " [Khóa]"
                      : s.state === "temporarily_locked"
                        ? " [Tạm khóa]"
                        : "";
                  return (
                    <option key={s.name} value={s.name}>
                      {s.label}
                      {tag}
                    </option>
                  );
                })}
              </SelectBox>
            </div>
            <div>
              <FieldLabel htmlFor="tr-kind">Loại theo dõi</FieldLabel>
              <SelectBox
                id="tr-kind"
                value={kind}
                onChange={(e) => setKind(e.target.value)}
              >
                {supportedKinds.map((k) => (
                  <option key={k} value={k}>
                    {SOURCE_KIND_LABELS[k] || k}
                  </option>
                ))}
              </SelectBox>
            </div>
          </div>

          {selectedSource && (
            <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[12px] text-[var(--text-secondary)] space-y-1">
              <div className="flex items-start gap-1.5">
                <Info className="w-3.5 h-3.5 text-[var(--c-icon)] shrink-0 mt-0.5" />
                <span>
                  <strong>Định dạng:</strong> {selectedSource.format_hint}
                </span>
              </div>
              <div className="text-[11.5px] text-[var(--text-muted)] pl-5">
                {selectedSource.notes}
              </div>
            </div>
          )}

          {hardLocked && selectedSource && (
            <div
              role="alert"
              className="rounded-[10px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--st-rose-tx)] space-y-2"
            >
              <div className="flex items-start gap-2 font-medium">
                <Lock className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  <strong>Nguồn {selectedSource.label} đang bị khóa:</strong>{" "}
                  {selectedSource.reason}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button asChild size="sm" variant="danger">
                  <Link href={selectedSource.setup_href}>
                    {selectedSource.setup_label}{" "}
                    <ExternalLink className="w-3 h-3" />
                  </Link>
                </Button>
                {selectedSource.alt_setup_href &&
                  selectedSource.alt_setup_label && (
                    <Button asChild size="sm" variant="secondary">
                      <Link href={selectedSource.alt_setup_href}>
                        {selectedSource.alt_setup_label}
                      </Link>
                    </Button>
                  )}
              </div>
            </div>
          )}

          {tempLocked && selectedSource && (
            <div
              role="status"
              className="rounded-[10px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)] flex items-start gap-2"
            >
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                <strong>Đang tạm khóa do hạn mức:</strong> {selectedSource.reason}{" "}
                Bạn vẫn có thể lưu mục theo dõi để quét khi mở lại.
              </span>
            </div>
          )}

          <div className="flex gap-2 items-end">
            <div className="flex-1">
              <FieldLabel htmlFor="tr-val">Từ khóa hoặc địa chỉ kênh *</FieldLabel>
              <TextInput
                id="tr-val"
                required
                disabled={hardLocked}
                value={watchVal}
                onChange={(e) => setWatchVal(e.target.value)}
                placeholder={
                  hardLocked
                    ? "Đã khóa — hãy cài khóa API / kết nối nguồn trước"
                    : selectedSource?.format_hint || "VD: dây chuyền bạc s925..."
                }
                className={
                  hardLocked
                    ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/40 text-[var(--st-rose-tx)]"
                    : undefined
                }
              />
            </div>
            <Button
              type="submit"
              variant={hardLocked ? "danger" : "secondary"}
              disabled={hardLocked}
              title={
                hardLocked && selectedSource
                  ? `Bị khóa: ${selectedSource.reason}`
                  : undefined
              }
            >
              {hardLocked ? (
                <>
                  <Lock className="w-4 h-4" /> Đã khóa
                </>
              ) : (
                <>
                  <Plus className="w-4 h-4" /> Thêm
                </>
              )}
            </Button>
          </div>

          {watchlist.length > 0 && (
            <div className="space-y-1.5 max-h-56 overflow-y-auto pt-1">
              {watchlist.map((w) => {
                const st = sourceMap.get(w.source);
                const rowLocked = st?.state === "locked";
                const rowTemp = st?.state === "temporarily_locked";
                const isEnabled = Number(w.enabled) === 1;
                return (
                  <div
                    key={w.id}
                    className={`flex items-center justify-between gap-2 rounded-[9px] border px-3 py-2 text-[13px] ${
                      !isEnabled
                        ? "border-[var(--border-subtle)] bg-[var(--bg-elevated)]/50 opacity-70"
                        : rowLocked
                          ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/40"
                          : rowTemp
                            ? "border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)]/35"
                            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 min-w-0 flex-wrap">
                      <Badge tone="cluster" className="uppercase text-[11px]">
                        {st?.label || w.source}
                      </Badge>
                      <span className="text-[var(--text-muted)] text-[12px]">
                        {SOURCE_KIND_LABELS[w.kind] || w.kind}:
                      </span>
                      <strong className="text-[var(--text-primary)] truncate">
                        {w.value}
                      </strong>
                      {!isEnabled && (
                        <Badge tone="neutral" className="text-[11px]">
                          Tạm tắt
                        </Badge>
                      )}
                      {isEnabled && rowLocked && (
                        <Badge
                          tone="rose"
                          className="text-[11px]"
                          title={st?.reason}
                        >
                          <Lock className="w-3 h-3" /> Nguồn đang khóa
                        </Badge>
                      )}
                      {isEnabled && rowTemp && (
                        <Badge
                          tone="amber"
                          className="text-[11px]"
                          title={st?.reason}
                        >
                          <AlertTriangle className="w-3 h-3" /> Tạm khóa
                        </Badge>
                      )}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <SwitchToggle
                        aria-label={`Bật/tắt tự động quét ${w.value}`}
                        checked={isEnabled}
                        disabled={togglingId === w.id}
                        onCheckedChange={(next) =>
                          void toggleWatchEnabled(w.id, next)
                        }
                      />
                      <Button
                        type="button"
                        size="icon"
                        variant="ghost"
                        aria-label={`Xóa theo dõi ${w.value}`}
                        onClick={() => void deleteWatch(w.id)}
                      >
                        <Trash2 className="w-4 h-4 text-rose-400" />
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </form>
      </Card>

      <Card className="space-y-4">
        <form onSubmit={submitLink} className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <SectionHeading className="mb-0">
              <Link2 className="w-4 h-4 text-[var(--c-icon)]" /> Dán Liên Kết
              Video Tham Khảo
            </SectionHeading>
            <Badge tone={linkTone} className="tabular-nums">
              {linkUsed}/{linkLimit} link hôm nay
            </Badge>
          </div>
          <p className="text-[12.5px] text-[var(--text-muted)]">
            Chỉ nhận liên kết <strong>video / Reel công khai</strong> của{" "}
            <strong>Facebook</strong> hoặc <strong>Instagram</strong> (không cần
            khóa API, tối đa {linkLimit} link/ngày).
          </p>

          {linkLocked && linkReadiness?.reason && (
            <div
              role="alert"
              className="rounded-[10px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3 py-2 text-[12.5px] text-[var(--st-rose-tx)] flex items-start gap-2"
            >
              <Lock className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{linkReadiness.reason}</span>
            </div>
          )}

          <div className="flex gap-2 items-end">
            <div className="flex-1">
              <FieldLabel htmlFor="tr-url">
                Liên kết Facebook / Instagram công khai *
              </FieldLabel>
              <TextInput
                id="tr-url"
                required
                disabled={linkLocked}
                value={pasteUrl}
                onChange={(e) => setPasteUrl(e.target.value)}
                placeholder="https://www.facebook.com/reel/... hoặc https://www.instagram.com/reel/..."
                className={
                  linkLocked
                    ? "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/40"
                    : undefined
                }
              />
            </div>
            <Button
              type="submit"
              variant={linkLocked ? "danger" : "primary"}
              disabled={linkLocked}
            >
              {linkLocked ? (
                <>
                  <Lock className="w-4 h-4" /> Hết lượt
                </>
              ) : (
                "Nạp Liên Kết"
              )}
            </Button>
          </div>
        </form>

        <SuggestionsList
          suggestions={suggestions}
          onAction={handleSuggestion}
        />
      </Card>
    </div>
  );
}
