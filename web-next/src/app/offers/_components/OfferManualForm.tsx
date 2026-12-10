"use client";

import React from "react";
import { Loader2, Plus, Sparkles } from "lucide-react";
import type { OfferKind } from "@/app/offers/types";
import { NETWORK_OPTIONS } from "@/app/offers/_components/offer-constants";
import {
  CatalogTextField,
  SaveSubmitButton,
} from "@/app/products/CatalogFormBlocks";
import { StagedProductImagePicker } from "@/app/products/ProductImagesControl";
import { SectionHeading } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  TextareaBox,
  TextInput,
} from "@/components/ui/form-controls";

export function OfferPastedTextBox({
  pastedDescription,
  setPastedDescription,
  importingText,
  submitting,
  onImportFromText,
}: {
  pastedDescription: string;
  setPastedDescription: (v: string) => void;
  importingText: boolean;
  submitting: boolean;
  onImportFromText: () => Promise<void>;
}) {
  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 mb-4 space-y-2.5">
      <div className="text-[13px] font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
        <Sparkles className="w-4 h-4 text-[var(--c-icon)]" /> Đường dự phòng nhanh: Dán nguyên đoạn mô tả trên sàn để AI tự điền
      </div>
      <TextareaBox
        id="of-pasted-desc"
        rows={3}
        value={pastedDescription}
        onChange={(e) => setPastedDescription(e.target.value)}
        placeholder="Dán toàn bộ mô tả sản phẩm copy từ Shopee / TikTok Shop vào đây (nhập kèm Tên sản phẩm & Link Affiliate bên dưới rồi bấm nút Tạo nhanh bằng AI)..."
      />
      <div className="flex justify-end">
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={importingText || submitting}
          onClick={() => void onImportFromText()}
        >
          {importingText ? (
            <>
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang bóc tách bằng AI...
            </>
          ) : (
            <>
              <Sparkles className="w-3.5 h-3.5" /> Tạo nhanh bằng AI từ mô tả dán tay
            </>
          )}
        </Button>
      </div>
    </div>
  );
}

export function OfferManualForm({
  editingId,
  name,
  setName,
  kind,
  setKind,
  network,
  setNetwork,
  price,
  setPrice,
  currency,
  setCurrency,
  commissionPct,
  setCommissionPct,
  affiliateUrl,
  setAffiliateUrl,
  sourceUrl,
  setSourceUrl,
  material,
  setMaterial,
  uspLines,
  setUspLines,
  painsLines,
  setPainsLines,
  personasLines,
  setPersonasLines,
  objectionsLines,
  setObjectionsLines,
  cta,
  setCta,
  complianceNotes,
  setComplianceNotes,
  stagedFiles,
  setStagedFiles,
  submitting,
  importingText,
  onSubmit,
}: {
  editingId: number | null;
  name: string;
  setName: (v: string) => void;
  kind: OfferKind;
  setKind: (v: OfferKind) => void;
  network: string;
  setNetwork: (v: string) => void;
  price: string;
  setPrice: (v: string) => void;
  currency: string;
  setCurrency: (v: string) => void;
  commissionPct: string;
  setCommissionPct: (v: string) => void;
  affiliateUrl: string;
  setAffiliateUrl: (v: string) => void;
  sourceUrl: string;
  setSourceUrl: (v: string) => void;
  material: string;
  setMaterial: (v: string) => void;
  uspLines: string;
  setUspLines: (v: string) => void;
  painsLines: string;
  setPainsLines: (v: string) => void;
  personasLines: string;
  setPersonasLines: (v: string) => void;
  objectionsLines: string;
  setObjectionsLines: (v: string) => void;
  cta: string;
  setCta: (v: string) => void;
  complianceNotes: string;
  setComplianceNotes: (v: string) => void;
  stagedFiles: File[];
  setStagedFiles: React.Dispatch<React.SetStateAction<File[]>>;
  submitting: boolean;
  importingText: boolean;
  onSubmit: (e: React.FormEvent) => void;
}) {
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      {editingId === null && (
        <SectionHeading>
          <Plus className="w-4 h-4 text-[var(--c-icon)]" /> Thông tin chi tiết Offer
        </SectionHeading>
      )}

      <div className="grid md:grid-cols-3 gap-3.5">
        <div className="md:col-span-2">
          <FieldLabel htmlFor="of-name">Tên sản phẩm / Offer *</FieldLabel>
          <TextInput
            id="of-name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="VD: Máy pha cà phê mini cầm tay Nanopresso"
          />
        </div>
        <div>
          <FieldLabel htmlFor="of-kind">Loại hình khai thác *</FieldLabel>
          <SelectBox
            id="of-kind"
            value={kind}
            onChange={(e) => setKind(e.target.value as OfferKind)}
          >
            <option value="own">Sản phẩm của tôi (Own)</option>
            <option value="affiliate">Tiếp thị liên kết (Affiliate)</option>
          </SelectBox>
        </div>
      </div>

      <div className="grid md:grid-cols-3 gap-3.5">
        <div>
          <FieldLabel htmlFor="of-network">Sàn / Mạng lưới</FieldLabel>
          <SelectBox
            id="of-network"
            value={network}
            onChange={(e) => setNetwork(e.target.value)}
          >
            {NETWORK_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </SelectBox>
        </div>
        <div>
          <FieldLabel htmlFor="of-price">Giá bán</FieldLabel>
          <div className="flex gap-2">
            <TextInput
              id="of-price"
              type="number"
              min={0}
              step="any"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              placeholder="VD: 259000"
            />
            <TextInput
              aria-label="Đơn vị tiền tệ"
              className="w-24 shrink-0"
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
            />
          </div>
        </div>
        <div>
          <FieldLabel htmlFor="of-comm">Hoa hồng dự kiến (0–100%)</FieldLabel>
          <TextInput
            id="of-comm"
            type="number"
            min={0}
            max={100}
            step="any"
            value={commissionPct}
            onChange={(e) => setCommissionPct(e.target.value)}
            placeholder="VD: 12.5"
          />
        </div>
      </div>

      <div className="grid md:grid-cols-3 gap-3.5">
        <div>
          <FieldLabel htmlFor="of-aff-url">
            Link Affiliate {kind === "affiliate" ? "*" : "(tùy chọn)"}
          </FieldLabel>
          <TextInput
            id="of-aff-url"
            required={kind === "affiliate"}
            value={affiliateUrl}
            onChange={(e) => setAffiliateUrl(e.target.value)}
            placeholder="https://shope.ee/..."
          />
          <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
            Thêm {"{sub_id}"} vào link (vd ...?sub_id={"{sub_id}"}) để đo hoa hồng theo từng video.
          </p>
        </div>
        <CatalogTextField
          id="of-src-url"
          label="Link trang sản phẩm gốc"
          value={sourceUrl}
          onChange={setSourceUrl}
          placeholder="https://..."
        />
        <CatalogTextField
          id="of-mat"
          label="Chất liệu / Thành phần chính"
          value={material}
          onChange={setMaterial}
          placeholder="VD: Thép không gỉ 304, nhựa BPA-free"
        />
      </div>

      <div className="grid md:grid-cols-2 gap-3.5">
        <div>
          <FieldLabel htmlFor="of-usp">
            Điểm mạnh nổi bật — USP (mỗi dòng 1 ý)
          </FieldLabel>
          <TextareaBox
            id="of-usp"
            rows={2}
            value={uspLines}
            onChange={(e) => setUspLines(e.target.value)}
            placeholder={"Áp suất ép 18 bar không cần điện\nNhỏ gọn 336g bỏ vừa balo"}
          />
        </div>
        <div>
          <FieldLabel htmlFor="of-pains">
            Nỗi đau khách hàng giải quyết được (mỗi dòng 1 ý)
          </FieldLabel>
          <TextareaBox
            id="of-pains"
            rows={2}
            value={painsLines}
            onChange={(e) => setPainsLines(e.target.value)}
            placeholder={"Đi công tác không có espresso ngon\nMáy pha văn phòng cồng kềnh khó rửa"}
          />
        </div>
        <div>
          <FieldLabel htmlFor="of-personas">
            Chân dung người mua (mỗi dòng 1 ý)
          </FieldLabel>
          <TextareaBox
            id="of-personas"
            rows={2}
            value={personasLines}
            onChange={(e) => setPersonasLines(e.target.value)}
            placeholder={"Dân văn phòng mê cà phê hạt\nNgười hay đi cắm trại, du lịch"}
          />
        </div>
        <div>
          <FieldLabel htmlFor="of-obj">
            Rào cản / Phản đối thường gặp (mỗi dòng 1 ý)
          </FieldLabel>
          <TextareaBox
            id="of-obj"
            rows={2}
            value={objectionsLines}
            onChange={(e) => setObjectionsLines(e.target.value)}
            placeholder={"Sợ bấm tay nặng\nSợ khó vệ sinh cối pha"}
          />
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-3.5">
        <CatalogTextField
          id="of-cta"
          label="Lời kêu gọi hành động (CTA)"
          value={cta}
          onChange={setCta}
          placeholder="VD: Nhấn vào giỏ hàng góc trái để xem ưu đãi hôm nay"
        />
        <CatalogTextField
          id="of-comp"
          label="Lưu ý tuân thủ / Từ cấm"
          value={complianceNotes}
          onChange={setComplianceNotes}
          placeholder="VD: Không cam kết chữa bệnh, nêu rõ công dụng hỗ trợ"
        />
      </div>

      {editingId === null && (
        <StagedProductImagePicker
          inputId="of-new-images"
          stagedFiles={stagedFiles}
          onChangeStagedFiles={setStagedFiles}
        />
      )}

      <SaveSubmitButton
        submitting={submitting}
        disabled={importingText}
        label={
          editingId !== null ? "Lưu Cập Nhật Offer" : "Lưu Offer Thủ Công"
        }
      />
    </form>
  );
}
