"use client";

import React, { useState } from "react";
import { FolderKanban, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { Product } from "@/app/products/types";
import {
  CatalogTextField,
  ConfirmDeleteDialog,
  FormErrorBanner,
  SaveSubmitButton,
} from "@/app/products/CatalogFormBlocks";
import {
  ProductImagesManager,
  StagedProductImagePicker,
  uploadProductImageFiles,
} from "@/app/products/ProductImagesControl";
import { PageHeader } from "@/components/vc/PageHeader";
import { EmptyState } from "@/components/vc/StatCard";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextareaBox } from "@/components/ui/form-controls";

const FACT_LABELS: Record<string, string> = {
  stone: "Đá / Chi tiết",
  size: "Kích thước",
  craftsmanship: "Chế tác",
  price: "Giá bán",
  notes: "Ghi chú",
};

export default function ProductsPage() {
  const { activeWorkspaceId } = useWorkspace();
  const [name, setName] = useState("");
  const [material, setMaterial] = useState("");
  const [stone, setStone] = useState("");
  const [size, setSize] = useState("");
  const [craftsmanship, setCraftsmanship] = useState("");
  const [price, setPrice] = useState("");
  const [notes, setNotes] = useState("");
  const [stagedFiles, setStagedFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null);

  const { data, error: err, setError: setErr, reload: load } = useApiQuery<
    Product[]
  >(
    async (signal) => {
      const res = await apiFetch<{ products: Product[] }>(
        `/api/v1/products?workspace_id=${activeWorkspaceId}`,
        { signal }
      );
      return res.products || [];
    },
    [activeWorkspaceId],
    { fallbackError: "Lỗi tải danh mục sản phẩm" }
  );

  const products = data || [];

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setSubmitting(true);
    try {
      const created = await apiFetch<{ product: Product }>("/api/v1/products", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspaceId,
          name,
          material,
          facts: { stone, size, craftsmanship, price, notes },
        }),
      });
      const newId = created.product?.id;
      let uploadedCount = 0;
      if (newId && stagedFiles.length > 0) {
        uploadedCount = await uploadProductImageFiles(newId, stagedFiles, 0);
      }
      setName("");
      setMaterial("");
      setStone("");
      setSize("");
      setCraftsmanship("");
      setPrice("");
      setNotes("");
      setStagedFiles([]);
      toast.success(
        uploadedCount > 0
          ? `Đã lưu sản phẩm kèm ${uploadedCount} ảnh tham chiếu.`
          : "Đã lưu sản phẩm & bộ dữ kiện chuẩn."
      );
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể thêm sản phẩm";
      setErr(m);
      toast.error(m);
    } finally {
      setSubmitting(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    await apiFetch(`/api/v1/products/${deleteTarget.id}`, { method: "DELETE" });
    toast.success(`Đã ẩn sản phẩm "${deleteTarget.name}".`);
    setDeleteTarget(null);
    await load();
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <PageHeader
        icon={<FolderKanban className="w-5 h-5" />}
        title="Sản phẩm & Bộ Dữ Kiện Xác Thực"
        badges={
          <Badge tone="cluster" className="tabular-nums">
            {products.length} sản phẩm
          </Badge>
        }
        description="Mọi thông số chất liệu, kích thước, giá niêm yết và ảnh tham chiếu tại đây là nguồn sự thật để AI viết lời thoại và giữ đúng ngoại hình sản phẩm."
      />

      <FormErrorBanner message={err} />

      <Card tinted>
        <form onSubmit={handleCreate} className="space-y-4">
          <SectionHeading>
            <Plus className="w-4 h-4 text-[var(--c-icon)]" /> Thêm Sản Phẩm Mới
          </SectionHeading>

          <div className="grid md:grid-cols-2 gap-3.5">
            <CatalogTextField
              id="prd-name"
              label="Tên sản phẩm *"
              required
              value={name}
              onChange={setName}
              placeholder="VD: Dây chuyền Bạc Hồ Điệp S925"
            />
            <CatalogTextField
              id="prd-mat"
              label="Chất liệu chính"
              value={material}
              onChange={setMaterial}
              placeholder="VD: Bạc S925 nguyên khối phủ bạch kim"
            />
            <CatalogTextField
              id="prd-stone"
              label="Đá / Chi tiết đính kèm"
              value={stone}
              onChange={setStone}
              placeholder="VD: Đá CZ 5A giác cắt kim cương"
            />
            <CatalogTextField
              id="prd-size"
              label="Kích thước / Trọng lượng"
              value={size}
              onChange={setSize}
              placeholder="VD: Dây 40+5cm • 3.8g"
            />
            <CatalogTextField
              id="prd-craft"
              label="Kỹ thuật chế tác"
              value={craftsmanship}
              onChange={setCraftsmanship}
              placeholder="VD: Đánh bóng gương thủ công"
            />
            <CatalogTextField
              id="prd-price"
              label="Giá bán niêm yết"
              value={price}
              onChange={setPrice}
              placeholder="VD: 389.000đ"
            />
          </div>

          <div>
            <FieldLabel htmlFor="prd-notes">
              Ghi chú bảo hành &amp; cam kết được phép nhắc trong video
            </FieldLabel>
            <TextareaBox
              id="prd-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="VD: Bảo hành làm sáng trọn đời, đổi trả 7 ngày..."
            />
          </div>

          <StagedProductImagePicker
            inputId="prd-new-images"
            stagedFiles={stagedFiles}
            onChangeStagedFiles={setStagedFiles}
          />

          <SaveSubmitButton submitting={submitting} label="Lưu Sản Phẩm" />
        </form>
      </Card>

      {products.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="w-5 h-5" />}
          title="Chưa có sản phẩm nào trong Workspace"
          description="Khai báo ít nhất 1 sản phẩm để AI viết kịch bản đúng thông số thật."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {products.map((p) => (
            <Card key={p.id} className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-[15px] font-bold text-[var(--text-primary)]">
                    {p.name}
                  </h3>
                  {p.material && (
                    <Badge tone="cluster" className="mt-1">
                      {p.material}
                    </Badge>
                  )}
                </div>
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  aria-label={`Xóa sản phẩm ${p.name}`}
                  onClick={() => setDeleteTarget(p)}
                >
                  <Trash2 className="w-4 h-4 text-[var(--st-rose-tx)]" />
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-2 pt-0.5 text-[12.5px]">
                {Object.entries(p.facts || {}).map(
                  ([k, v]) =>
                    v && (
                      <div
                        key={k}
                        className="truncate text-[var(--text-secondary)]"
                      >
                        <span className="text-[var(--text-muted)]">
                          {FACT_LABELS[k] || k}:{" "}
                        </span>
                        {v}
                      </div>
                    )
                )}
              </div>

              <ProductImagesManager
                product={p}
                inputIdPrefix="prd-upload"
                onReload={load}
                onError={setErr}
              />
            </Card>
          ))}
        </div>
      )}

      <ConfirmDeleteDialog
        open={Boolean(deleteTarget)}
        title="Ẩn sản phẩm khỏi danh mục"
        description={
          deleteTarget
            ? `Bạn có chắc muốn ẩn sản phẩm "${deleteTarget.name}" khỏi Workspace hiện tại không?`
            : ""
        }
        confirmLabel="Ẩn sản phẩm"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
}
