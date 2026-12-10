"use client";

import React, { useState } from "react";
import { AlertTriangle, FileText, Link2, Pencil, Tag } from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { Offer, OfferKind, OfferStatus } from "@/app/offers/types";
import { splitLines } from "@/app/offers/_components/offer-constants";
import {
  OfferManualForm,
  OfferPastedTextBox,
} from "@/app/offers/_components/OfferManualForm";
import { OfferUrlImportForm } from "@/app/offers/_components/OfferUrlImportForm";
import { OffersGrid } from "@/app/offers/_components/OffersGrid";
import {
  ConfirmDeleteDialog,
  FormErrorBanner,
} from "@/app/products/CatalogFormBlocks";
import { uploadProductImageFiles } from "@/app/products/ProductImagesControl";
import { PageHeader } from "@/components/vc/PageHeader";
import { OfferScoutSection } from "@/app/offers/OfferScoutSection";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SwitchToggle } from "@/components/ui/form-controls";
import {
  TabPanel,
  TabsBar,
  TabsRoot,
  TabTrigger,
} from "@/components/ui/overlays";

export default function OffersPage() {
  const { activeWorkspaceId } = useWorkspace();

  const [showInactive, setShowInactive] = useState(true);
  const [intakeTab, setIntakeTab] = useState("url");
  const [intakeWarnings, setIntakeWarnings] = useState<string[]>([]);

  const [importUrl, setImportUrl] = useState("");
  const [importKind, setImportKind] = useState<OfferKind>("affiliate");
  const [importAffiliateUrl, setImportAffiliateUrl] = useState("");
  const [importNetwork, setImportNetwork] = useState("shopee");
  const [importCommission, setImportCommission] = useState("");
  const [importingUrl, setImportingUrl] = useState(false);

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

      <FormErrorBanner message={err} />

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
              <OfferUrlImportForm
                importUrl={importUrl}
                setImportUrl={setImportUrl}
                importKind={importKind}
                setImportKind={setImportKind}
                importAffiliateUrl={importAffiliateUrl}
                setImportAffiliateUrl={setImportAffiliateUrl}
                importNetwork={importNetwork}
                setImportNetwork={setImportNetwork}
                importCommission={importCommission}
                setImportCommission={setImportCommission}
                importingUrl={importingUrl}
                onSubmit={handleImportFromUrl}
              />
            </TabPanel>

            <TabPanel value="manual">
              <OfferPastedTextBox
                pastedDescription={pastedDescription}
                setPastedDescription={setPastedDescription}
                importingText={importingText}
                submitting={submitting}
                onImportFromText={handleImportFromText}
              />
            </TabPanel>
          </TabsRoot>
        )}

        {(editingId !== null || intakeTab === "manual") && (
          <OfferManualForm
            editingId={editingId}
            name={name}
            setName={setName}
            kind={kind}
            setKind={setKind}
            network={network}
            setNetwork={setNetwork}
            price={price}
            setPrice={setPrice}
            currency={currency}
            setCurrency={setCurrency}
            commissionPct={commissionPct}
            setCommissionPct={setCommissionPct}
            affiliateUrl={affiliateUrl}
            setAffiliateUrl={setAffiliateUrl}
            sourceUrl={sourceUrl}
            setSourceUrl={setSourceUrl}
            material={material}
            setMaterial={setMaterial}
            uspLines={uspLines}
            setUspLines={setUspLines}
            painsLines={painsLines}
            setPainsLines={setPainsLines}
            personasLines={personasLines}
            setPersonasLines={setPersonasLines}
            objectionsLines={objectionsLines}
            setObjectionsLines={setObjectionsLines}
            cta={cta}
            setCta={setCta}
            complianceNotes={complianceNotes}
            setComplianceNotes={setComplianceNotes}
            stagedFiles={stagedFiles}
            setStagedFiles={setStagedFiles}
            submitting={submitting}
            importingText={importingText}
            onSubmit={handleSubmit}
          />
        )}
      </Card>

      <OffersGrid
        offers={offers}
        onEdit={startEdit}
        onToggleStatus={handleToggleStatus}
        onRequestDelete={setDeleteTarget}
        onReload={async () => {
          await load();
        }}
        onError={setErr}
      />

      <ConfirmDeleteDialog
        open={Boolean(deleteTarget)}
        title="Xóa Offer"
        description={
          deleteTarget
            ? `Bạn có chắc muốn xóa Offer "${deleteTarget.name}"? Hồ sơ Sản phẩm & ảnh tham chiếu gốc vẫn được giữ an toàn cho các video cũ.`
            : ""
        }
        confirmLabel="Xác nhận xóa"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
}
