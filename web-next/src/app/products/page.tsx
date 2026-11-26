"use client";

import React, { useState } from "react";
import {
  FolderKanban,
  ImagePlus,
  Loader2,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { Product } from "@/app/products/types";
import { PageHeader } from "@/components/vc/PageHeader";
import { EmptyState } from "@/components/vc/StatCard";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextareaBox, TextInput } from "@/components/ui/form-controls";
import { ModalDialog } from "@/components/ui/overlays";

const MAX_PRODUCT_IMAGES = 8;
const ACCEPTED_IMAGE_TYPES = ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp";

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
  const [busyProductId, setBusyProductId] = useState<number | null>(null);
  const [dragOverId, setDragOverId] = useState<number | "create" | null>(null);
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

  const uploadProductFiles = async (
    productId: number,
    files: File[],
    currentCount: number
  ): Promise<number> => {
    const remaining = Math.max(0, MAX_PRODUCT_IMAGES - currentCount);
    if (remaining <= 0) {
      throw new Error(`Mỗi sản phẩm tối đa ${MAX_PRODUCT_IMAGES} ảnh tham chiếu.`);
    }
    const batch = files.slice(0, remaining);
    if (files.length > remaining) {
      toast.warning(
        `Chỉ tải ${remaining} ảnh đầu tiên (tối đa ${MAX_PRODUCT_IMAGES} ảnh/sản phẩm).`
      );
    }
    let uploaded = 0;
    for (const file of batch) {
      const form = new FormData();
      form.append("file", file);
      await apiFetch(`/api/v1/products/${productId}/images`, {
        method: "POST",
        body: form,
      });
      uploaded += 1;
    }
    return uploaded;
  };

  const addStagedFiles = (incoming: FileList | File[]) => {
    const list = Array.from(incoming);
    if (list.length === 0) return;
    setStagedFiles((prev) => {
      const next = [...prev, ...list];
      if (next.length > MAX_PRODUCT_IMAGES) {
        toast.warning(
          `Mỗi sản phẩm tối đa ${MAX_PRODUCT_IMAGES} ảnh tham chiếu.`
        );
        return next.slice(0, MAX_PRODUCT_IMAGES);
      }
      return next;
    });
  };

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
        uploadedCount = await uploadProductFiles(newId, stagedFiles, 0);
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

  const handleCardUpload = async (product: Product, files: FileList | File[]) => {
    const list = Array.from(files);
    if (list.length === 0) return;
    setErr("");
    setBusyProductId(product.id);
    try {
      const currentCount = (product.images || []).length;
      const uploaded = await uploadProductFiles(product.id, list, currentCount);
      toast.success(`Đã tải lên ${uploaded} ảnh cho "${product.name}".`);
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể tải ảnh sản phẩm";
      setErr(m);
      toast.error(m);
    } finally {
      setBusyProductId(null);
    }
  };

  const handleDeleteImage = async (product: Product, idx: number) => {
    setErr("");
    setBusyProductId(product.id);
    try {
      await apiFetch(`/api/v1/products/${product.id}/images/${idx}`, {
        method: "DELETE",
      });
      toast.success(`Đã xóa ảnh tham chiếu #${idx + 1}.`);
      await load();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể xóa ảnh sản phẩm";
      setErr(m);
      toast.error(m);
    } finally {
      setBusyProductId(null);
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

      {err && (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-2.5 text-[13px] text-[var(--st-rose-tx)]"
        >
          {err}
        </div>
      )}

      <Card tinted>
        <form onSubmit={handleCreate} className="space-y-4">
          <SectionHeading>
            <Plus className="w-4 h-4 text-[var(--c-icon)]" /> Thêm Sản Phẩm Mới
          </SectionHeading>

          <div className="grid md:grid-cols-2 gap-3.5">
            <div>
              <FieldLabel htmlFor="prd-name">Tên sản phẩm *</FieldLabel>
              <TextInput
                id="prd-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="VD: Dây chuyền Bạc Hồ Điệp S925"
              />
            </div>
            <div>
              <FieldLabel htmlFor="prd-mat">Chất liệu chính</FieldLabel>
              <TextInput
                id="prd-mat"
                value={material}
                onChange={(e) => setMaterial(e.target.value)}
                placeholder="VD: Bạc S925 nguyên khối phủ bạch kim"
              />
            </div>
            <div>
              <FieldLabel htmlFor="prd-stone">Đá / Chi tiết đính kèm</FieldLabel>
              <TextInput
                id="prd-stone"
                value={stone}
                onChange={(e) => setStone(e.target.value)}
                placeholder="VD: Đá CZ 5A giác cắt kim cương"
              />
            </div>
            <div>
              <FieldLabel htmlFor="prd-size">Kích thước / Trọng lượng</FieldLabel>
              <TextInput
                id="prd-size"
                value={size}
                onChange={(e) => setSize(e.target.value)}
                placeholder="VD: Dây 40+5cm • 3.8g"
              />
            </div>
            <div>
              <FieldLabel htmlFor="prd-craft">Kỹ thuật chế tác</FieldLabel>
              <TextInput
                id="prd-craft"
                value={craftsmanship}
                onChange={(e) => setCraftsmanship(e.target.value)}
                placeholder="VD: Đánh bóng gương thủ công"
              />
            </div>
            <div>
              <FieldLabel htmlFor="prd-price">Giá bán niêm yết</FieldLabel>
              <TextInput
                id="prd-price"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                placeholder="VD: 389.000đ"
              />
            </div>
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

          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <FieldLabel htmlFor="prd-new-images" className="mb-0">
                Ảnh tham chiếu sản phẩm ({stagedFiles.length}/{MAX_PRODUCT_IMAGES})
              </FieldLabel>
              <span className="text-[11.5px] text-[var(--text-muted)]">
                Hỗ trợ .jpg, .jpeg, .png, .webp (tối đa {MAX_PRODUCT_IMAGES} ảnh)
              </span>
            </div>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOverId("create");
              }}
              onDragLeave={() => setDragOverId(null)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOverId(null);
                if (e.dataTransfer.files?.length) {
                  addStagedFiles(e.dataTransfer.files);
                }
              }}
              className={`rounded-[10px] border border-dashed p-3 transition-colors ${
                dragOverId === "create"
                  ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12.5px] text-[var(--text-secondary)]">
                  Kéo thả ảnh thật của sản phẩm vào đây hoặc chọn từ máy tính
                </span>
                <label
                  htmlFor="prd-new-images"
                  className={`inline-flex items-center gap-1.5 rounded-[9px] border border-[var(--border-strong)] bg-[var(--bg-card)] px-3 py-1.5 text-[12.5px] font-semibold text-[var(--text-primary)] ${
                    stagedFiles.length >= MAX_PRODUCT_IMAGES
                      ? "opacity-50 pointer-events-none"
                      : "cursor-pointer hover:border-[var(--c-bd)]"
                  }`}
                >
                  <ImagePlus className="w-3.5 h-3.5 text-[var(--c-icon)]" />
                  Chọn ảnh
                </label>
                <input
                  id="prd-new-images"
                  type="file"
                  accept={ACCEPTED_IMAGE_TYPES}
                  multiple
                  disabled={stagedFiles.length >= MAX_PRODUCT_IMAGES}
                  className="sr-only"
                  onChange={(e) => {
                    if (e.target.files) {
                      addStagedFiles(e.target.files);
                      e.target.value = "";
                    }
                  }}
                />
              </div>

              {stagedFiles.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-2.5">
                  {stagedFiles.map((f, idx) => (
                    <span
                      key={`${f.name}-${idx}`}
                      className="inline-flex items-center gap-1.5 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-[12px] text-[var(--text-secondary)]"
                    >
                      <span className="max-w-[180px] truncate">{f.name}</span>
                      <button
                        type="button"
                        aria-label={`Bỏ ảnh ${f.name}`}
                        onClick={() =>
                          setStagedFiles((prev) =>
                            prev.filter((_, i) => i !== idx)
                          )
                        }
                        className="text-[var(--text-muted)] hover:text-[var(--st-rose-tx)] cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          <Button type="submit" disabled={submitting}>
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Đang lưu...
              </>
            ) : (
              "Lưu Sản Phẩm"
            )}
          </Button>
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
          {products.map((p) => {
            const imgUrls =
              p.image_urls && p.image_urls.length > 0
                ? p.image_urls
                : (p.images || []).map((rel) => `/files/${rel}`);
            const isBusy = busyProductId === p.id;
            const isFull = imgUrls.length >= MAX_PRODUCT_IMAGES;
            const inputId = `prd-upload-${p.id}`;

            return (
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

                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    if (!isFull && !isBusy) setDragOverId(p.id);
                  }}
                  onDragLeave={() => setDragOverId(null)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOverId(null);
                    if (!isFull && !isBusy && e.dataTransfer.files?.length) {
                      void handleCardUpload(p, e.dataTransfer.files);
                    }
                  }}
                  className={`rounded-[10px] border border-dashed p-3 space-y-2.5 transition-colors ${
                    dragOverId === p.id
                      ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                      : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12px] font-semibold text-[var(--text-secondary)] tabular-nums">
                      Ảnh tham chiếu ({imgUrls.length}/{MAX_PRODUCT_IMAGES})
                    </span>
                    <label
                      htmlFor={inputId}
                      className={`inline-flex items-center gap-1.5 rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-card)] px-2.5 py-1 text-[12px] font-semibold text-[var(--text-primary)] ${
                        isFull || isBusy
                          ? "opacity-50 pointer-events-none"
                          : "cursor-pointer hover:border-[var(--c-bd)]"
                      }`}
                    >
                      {isBusy ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang
                          xử lý...
                        </>
                      ) : isFull ? (
                        `Đã đủ ${MAX_PRODUCT_IMAGES} ảnh`
                      ) : (
                        <>
                          <ImagePlus className="w-3.5 h-3.5 text-[var(--c-icon)]" />
                          Tải ảnh lên
                        </>
                      )}
                    </label>
                    <input
                      id={inputId}
                      type="file"
                      accept={ACCEPTED_IMAGE_TYPES}
                      multiple
                      disabled={isFull || isBusy}
                      className="sr-only"
                      onChange={(e) => {
                        if (e.target.files) {
                          void handleCardUpload(p, e.target.files);
                          e.target.value = "";
                        }
                      }}
                    />
                  </div>

                  {imgUrls.length === 0 ? (
                    <p className="text-[11.5px] text-[var(--text-muted)]">
                      Chưa có ảnh tham chiếu. Kéo thả hoặc tải lên tối đa{" "}
                      {MAX_PRODUCT_IMAGES} ảnh rõ nét (.jpg, .png, .webp).
                    </p>
                  ) : (
                    <div className="grid grid-cols-4 gap-2">
                      {imgUrls.map((url, idx) => (
                        <div
                          key={`${url}-${idx}`}
                          className="relative group rounded-[8px] overflow-hidden border border-[var(--border-subtle)] bg-[var(--bg-card)]"
                        >
                          <img
                            src={url}
                            alt={`${p.name} - ảnh ${idx + 1}`}
                            className="w-full h-20 object-cover block"
                          />
                          <button
                            type="button"
                            disabled={isBusy}
                            aria-label={`Xóa ảnh ${idx + 1} của ${p.name}`}
                            onClick={() => void handleDeleteImage(p, idx)}
                            className="absolute top-1 right-1 rounded-full bg-[var(--bg-card)]/90 border border-[var(--border-subtle)] p-1 text-[var(--st-rose-tx)] hover:bg-[var(--st-rose-bg)] cursor-pointer"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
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
        title="Ẩn sản phẩm khỏi danh mục"
        description={
          deleteTarget
            ? `Bạn có chắc muốn ẩn sản phẩm "${deleteTarget.name}" khỏi Workspace hiện tại không?`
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
            Ẩn sản phẩm
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
