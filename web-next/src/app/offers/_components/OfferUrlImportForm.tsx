"use client";

import React from "react";
import { Link2, Loader2, Sparkles } from "lucide-react";
import type { OfferKind } from "@/app/offers/types";
import { NETWORK_OPTIONS } from "@/app/offers/_components/offer-constants";
import { SectionHeading } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";

export function OfferUrlImportForm({
  importUrl,
  setImportUrl,
  importKind,
  setImportKind,
  importAffiliateUrl,
  setImportAffiliateUrl,
  importNetwork,
  setImportNetwork,
  importCommission,
  setImportCommission,
  importingUrl,
  onSubmit,
}: {
  importUrl: string;
  setImportUrl: (v: string) => void;
  importKind: OfferKind;
  setImportKind: (v: OfferKind) => void;
  importAffiliateUrl: string;
  setImportAffiliateUrl: (v: string) => void;
  importNetwork: string;
  setImportNetwork: (v: string) => void;
  importCommission: string;
  setImportCommission: (v: string) => void;
  importingUrl: boolean;
  onSubmit: (e: React.FormEvent) => void;
}) {
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <SectionHeading>
        <Link2 className="w-4 h-4 text-[var(--c-icon)]" /> Dán link sản phẩm để tự động tải ảnh &amp; bóc tách thông số
      </SectionHeading>
      <p className="text-[12.5px] text-[var(--text-secondary)]">
        Hệ thống tự đọc dữ liệu chuẩn JSON-LD / OpenGraph, tải tối đa 8 ảnh sản phẩm và dùng AI trích xuất USP trung thực từ trang. Nếu sàn TMĐT chặn đọc tự động bằng JavaScript, hãy chuyển sang tab <strong>Nhập tay</strong>.
      </p>

      <div className="grid md:grid-cols-3 gap-3.5">
        <div className="md:col-span-2">
          <FieldLabel htmlFor="imp-url">Dán link sản phẩm *</FieldLabel>
          <TextInput
            id="imp-url"
            required
            value={importUrl}
            onChange={(e) => setImportUrl(e.target.value)}
            placeholder="https://..."
          />
        </div>
        <div>
          <FieldLabel htmlFor="imp-kind">Loại hình khai thác *</FieldLabel>
          <SelectBox
            id="imp-kind"
            value={importKind}
            onChange={(e) => setImportKind(e.target.value as OfferKind)}
          >
            <option value="affiliate">Tiếp thị liên kết (Affiliate)</option>
            <option value="own">Sản phẩm của tôi (Own)</option>
          </SelectBox>
        </div>
      </div>

      <div className="grid md:grid-cols-3 gap-3.5">
        <div>
          <FieldLabel htmlFor="imp-aff-url">
            Link Affiliate (có mã của bạn){" "}
            {importKind === "affiliate" ? "*" : "(tùy chọn)"}
          </FieldLabel>
          <TextInput
            id="imp-aff-url"
            required={importKind === "affiliate"}
            value={importAffiliateUrl}
            onChange={(e) => setImportAffiliateUrl(e.target.value)}
            placeholder="https://shope.ee/..."
          />
          <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
            Thêm {"{sub_id}"} vào link (vd ...?sub_id={"{sub_id}"}) để đo hoa hồng theo từng video.
          </p>
        </div>
        <div>
          <FieldLabel htmlFor="imp-net">Sàn / Mạng lưới</FieldLabel>
          <SelectBox
            id="imp-net"
            value={importNetwork}
            onChange={(e) => setImportNetwork(e.target.value)}
          >
            {NETWORK_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </SelectBox>
        </div>
        <div>
          <FieldLabel htmlFor="imp-comm">Hoa hồng dự kiến (0–100%)</FieldLabel>
          <TextInput
            id="imp-comm"
            type="number"
            min={0}
            max={100}
            step="any"
            value={importCommission}
            onChange={(e) => setImportCommission(e.target.value)}
            placeholder="VD: 12.5"
          />
        </div>
      </div>

      <Button type="submit" disabled={importingUrl}>
        {importingUrl ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" /> Đang tải trang &amp; phân tích...
          </>
        ) : (
          <>
            <Sparkles className="w-4 h-4" /> Nhập Offer từ Link
          </>
        )}
      </Button>
    </form>
  );
}
