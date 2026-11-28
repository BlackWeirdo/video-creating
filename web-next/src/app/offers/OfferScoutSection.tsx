"use client";

import React, { useState } from "react";
import {
  Ban,
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  Loader2,
  Sparkles,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { CsvPreviewResponse } from "@/app/campaigns/types";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox } from "@/components/ui/form-controls";

interface ScoreBreakdown {
  m?: number;
  demand?: number;
  value?: number;
  trust?: number;
  competition?: number;
}

interface OfferCandidateItem {
  id: number;
  workspace_id: number;
  network: string;
  name: string;
  url: string;
  affiliate_url: string;
  price: number | null;
  currency: string;
  commission_pct: number | null;
  rating: number | null;
  reviews: number | null;
  opportunity_score: number;
  score: ScoreBreakdown;
}

interface OfferScoutImportResponse {
  imported: number;
  updated: number;
  skipped_rows: number;
}

function guessCol(columns: string[], patterns: RegExp[]): string {
  for (const pat of patterns) {
    const hit = columns.find((c) => pat.test(c));
    if (hit) return hit;
  }
  return "";
}

export function OfferScoutSection({
  workspaceId,
  onOfferCreated,
}: {
  workspaceId: number;
  onOfferCreated: () => Promise<void>;
}) {
  const { data, loading, reload } = useApiQuery<{
    candidates: OfferCandidateItem[];
  }>(
    (signal) =>
      apiFetch(`/api/v1/offer-candidates?workspace_id=${workspaceId}&limit=5`, {
        signal,
      }),
    [workspaceId],
    {
      enabled: workspaceId > 0,
      fallbackError: "Không thể tải gợi ý Offer Scout",
    }
  );

  const [showImport, setShowImport] = useState(false);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [network, setNetwork] = useState("shopee");
  const [nameCol, setNameCol] = useState("");
  const [urlCol, setUrlCol] = useState("");
  const [affUrlCol, setAffUrlCol] = useState("");
  const [priceCol, setPriceCol] = useState("");
  const [commCol, setCommCol] = useState("");
  const [ratingCol, setRatingCol] = useState("");
  const [reviewsCol, setReviewsCol] = useState("");
  const [importing, setImporting] = useState(false);
  const [importRes, setImportRes] = useState<OfferScoutImportResponse | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setCsvFile(file);
    setPreview(null);
    setImportRes(null);
    if (!file) return;

    setPreviewing(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiFetch<CsvPreviewResponse>(
        "/api/v1/offer-candidates/preview",
        { method: "POST", body: fd }
      );
      setPreview(res);
      const cols = res.columns || [];
      setNameCol(guessCol(cols, [/^name$/i, /tên/i, /sản\s*phẩm/i]));
      setUrlCol(guessCol(cols, [/^url$/i, /link\s*sản\s*phẩm/i, /trang\s*sp/i]));
      setAffUrlCol(guessCol(cols, [/affiliate/i, /tiếp\s*thị/i, /link\s*aff/i]));
      setPriceCol(guessCol(cols, [/price/i, /giá/i]));
      setCommCol(guessCol(cols, [/commission/i, /hoa\s*hồng/i]));
      setRatingCol(guessCol(cols, [/rating/i, /đánh\s*giá/i, /sao/i]));
      setReviewsCol(guessCol(cols, [/review/i, /bình\s*luận/i, /lượt\s*mua/i]));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể đọc CSV");
    } finally {
      setPreviewing(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile || !nameCol || !urlCol) {
      toast.error("Vui lòng chọn file CSV và ánh xạ ít nhất cột Tên và URL.");
      return;
    }
    const mapping: Record<string, string> = { name: nameCol, url: urlCol };
    if (affUrlCol) mapping.affiliate_url = affUrlCol;
    if (priceCol) mapping.price = priceCol;
    if (commCol) mapping.commission_pct = commCol;
    if (ratingCol) mapping.rating = ratingCol;
    if (reviewsCol) mapping.reviews = reviewsCol;

    const fd = new FormData();
    fd.append("file", csvFile);
    fd.append("workspace_id", String(workspaceId));
    fd.append("network", network);
    fd.append("mapping", JSON.stringify(mapping));

    setImporting(true);
    try {
      const res = await apiFetch<OfferScoutImportResponse>(
        "/api/v1/offer-candidates/import",
        { method: "POST", body: fd }
      );
      setImportRes(res);
      toast.success(
        `Đã nhập ${res.imported} mới, cập nhật ${res.updated}, bỏ qua ${res.skipped_rows} dòng lỗi.`
      );
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể nhập feed CSV");
    } finally {
      setImporting(false);
    }
  };

  const handleCreateOffer = async (cand: OfferCandidateItem) => {
    setBusyId(cand.id);
    try {
      const res = await apiFetch<{ warnings?: string[]; fallback_manual?: boolean }>(
        `/api/v1/offer-candidates/${cand.id}/create-offer`,
        { method: "POST" }
      );
      toast.success(
        res.fallback_manual
          ? `Đã tạo Offer "${cand.name}" từ dữ liệu feed CSV.`
          : `Đã tạo Offer "${cand.name}" từ trang sản phẩm.`
      );
      await reload();
      await onOfferCreated();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể tạo Offer");
    } finally {
      setBusyId(null);
    }
  };

  const handleIgnore = async (cand: OfferCandidateItem) => {
    setBusyId(cand.id);
    try {
      await apiFetch(`/api/v1/offer-candidates/${cand.id}/ignore`, {
        method: "POST",
      });
      toast.info(`Đã bỏ qua gợi ý "${cand.name}".`);
      await reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể bỏ qua gợi ý");
    } finally {
      setBusyId(null);
    }
  };

  const candidates = data?.candidates || [];

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionHeading>
          <Sparkles className="w-4 h-4 text-[var(--c-icon)]" /> Gợi ý offer hôm nay
        </SectionHeading>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() => setShowImport((prev) => !prev)}
        >
          <FileSpreadsheet className="w-3.5 h-3.5" /> Nhập feed sản phẩm (CSV)
        </Button>
      </div>

      {showImport && (
        <form
          onSubmit={handleImport}
          className="space-y-3 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5"
        >
          <div className="grid md:grid-cols-2 gap-3">
            <div>
              <FieldLabel htmlFor="scout-csv">Chọn file CSV feed sản phẩm *</FieldLabel>
              <input
                id="scout-csv"
                type="file"
                accept=".csv,.tsv,.txt"
                onChange={(e) => void handleFileChange(e)}
                className="block w-full text-[12.5px] text-[var(--text-secondary)]"
              />
            </div>
            <div>
              <FieldLabel htmlFor="scout-net">Sàn / Network</FieldLabel>
              <SelectBox
                id="scout-net"
                value={network}
                onChange={(e) => setNetwork(e.target.value)}
              >
                <option value="shopee">Shopee Affiliate</option>
                <option value="tiktok_shop">TikTok Shop</option>
                <option value="lazada">Lazada</option>
                <option value="accesstrade">Accesstrade</option>
                <option value="other">Khác</option>
              </SelectBox>
            </div>
          </div>

          {previewing && (
            <div className="flex items-center gap-2 text-[12.5px] text-[var(--text-muted)]">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang đọc tiêu đề CSV...
            </div>
          )}

          {preview && (
            <div className="grid sm:grid-cols-2 md:grid-cols-4 gap-2.5">
              {[
                { label: "Tên sản phẩm *", val: nameCol, set: setNameCol },
                { label: "URL sản phẩm *", val: urlCol, set: setUrlCol },
                { label: "Link Affiliate", val: affUrlCol, set: setAffUrlCol },
                { label: "Giá bán", val: priceCol, set: setPriceCol },
                { label: "Hoa hồng %", val: commCol, set: setCommCol },
                { label: "Đánh giá (sao)", val: ratingCol, set: setRatingCol },
                { label: "Số review", val: reviewsCol, set: setReviewsCol },
              ].map((m) => (
                <div key={m.label}>
                  <FieldLabel>{m.label}</FieldLabel>
                  <SelectBox
                    value={m.val}
                    onChange={(e) => m.set(e.target.value)}
                  >
                    <option value="">— Không chọn —</option>
                    {preview.columns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </SelectBox>
                </div>
              ))}
            </div>
          )}

          {importRes && (
            <div className="rounded-[8px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-3 py-1.5 text-[12px] text-[var(--st-emerald-tx)] flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
              Mới: {importRes.imported} · Cập nhật: {importRes.updated} · Bỏ qua: {importRes.skipped_rows}
            </div>
          )}

          {preview && (
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={importing}>
                {importing ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Upload className="w-3.5 h-3.5" />
                )}
                Nhập &amp; Chấm điểm cơ hội
              </Button>
            </div>
          )}
        </form>
      )}

      {loading && !data ? (
        <div className="flex items-center gap-2 text-[12.5px] text-[var(--text-muted)]">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang tải gợi ý offer...
        </div>
      ) : candidates.length === 0 ? (
        <div className="text-[12.5px] text-[var(--text-muted)]">
          Chưa có gợi ý nào mới. Bấm <strong>Nhập feed sản phẩm (CSV)</strong> để nạp danh sách sản phẩm từ sàn và chấm điểm cơ hội theo xu hướng kênh.
        </div>
      ) : (
        <div className="space-y-2">
          {candidates.map((cand) => {
            const busy = busyId === cand.id;
            const sc = cand.score || {};
            const tooltipText = `Nhu cầu (m=${sc.m ?? 0}): ${sc.demand ?? "-"} | Giá trị: ${sc.value ?? "-"} | Tin cậy: ${sc.trust ?? "-"} | Cạnh tranh: ${sc.competition ?? "-"}`;
            return (
              <div
                key={cand.id}
                className="flex flex-wrap items-center justify-between gap-2.5 rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 px-3.5 py-2.5 text-[12.5px]"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <strong className="text-[var(--text-primary)]">{cand.name}</strong>
                    <span title={tooltipText}>
                      <Badge tone="emerald" className="tabular-nums cursor-help">
                        Điểm: {cand.opportunity_score.toLocaleString("vi-VN")}
                      </Badge>
                    </span>
                    {cand.network && <Badge tone="neutral">{cand.network}</Badge>}
                  </div>
                  <div className="text-[11.5px] text-[var(--text-muted)] flex flex-wrap gap-3 tabular-nums">
                    <span>
                      Giá:{" "}
                      {cand.price !== null
                        ? `${cand.price.toLocaleString("vi-VN")} ${cand.currency}`
                        : "—"}
                    </span>
                    <span>
                      Hoa hồng:{" "}
                      {cand.commission_pct !== null ? `${cand.commission_pct}%` : "—"}
                    </span>
                    <span>
                      Đánh giá:{" "}
                      {cand.rating !== null ? `${cand.rating}/5` : "—"}{" "}
                      {cand.reviews !== null ? `(${cand.reviews} đánh giá)` : ""}
                    </span>
                    <a
                      href={cand.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[var(--c-icon)] hover:underline"
                    >
                      <ExternalLink className="w-3 h-3" /> Xem trang SP
                    </a>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy}
                    onClick={() => void handleCreateOffer(cand)}
                  >
                    {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                    Tạo offer
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={busy}
                    onClick={() => void handleIgnore(cand)}
                  >
                    <Ban className="w-3.5 h-3.5" /> Bỏ qua
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
