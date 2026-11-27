"use client";

import React, { useState } from "react";
import { ImagePlus, Loader2, X } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import type { Product } from "@/app/products/types";
import { FieldLabel } from "@/components/ui/form-controls";

export const MAX_PRODUCT_IMAGES = 8;
export const ACCEPTED_IMAGE_TYPES =
  ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp";

export async function uploadProductImageFiles(
  productId: number,
  files: File[],
  currentCount: number
): Promise<number> {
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
}

interface StagedProductImagePickerProps {
  inputId: string;
  stagedFiles: File[];
  onChangeStagedFiles: React.Dispatch<React.SetStateAction<File[]>>;
}

export function StagedProductImagePicker({
  inputId,
  stagedFiles,
  onChangeStagedFiles,
}: StagedProductImagePickerProps) {
  const [dragOver, setDragOver] = useState(false);

  const addStagedFiles = (incoming: FileList | File[]) => {
    const list = Array.from(incoming);
    if (list.length === 0) return;
    onChangeStagedFiles((prev) => {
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

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <FieldLabel htmlFor={inputId} className="mb-0">
          Ảnh tham chiếu sản phẩm ({stagedFiles.length}/{MAX_PRODUCT_IMAGES})
        </FieldLabel>
        <span className="text-[11.5px] text-[var(--text-muted)]">
          Hỗ trợ .jpg, .jpeg, .png, .webp (tối đa {MAX_PRODUCT_IMAGES} ảnh)
        </span>
      </div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          if (e.dataTransfer.files?.length) {
            addStagedFiles(e.dataTransfer.files);
          }
        }}
        className={`rounded-[10px] border border-dashed p-3 transition-colors ${
          dragOver
            ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[12.5px] text-[var(--text-secondary)]">
            Kéo thả ảnh thật của sản phẩm vào đây hoặc chọn từ máy tính
          </span>
          <label
            htmlFor={inputId}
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
            id={inputId}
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
                    onChangeStagedFiles((prev) =>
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
  );
}

interface ProductImagesManagerProps {
  product: Product;
  inputIdPrefix?: string;
  onReload: () => Promise<unknown>;
  onError: (message: string) => void;
}

export function ProductImagesManager({
  product,
  inputIdPrefix = "prd-upload",
  onReload,
  onError,
}: ProductImagesManagerProps) {
  const [isBusy, setIsBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  const imgUrls =
    product.image_urls && product.image_urls.length > 0
      ? product.image_urls
      : (product.images || []).map((rel) => `/files/${rel}`);
  const isFull = imgUrls.length >= MAX_PRODUCT_IMAGES;
  const inputId = `${inputIdPrefix}-${product.id}`;

  const handleUpload = async (files: FileList | File[]) => {
    const list = Array.from(files);
    if (list.length === 0) return;
    onError("");
    setIsBusy(true);
    try {
      const currentCount = (product.images || []).length;
      const uploaded = await uploadProductImageFiles(
        product.id,
        list,
        currentCount
      );
      toast.success(`Đã tải lên ${uploaded} ảnh cho "${product.name}".`);
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể tải ảnh sản phẩm";
      onError(m);
      toast.error(m);
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async (idx: number) => {
    onError("");
    setIsBusy(true);
    try {
      await apiFetch(`/api/v1/products/${product.id}/images/${idx}`, {
        method: "DELETE",
      });
      toast.success(`Đã xóa ảnh tham chiếu #${idx + 1}.`);
      await onReload();
    } catch (e2) {
      const m = e2 instanceof Error ? e2.message : "Không thể xóa ảnh sản phẩm";
      onError(m);
      toast.error(m);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!isFull && !isBusy) setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        if (!isFull && !isBusy && e.dataTransfer.files?.length) {
          void handleUpload(e.dataTransfer.files);
        }
      }}
      className={`rounded-[10px] border border-dashed p-3 space-y-2.5 transition-colors ${
        dragOver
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
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang xử lý...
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
              void handleUpload(e.target.files);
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
                alt={`${product.name} - ảnh ${idx + 1}`}
                className="w-full h-20 object-cover block"
              />
              <button
                type="button"
                disabled={isBusy}
                aria-label={`Xóa ảnh ${idx + 1} của ${product.name}`}
                onClick={() => void handleDelete(idx)}
                className="absolute top-1 right-1 rounded-full bg-[var(--bg-card)]/90 border border-[var(--border-subtle)] p-1 text-[var(--st-rose-tx)] hover:bg-[var(--st-rose-bg)] cursor-pointer"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
