"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  BarChart3,
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  Loader2,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { ApiError, apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type {
  CampaignVideoResult,
  CsvImportResponse,
  CsvPreviewResponse,
} from "@/app/campaigns/types";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  SwitchToggle,
  TextInput,
} from "@/components/ui/form-controls";

interface CampaignResultsTabProps {
  campaignId: number;
  workspaceId: number;
}

function guessColumn(columns: string[], patterns: RegExp[]): string {
  for (const pat of patterns) {
    const hit = columns.find((c) => pat.test(c));
    if (hit) return hit;
  }
  return "";
}

export function CampaignResultsTab({
  campaignId,
  workspaceId,
}: CampaignResultsTabProps) {
  const { data, loading, error, reload } = useApiQuery<{
    campaign_id: number;
    results: CampaignVideoResult[];
  }>(
    (signal) =>
      apiFetch(`/api/v1/campaigns/${campaignId}/results`, { signal }),
    [campaignId],
    {
      enabled: campaignId > 0,
      fallbackError: "Không thể tải bảng kết quả chiến dịch",
    }
  );

  const results = data?.results || [];

  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);

  const [source, setSource] = useState("shopee_don");
  const [subIdCol, setSubIdCol] = useState("");
  const [dateCol, setDateCol] = useState("");
  const [clicksCol, setClicksCol] = useState("");
  const [ordersCol, setOrdersCol] = useState("");
  const [revenueCol, setRevenueCol] = useState("");
  const [commissionCol, setCommissionCol] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [eachRowIsOrder, setEachRowIsOrder] = useState(false);

  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<CsvImportResponse | null>(
    null
  );
  const [formErr, setFormErr] = useState("");
  const [overlapConflict, setOverlapConflict] = useState(false);

  const handleFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setCsvFile(file);
    setPreview(null);
    setImportResult(null);
    setFormErr("");
    setOverlapConflict(false);
    if (!file) return;

    setPreviewing(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiFetch<CsvPreviewResponse>(
        "/api/v1/conversions/preview",
        {
          method: "POST",
          body: fd,
        }
      );
      setPreview(res);
      const cols = res.columns || [];
      setSubIdCol(guessColumn(cols, [/sub[_\s-]*id/i, /theo\s*dõi/i, /mã/i]));
      setDateCol(guessColumn(cols, [/^date$/i, /ngày/i, /thời\s*gian/i]));
      setClicksCol(guessColumn(cols, [/click/i, /lượt\s*nhấp/i]));
      setOrdersCol(guessColumn(cols, [/orders?/i, /số\s*đơn/i]));
      setRevenueCol(
        guessColumn(cols, [/revenue/i, /doanh\s*thu/i, /giá\s*trị/i])
      );
      setCommissionCol(guessColumn(cols, [/commission/i, /hoa\s*hồng/i]));
    } catch (err) {
      const m =
        err instanceof Error ? err.message : "Không thể đọc trước file CSV";
      setFormErr(m);
      toast.error(m);
    } finally {
      setPreviewing(false);
    }
  };

  const submitImport = async (replaceOverlapping: boolean) => {
    setFormErr("");
    setOverlapConflict(false);
    if (!csvFile) {
      setFormErr("Vui lòng chọn file CSV báo cáo.");
      return;
    }
    if (!subIdCol) {
      setFormErr("Vui lòng chọn cột chứa mã sub_id.");
      return;
    }
    if (!source.trim()) {
      setFormErr("Vui lòng nhập tên nguồn báo cáo (vd: shopee_don).");
      return;
    }
    if (!dateCol && (!periodStart || !periodEnd)) {
      setFormErr(
        "Khi không chọn cột ngày, vui lòng nhập đủ Từ ngày và Đến ngày của kỳ báo cáo."
      );
      return;
    }

    const mapping: Record<string, string> = { sub_id: subIdCol };
    if (dateCol) mapping.date = dateCol;
    if (clicksCol) mapping.clicks = clicksCol;
    if (ordersCol) mapping.orders = ordersCol;
    if (revenueCol) mapping.revenue = revenueCol;
    if (commissionCol) mapping.commission = commissionCol;

    const fd = new FormData();
    fd.append("file", csvFile);
    fd.append("workspace_id", String(workspaceId));
    fd.append("source", source.trim());
    fd.append("mapping", JSON.stringify(mapping));
    if (!dateCol) {
      fd.append("period_start", periodStart);
      fd.append("period_end", periodEnd);
    }
    fd.append("each_row_is_order", eachRowIsOrder ? "true" : "false");
    fd.append("replace_overlapping", replaceOverlapping ? "true" : "false");

    setImporting(true);
    try {
      const res = await apiFetch<CsvImportResponse>(
        "/api/v1/conversions/import",
        {
          method: "POST",
          body: fd,
        }
      );
      setImportResult(res);
      toast.success(
        `Đã nhập ${res.imported} nhóm dữ liệu (${res.matched} khớp bài đăng).`
      );
      await reload();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setOverlapConflict(true);
      }
      const m =
        err instanceof Error ? err.message : "Không thể nhập báo cáo CSV";
      setFormErr(m);
      toast.error(m);
    } finally {
      setImporting(false);
    }
  };

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitImport(false);
  };

  const columns = preview?.columns || [];

  return (
    <div className="space-y-5">
      {/* 1. Bảng kết quả theo từng video */}
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <SectionHeading>
            <BarChart3 className="w-4 h-4 text-[var(--c-icon)]" /> Hiệu quả theo
            từng Video
          </SectionHeading>
          <Badge tone="neutral" className="tabular-nums">
            {results.length} video
          </Badge>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-[9px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3.5 py-2 text-[12.5px] text-[var(--st-rose-tx)]"
          >
            {error}
          </div>
        )}

        {loading && !data ? (
          <div className="py-10 flex items-center justify-center gap-2 text-[13px] text-[var(--text-muted)]">
            <Loader2 className="w-4 h-4 animate-spin" /> Đang tải số liệu chiến
            dịch...
          </div>
        ) : results.length === 0 ? (
          <p className="py-6 text-center text-[13px] text-[var(--text-muted)]">
            Chiến dịch này chưa có video nào được tạo. Khi có video đã đăng và
            nhập báo cáo chuyển đổi, số liệu lượt xem, đơn hàng và hoa hồng sẽ
            hiện tại đây.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12.5px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pr-3 font-semibold">Video</th>
                  <th className="py-2 px-2 font-semibold">Loại</th>
                  <th className="py-2 px-2 font-semibold text-right">
                    Bài đăng
                  </th>
                  <th className="py-2 px-2 font-semibold text-right">
                    Lượt xem
                  </th>
                  <th className="py-2 px-2 font-semibold text-right">Click</th>
                  <th className="py-2 px-2 font-semibold text-right">Đơn</th>
                  <th className="py-2 px-2 font-semibold text-right">
                    Doanh thu
                  </th>
                  <th className="py-2 px-2 font-semibold text-right">
                    Hoa hồng
                  </th>
                  <th className="py-2 pl-2 font-semibold text-right">
                    Hoa hồng / 1.000 view
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {results.map((row) => (
                  <tr key={row.video_id}>
                    <td className="py-2.5 pr-3 max-w-[280px]">
                      <Link
                        href={`/videos/view?id=${row.video_id}`}
                        className="font-semibold text-[var(--text-primary)] hover:text-[var(--c-tx)] inline-flex items-center gap-1 truncate max-w-full"
                      >
                        <span className="truncate">{row.title}</span>
                        <ExternalLink className="w-3 h-3 shrink-0 opacity-70" />
                      </Link>
                    </td>
                    <td className="py-2.5 px-2">
                      <Badge
                        tone={row.kind === "promo" ? "amber" : "sky"}
                      >
                        {row.kind === "promo" ? "Quảng bá" : "Tăng trưởng"}
                      </Badge>
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums">
                      {row.posts}
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums">
                      {row.views.toLocaleString("vi-VN")}
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums">
                      {row.clicks.toLocaleString("vi-VN")}
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums font-semibold">
                      {row.orders.toLocaleString("vi-VN")}
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums">
                      {row.revenue.toLocaleString("vi-VN")}
                    </td>
                    <td className="py-2.5 px-2 text-right tabular-nums font-semibold text-[var(--st-emerald-tx)]">
                      {row.commission.toLocaleString("vi-VN")}
                    </td>
                    <td className="py-2.5 pl-2 text-right tabular-nums">
                      {row.commission_per_1k_views !== null
                        ? row.commission_per_1k_views.toLocaleString("vi-VN")
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* 2. Khối Nhập báo cáo network */}
      <Card tinted className="space-y-4">
        <SectionHeading>
          <FileSpreadsheet className="w-4 h-4 text-[var(--c-icon)]" /> Nhập báo
          cáo network (CSV)
        </SectionHeading>
        <p className="text-[12.5px] text-[var(--text-secondary)]">
          Tải file CSV xuất từ Shopee Affiliate, TikTok Shop, Lazada hoặc
          Accesstrade. Hệ thống tự dò mã <code>vc&lt;kênh&gt;p&lt;bài&gt;</code>{" "}
          trong cột bạn chọn để ghép đơn và hoa hồng về đúng video; nhập lại
          cùng kỳ sẽ ghi đè an toàn, không cộng dồn trùng.
        </p>

        {formErr && (
          <div
            role="alert"
            className="rounded-[9px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--st-rose-tx)] flex flex-wrap items-center justify-between gap-2.5"
          >
            <span>{formErr}</span>
            {overlapConflict && (
              <Button
                type="button"
                size="sm"
                variant="danger"
                disabled={importing}
                onClick={() => void submitImport(true)}
              >
                {importing ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang thay
                    thế...
                  </>
                ) : (
                  "Thay thế kỳ cũ"
                )}
              </Button>
            )}
          </div>
        )}

        <form onSubmit={handleImportSubmit} className="space-y-4">
          <div className="grid md:grid-cols-2 gap-3.5">
            <div>
              <FieldLabel htmlFor="cv-file">Chọn file báo cáo CSV *</FieldLabel>
              <input
                id="cv-file"
                type="file"
                accept=".csv,.tsv,.txt,text/csv"
                onChange={(e) => void handleFileSelected(e)}
                className="block w-full text-[12.5px] text-[var(--text-secondary)] file:mr-3 file:rounded-[8px] file:border file:border-[var(--border-subtle)] file:bg-[var(--bg-elevated)] file:px-3 file:py-1.5 file:text-[12.5px] file:font-semibold file:text-[var(--text-primary)] file:cursor-pointer"
              />
            </div>

            <div>
              <FieldLabel htmlFor="cv-source">
                Nguồn báo cáo (source) *
              </FieldLabel>
              <TextInput
                id="cv-source"
                required
                value={source}
                onChange={(e) => setSource(e.target.value)}
                placeholder="VD: shopee_don, accesstrade_click"
              />
            </div>
          </div>

          {previewing && (
            <div className="text-[12.5px] text-[var(--text-muted)] flex items-center gap-1.5">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang đọc cấu trúc
              cột từ file CSV...
            </div>
          )}

          {preview && (
            <div className="space-y-4 border-t border-[var(--border-subtle)] pt-3.5">
              <div className="grid md:grid-cols-3 gap-3">
                <div>
                  <FieldLabel htmlFor="cv-col-sub">Cột mã sub_id *</FieldLabel>
                  <SelectBox
                    id="cv-col-sub"
                    required
                    value={subIdCol}
                    onChange={(e) => setSubIdCol(e.target.value)}
                  >
                    <option value="">-- Chọn cột --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>

                <div>
                  <FieldLabel htmlFor="cv-col-date">
                    Cột ngày (tùy chọn)
                  </FieldLabel>
                  <SelectBox
                    id="cv-col-date"
                    value={dateCol}
                    onChange={(e) => setDateCol(e.target.value)}
                  >
                    <option value="">-- Không có cột ngày (nhập kỳ bên dưới) --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>

                <div>
                  <FieldLabel htmlFor="cv-col-comm">
                    Cột hoa hồng (tùy chọn)
                  </FieldLabel>
                  <SelectBox
                    id="cv-col-comm"
                    value={commissionCol}
                    onChange={(e) => setCommissionCol(e.target.value)}
                  >
                    <option value="">-- Bỏ qua --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>

                <div>
                  <FieldLabel htmlFor="cv-col-clicks">
                    Cột lượt click (tùy chọn)
                  </FieldLabel>
                  <SelectBox
                    id="cv-col-clicks"
                    value={clicksCol}
                    onChange={(e) => setClicksCol(e.target.value)}
                  >
                    <option value="">-- Bỏ qua --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>

                <div>
                  <FieldLabel htmlFor="cv-col-orders">
                    Cột số đơn (tùy chọn)
                  </FieldLabel>
                  <SelectBox
                    id="cv-col-orders"
                    value={ordersCol}
                    onChange={(e) => setOrdersCol(e.target.value)}
                  >
                    <option value="">-- Bỏ qua --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>

                <div>
                  <FieldLabel htmlFor="cv-col-rev">
                    Cột doanh thu (tùy chọn)
                  </FieldLabel>
                  <SelectBox
                    id="cv-col-rev"
                    value={revenueCol}
                    onChange={(e) => setRevenueCol(e.target.value)}
                  >
                    <option value="">-- Bỏ qua --</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </SelectBox>
                </div>
              </div>

              {!dateCol && (
                <div className="grid sm:grid-cols-2 gap-3">
                  <div>
                    <FieldLabel htmlFor="cv-p-start">
                      Từ ngày (period_start) *
                    </FieldLabel>
                    <TextInput
                      id="cv-p-start"
                      type="date"
                      required={!dateCol}
                      value={periodStart}
                      onChange={(e) => setPeriodStart(e.target.value)}
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="cv-p-end">
                      Đến ngày (period_end) *
                    </FieldLabel>
                    <TextInput
                      id="cv-p-end"
                      type="date"
                      required={!dateCol}
                      value={periodEnd}
                      onChange={(e) => setPeriodEnd(e.target.value)}
                    />
                  </div>
                </div>
              )}

              <label className="inline-flex items-center gap-2.5 text-[12.5px] text-[var(--text-primary)] cursor-pointer">
                <SwitchToggle
                  checked={eachRowIsOrder}
                  onCheckedChange={setEachRowIsOrder}
                  aria-label="Mỗi dòng là 1 đơn"
                />
                <span>
                  Mỗi dòng là 1 đơn hàng (dùng cho file chi tiết từng đơn không
                  có cột tổng số đơn)
                </span>
              </label>

              {preview.rows.length > 0 && (
                <div className="overflow-x-auto rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]">
                  <table className="w-full text-left text-[11.5px] border-collapse">
                    <thead>
                      <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                        {columns.map((col, idx) => (
                          <th key={`${col}-${idx}`} className="px-2.5 py-1.5">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {preview.rows.map((r, rIdx) => (
                        <tr key={rIdx}>
                          {r.map((cell, cIdx) => (
                            <td
                              key={cIdx}
                              className="px-2.5 py-1.5 text-[var(--text-secondary)] truncate max-w-[180px]"
                            >
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex justify-end">
                <Button type="submit" disabled={importing}>
                  {importing ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" /> Đang nhập dữ
                      liệu...
                    </>
                  ) : (
                    <>
                      <Upload className="w-4 h-4" /> Nhập báo cáo
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </form>

        {importResult && (
          <div
            role="status"
            className="rounded-[10px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-4 py-3 text-[12.5px] text-[var(--st-emerald-tx)] space-y-1"
          >
            <div className="flex items-center gap-1.5 font-semibold">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              Kết quả nhập báo cáo:
            </div>
            <div>
              Đã ghi <strong>{importResult.imported}</strong> nhóm dữ liệu •
              Khớp bài đăng của kênh: <strong>{importResult.matched}</strong> •
              Dòng bỏ qua (không có mã):{" "}
              <strong>{importResult.skipped_rows}</strong>
              {importResult.replaced > 0 && (
                <>
                  {" "}
                  • Đã thay thế <strong>{importResult.replaced}</strong> hàng cũ
                </>
              )}
            </div>
            {importResult.unmatched.length > 0 && (
              <div className="text-[12px]">
                Mã <code>sub_id</code> chưa tìm thấy bài đăng tương ứng trong
                kênh: <code>{importResult.unmatched.join(", ")}</code>
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
