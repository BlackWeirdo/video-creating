"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ExternalLink,
  FileText,
  Link2,
  Loader2,
  PauseCircle,
  Pencil,
  PlayCircle,
  Plus,
  Sparkles,
  Tag,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { Offer, OfferKind, OfferStatus } from "@/app/offers/types";
import {
  ProductImagesManager,
  StagedProductImagePicker,
  uploadProductImageFiles,
} from "@/app/products/ProductImagesControl";
import { PageHeader } from "@/components/vc/PageHeader";
import { OfferScoutSection } from "@/app/offers/OfferScoutSection";
import { EmptyState } from "@/components/vc/StatCard";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  SwitchToggle,
  TextareaBox,
  TextInput,
} from "@/components/ui/form-controls";
import {
  ModalDialog,
  TabPanel,
  TabsBar,
  TabsRoot,
  TabTrigger,
} from "@/components/ui/overlays";

const NETWORK_OPTIONS = [
  { value: "", label: "Tự bán / Không qua sàn" },
  { value: "shopee", label: "Shopee Affiliate" },
  { value: "tiktok_shop", label: "TikTok Shop" },
  { value: "lazada", label: "Lazada" },
  { value: "accesstrade", label: "Accesstrade" },
  { value: "other", label: "Mạng lưới khác" },
];

const STATUS_LABELS: Record<OfferStatus, string> = {
  active: "Đang hoạt động",
  paused: "Tạm dừng",
  expired: "Đã hết hạn",
};

function splitLines(val: string): string[] {
  return val
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function OffersPage() {
  const { activeWorkspaceId } = useWorkspace();

  const [showInactive, setShowInactive] = useState(true);
  const [intakeTab, setIntakeTab] = useState("url");
  const [intakeWarnings, setIntakeWarnings] = useState<string[]>([]);

  // Tab 1: Import from URL state
  const [importUrl, setImportUrl] = useState("");
  const [importKind, setImportKind] = useState<OfferKind>("affiliate");
  const [importAffiliateUrl, setImportAffiliateUrl] = useState("");
  const [importNetwork, setImportNetwork] = useState("shopee");
  const [importCommission, setImportCommission] = useState("");
  const [importingUrl, setImportingUrl] = useState(false);

  // Tab 2: Manual / Pasted description state & Edit state
  const [editingId, setEditingId] = useState<number | null>(null);
  const [pastedDescription, setPastedDescription] = useState("");
  const [importingText, setImportingText] = useState(false);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<OfferKind>("own");
  const [material, setMaterial] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [affiliateUrl, setAffiliateUrl] = useState("");
  const [network, setNetwork] = useState("");
  const [price, setPrice] = useState("");
  const [currency, setCurrency] = useState("VND");
  const [commissionPct, setCommissionPct] = useState("");
  const [uspLines, setUspLines] = useState("");
  const [painsLines, setPainsLines] = useState("");
  const [personasLines, setPersonasLines] = useState("");
  const [objectionsLines, setObjectionsLines] = useState("");
  const [cta, setCta] = useState("");
  const [complianceNotes, setComplianceNotes] = useState("");
  const [stagedFiles, setStagedFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Offer | null>(null);

  const { data, error: err, setError: setErr, reload: load } = useApiQuery<
    Offer[]
  >(
    async (signal) => {
      const res = await apiFetch<{ offers: Offer[] }>(
        `/api/v1/offers?workspace_id=${activeWorkspaceId}&include_inactive=${showInactive ? "true" : "false"}`,
        { signal }
      );
      return res.offers || [];
    },
    [activeWorkspaceId, showInactive],
    { fallbackError: "Không thể tải danh sách Offer" }
  );

  const offers = data || [];

  const resetForm = () => {
    setEditingId(null);
    setPastedDescription("");
    setName("");
    setKind("own");
    setMaterial("");
    setSourceUrl("");
    setAffiliateUrl("");
    setNetwork("");
    setPrice("");
    setCurrency("VND");
    setCommissionPct("");
    setUspLines("");
    setPainsLines("");
    setPersonasLines("");
    setObjectionsLines("");
    setCta("");
    setComplianceNotes("");
    setStagedFiles([]);
  };

  const startEdit = (offer: Offer) => {
    setEditingId(offer.id);
    setIntakeTab("manual");
    setName(offer.name || offer.product?.name || "");
    setKind(offer.kind);
    setMaterial(offer.product?.material || "");
    setSourceUrl(offer.source_url || "");
    setAffiliateUrl(offer.affiliate_url || "");
    setNetwork(offer.network || "");
    setPrice(
      offer.price !== null && offer.price !== undefined ? String(offer.price) : ""
    );
    setCurrency(offer.currency || "VND");
    setCommissionPct(
      offer.commission_pct !== null && offer.commission_pct !== undefined
        ? String(offer.commission_pct)
        : ""
    );
    setUspLines((offer.profile?.usp || []).join("\n"));
    setPainsLines((offer.profile?.pains || []).join("\n"));
    setPersonasLines((offer.profile?.personas || []).join("\n"));
    setObjectionsLines((offer.profile?.objections || []).join("\n"));
    setCta(offer.profile?.cta || "");
    setComplianceNotes(offer.profile?.compliance_notes || "");
    setStagedFiles([]);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleImportFromUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setIntakeWarnings([]);
    setImportingUrl(true);
    try {
      const res = await apiFetch<{ offer: Offer; warnings: string[] }>(
        "/api/v1/offers/import-url",
        {
          method: "POST",
          body: JSON.stringify({
            workspace_id: activeWorkspaceId,
            url: importUrl.trim(),
            kind: importKind,
            affiliate_url: importAffiliateUrl.trim(),
            network: importNetwork,
            commission_pct:
              importCommission.trim() === ""
                ? null
                : Number(importCommission.trim()),
          }),
        }
      );
      setImportUrl("");
      setImportAffiliateUrl("");
      setImportCommission("");
      setIntakeWarnings(res.warnings || []);
      toast.success(`Đã nhập Offer "${res.offer?.name || ""}" từ liên kết.`);
      await load();
    } catch (e2) {
      const m =
        e2 instanceof Error ? e2.message : "Không thể nhập Offer từ đường link";
      setErr(m);
      toast.error(m);
    } finally {
      setImportingUrl(false);
    }
  };

  const handleImportFromText = async () => {
    setErr("");
    setIntakeWarnings([]);
    if (!name.trim() || !pastedDescription.trim()) {
      const m = "Vui lòng nhập Tên sản phẩm và Dán mô tả chi tiết trước khi nhờ AI bóc tách.";
      setErr(m);
      toast.error(m);
      return;
    }
    if (kind === "affiliate" && !affiliateUrl.trim()) {
      const m = "Offer affiliate cần link affiliate (link có mã của bạn); vui lòng điền ô Link Affiliate bên dưới.";
      setErr(m);
      toast.error(m);
      return;
    }
    setImportingText(true);
    try {
      const res = await apiFetch<{ offer: Offer; warnings: string[] }>(
        "/api/v1/offers/import-text",
        {
          method: "POST",
          body: JSON.stringify({
            workspace_id: activeWorkspaceId,
            name: name.trim(),
            description: pastedDescription.trim(),
            kind,
            source_url: sourceUrl.trim(),
            affiliate_url: affiliateUrl.trim(),
            network,
            price: price.trim() === "" ? null : Number(price.trim()),
            currency: currency.trim() || "VND",
            commission_pct:
              commissionPct.trim() === "" ? null : Number(commissionPct.trim()),
          }),
        }
      );
      const newProdId = res.offer?.product_id;
      let uploadedCount = 0;
      if (newProdId && stagedFiles.length > 0) {
        uploadedCount = await uploadProductImageFiles(
          newProdId,
          stagedFiles,
          0
        );
      }
      setIntakeWarnings(
        uploadedCount > 0 ? [] : res.warnings || []
      );
      resetForm();
      toast.success(
        uploadedCount > 0
          ? `AI đã tạo Offer kèm ${uploadedCount} ảnh tham chiếu.`
          : `AI đã bóc tách mô tả và tạo Offer "${res.offer?.name || ""}".`
      );
      await load();
    } catch (e2) {
      const m =
        e2 instanceof Error ? e2.message : "Không thể tạo Offer từ mô tả dán tay";
      setErr(m);
      toast.error(m);
    } finally {
      setImportingText(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setIntakeWarnings([]);
    setSubmitting(true);
    try {
      const payload = {
        name: name.trim(),
        kind,
        material: material.trim(),
        source_url: sourceUrl.trim(),
        affiliate_url: affiliateUrl.trim(),
        network,
        price: price.trim() === "" ? null : Number(price.trim()),
        currency: currency.trim() || "VND",
        commission_pct:
          commissionPct.trim() === "" ? null : Number(commissionPct.trim()),
        profile: {
          usp: splitLines(uspLines),
          pains: splitLines(painsLines),
          personas: splitLines(personasLines),
          objections: splitLines(objectionsLines),
          cta: cta.trim(),
          compliance_notes: complianceNotes.trim(),
        },
      };

      if (editingId !== null) {
        await apiFetch<{ offer: Offer }>(`/api/v1/offers/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        toast.success(`Đã cập nhật Offer "${payload.name}".`);
      } else {
        const res = await apiFetch<{ offer: Offer }>("/api/v1/offers", {
          method: "POST",
          body: JSON.stringify({
            workspace_id: activeWorkspaceId,
            ...payload,
          }),
        });
        const newProdId = res.offer?.product_id;
        let uploadedCount = 0;
        if (newProdId && stagedFiles.length > 0) {
          uploadedCount = await uploadProductImageFiles(
            newProdId,
            stagedFiles,
            0
          );
        }
        toast.success(
          uploadedCount > 0
            ? `Đã tạo Offer kèm ${uploadedCount} ảnh sản phẩm.`
            : "Đã tạo Offer mới và đồng bộ vào danh mục sản phẩm."
        );
      }

      resetForm();
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể lưu Offer";
      setErr(m);
      toast.error(m);
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async (offer: Offer) => {
    setErr("");
    const nextStatus: OfferStatus =
      offer.status === "active" ? "paused" : "active";
    try {
      await apiFetch(`/api/v1/offers/${offer.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      toast.success(
        nextStatus === "active"
          ? `Đã kích hoạt lại "${offer.name}".`
          : `Đã tạm dừng "${offer.name}".`
      );
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể đổi trạng thái Offer";
      setErr(m);
      toast.error(m);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      const res = await apiFetch<{ outcome: string }>(
        `/api/v1/offers/${deleteTarget.id}`,
        { method: "DELETE" }
      );
      toast.success(
        res.outcome === "expired"
          ? `Offer "${deleteTarget.name}" đang gắn với chiến dịch/đề xuất nên đã chuyển sang Đã hết hạn.`
          : `Đã xóa Offer "${deleteTarget.name}" (hồ sơ sản phẩm gốc vẫn được giữ nguyên).`
      );
      if (editingId === deleteTarget.id) {
        resetForm();
      }
      setDeleteTarget(null);
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể xóa Offer";
      setErr(m);
      toast.error(m);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        icon={<Tag className="w-5 h-5" />}
        title="Offer & Liên Kết Khai Thác Doanh Thu"
        badges={
          <Badge tone="cluster" className="tabular-nums">
            {offers.length} offer
          </Badge>
        }
        description="Nhập tự động sản phẩm từ link bán hàng hoặc dán mô tả để AI rút trích USP, nỗi đau khách hàng và ảnh tham chiếu chuẩn xác."
        actions={
          <label className="inline-flex items-center gap-2 text-[12.5px] text-[var(--text-secondary)]">
            <SwitchToggle
              checked={showInactive}
              onCheckedChange={setShowInactive}
              aria-label="Hiện cả Offer tạm dừng và hết hạn"
            />
            Hiện cả Tạm dừng / Hết hạn
          </label>
        }
      />

      {err && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {err}
        </div>
      )}

      <OfferScoutSection
        workspaceId={activeWorkspaceId}
        onOfferCreated={async () => {
          await load();
        }}
      />

      {intakeWarnings.length > 0 && (
        <div
          role="status"
          className="rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-3 text-[13px] text-[var(--st-amber-tx)] space-y-1"
        >
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            Lưu ý sau khi nhập Offer:
          </div>
          <ul className="list-disc pl-5 space-y-0.5 text-[12.5px]">
            {intakeWarnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <Card tinted className="space-y-4">
        {editingId !== null ? (
          <div className="flex items-center justify-between gap-2">
            <SectionHeading>
              <Pencil className="w-4 h-4 text-[var(--c-icon)]" /> Chỉnh sửa Offer #
              {editingId}
            </SectionHeading>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={resetForm}
            >
              Hủy chỉnh sửa
            </Button>
          </div>
        ) : (
          <TabsRoot
            value={intakeTab}
            onValueChange={setIntakeTab}
            className="space-y-4"
          >
            <TabsBar aria-label="Phương thức thêm Offer">
              <TabTrigger value="url">
                <Link2 className="w-4 h-4" /> Dán link sản phẩm
              </TabTrigger>
              <TabTrigger value="manual">
                <FileText className="w-4 h-4" /> Nhập tay
              </TabTrigger>
            </TabsBar>

            <TabPanel value="url">
              <form onSubmit={handleImportFromUrl} className="space-y-4">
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
            </TabPanel>

            <TabPanel value="manual">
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
                    onClick={() => void handleImportFromText()}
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
            </TabPanel>
          </TabsRoot>
        )}

        {(editingId !== null || intakeTab === "manual") && (
          <form onSubmit={handleSubmit} className="space-y-4">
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
              <div>
                <FieldLabel htmlFor="of-src-url">Link trang sản phẩm gốc</FieldLabel>
                <TextInput
                  id="of-src-url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://..."
                />
              </div>
              <div>
                <FieldLabel htmlFor="of-mat">Chất liệu / Thành phần chính</FieldLabel>
                <TextInput
                  id="of-mat"
                  value={material}
                  onChange={(e) => setMaterial(e.target.value)}
                  placeholder="VD: Thép không gỉ 304, nhựa BPA-free"
                />
              </div>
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
              <div>
                <FieldLabel htmlFor="of-cta">Lời kêu gọi hành động (CTA)</FieldLabel>
                <TextInput
                  id="of-cta"
                  value={cta}
                  onChange={(e) => setCta(e.target.value)}
                  placeholder="VD: Nhấn vào giỏ hàng góc trái để xem ưu đãi hôm nay"
                />
              </div>
              <div>
                <FieldLabel htmlFor="of-comp">Lưu ý tuân thủ / Từ cấm</FieldLabel>
                <TextInput
                  id="of-comp"
                  value={complianceNotes}
                  onChange={(e) => setComplianceNotes(e.target.value)}
                  placeholder="VD: Không cam kết chữa bệnh, nêu rõ công dụng hỗ trợ"
                />
              </div>
            </div>

            {editingId === null && (
              <StagedProductImagePicker
                inputId="of-new-images"
                stagedFiles={stagedFiles}
                onChangeStagedFiles={setStagedFiles}
              />
            )}

            <Button type="submit" disabled={submitting || importingText}>
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" /> Đang lưu...
                </>
              ) : editingId !== null ? (
                "Lưu Cập Nhật Offer"
              ) : (
                "Lưu Offer Thủ Công"
              )}
            </Button>
          </form>
        )}
      </Card>

      {offers.length === 0 ? (
        <EmptyState
          icon={<Tag className="w-5 h-5" />}
          title="Chưa có Offer nào trong kênh này"
          description="Dán link sản phẩm hoặc nhập tay ở khung trên để sẵn sàng đưa vào Chiến dịch tự động."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {offers.map((offer) => {
            const statusTone =
              offer.status === "active"
                ? "emerald"
                : offer.status === "paused"
                  ? "amber"
                  : "neutral";
            return (
              <Card key={offer.id} className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="space-y-1">
                    <h3 className="text-[15px] font-bold text-[var(--text-primary)]">
                      {offer.name || offer.product?.name || `Offer #${offer.id}`}
                    </h3>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone="cluster">
                        {offer.kind === "affiliate" ? "Affiliate" : "Sản phẩm riêng"}
                      </Badge>
                      <Badge tone={statusTone}>{STATUS_LABELS[offer.status]}</Badge>
                      {offer.network && (
                        <Badge tone="neutral">{offer.network}</Badge>
                      )}
                      {offer.kind === "affiliate" && offer.attributable === false && (
                        <Badge tone="amber">Chưa đo được theo video</Badge>
                      )}
                      {offer.checked_at && offer.check?.status === "ok" && (
                        <Badge tone="emerald">Đã kiểm</Badge>
                      )}
                      {offer.checked_at && offer.check?.status === "unverified" && (
                        <Badge tone="neutral">Chưa kiểm được</Badge>
                      )}
                      {offer.checked_at && offer.check?.status === "blocked" && (
                        <Badge tone="rose">
                          Bị giữ: {offer.check.reason || "không đạt kiểm tra"}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <Button
                      type="button"
                      size="icon"
                      variant="ghost"
                      aria-label={`Chỉnh sửa ${offer.name}`}
                      onClick={() => startEdit(offer)}
                    >
                      <Pencil className="w-4 h-4 text-[var(--text-secondary)]" />
                    </Button>
                    {offer.status !== "expired" && (
                      <Button
                        type="button"
                        size="icon"
                        variant="ghost"
                        aria-label={
                          offer.status === "active"
                            ? `Tạm dừng ${offer.name}`
                            : `Kích hoạt ${offer.name}`
                        }
                        onClick={() => void handleToggleStatus(offer)}
                      >
                        {offer.status === "active" ? (
                          <PauseCircle className="w-4 h-4 text-[var(--st-amber-tx)]" />
                        ) : (
                          <PlayCircle className="w-4 h-4 text-[var(--c-icon)]" />
                        )}
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="icon"
                      variant="ghost"
                      aria-label={`Xóa ${offer.name}`}
                      onClick={() => setDeleteTarget(offer)}
                    >
                      <Trash2 className="w-4 h-4 text-[var(--st-rose-tx)]" />
                    </Button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 text-[12.5px] text-[var(--text-secondary)]">
                  {offer.price !== null && offer.price !== undefined && (
                    <div>
                      <span className="text-[var(--text-muted)]">Giá: </span>
                      <strong className="tabular-nums">
                        {offer.price.toLocaleString("vi-VN")} {offer.currency}
                      </strong>
                    </div>
                  )}
                  {offer.commission_pct !== null &&
                    offer.commission_pct !== undefined && (
                      <div>
                        <span className="text-[var(--text-muted)]">Hoa hồng: </span>
                        <strong className="tabular-nums">
                          {offer.commission_pct}%
                        </strong>
                      </div>
                    )}
                </div>

                {offer.checked_at && (
                  <div className="text-[11.5px] text-[var(--text-muted)]">
                    Kiểm trước đăng:{" "}
                    <span className="tabular-nums">
                      {new Date(offer.checked_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                )}

                {(offer.affiliate_url || offer.source_url) && (
                  <div className="flex flex-wrap gap-3 text-[12px]">
                    {offer.affiliate_url && (
                      <a
                        href={offer.affiliate_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[var(--c-icon)] hover:underline truncate max-w-full"
                      >
                        <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                        Link Affiliate
                      </a>
                    )}
                    {offer.source_url && (
                      <a
                        href={offer.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:underline truncate max-w-full"
                      >
                        <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                        Trang gốc
                      </a>
                    )}
                  </div>
                )}

                {offer.profile?.usp && offer.profile.usp.length > 0 && (
                  <div className="text-[12px] text-[var(--text-secondary)] space-y-1">
                    <div className="font-semibold text-[var(--text-muted)]">
                      USP chính:
                    </div>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {offer.profile.usp.slice(0, 3).map((u, idx) => (
                        <li key={idx}>{u}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {offer.product && (
                  <ProductImagesManager
                    product={offer.product}
                    inputIdPrefix={`of-prd-upload-${offer.id}`}
                    onReload={load}
                    onError={setErr}
                  />
                )}
              </Card>
            );
          })}
        </div>
      )}

      <ModalDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(o) => {
          if (!o) setDeleteTarget(null);
        }}
        title="Xóa Offer"
        description={
          deleteTarget
            ? `Bạn có chắc muốn xóa Offer "${deleteTarget.name}"? Hồ sơ Sản phẩm & ảnh tham chiếu gốc vẫn được giữ an toàn cho các video cũ.`
            : ""
        }
      >
        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="secondary"
            onClick={() => setDeleteTarget(null)}
          >
            Hủy
          </Button>
          <Button
            type="button"
            variant="danger"
            onClick={() => void confirmDelete()}
          >
            Xác nhận xóa
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
