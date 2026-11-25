"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { AlertTriangle, Home, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export default function GlobalAppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Video Creator UI runtime error:", error);
  }, [error]);

  return (
    <div className="max-w-xl mx-auto py-12 px-4">
      <Card className="space-y-4 border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)]/40">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-6 h-6 text-[var(--st-rose-tx)] shrink-0 mt-0.5" />
          <div className="space-y-1">
            <h1 className="text-[17px] font-bold text-[var(--text-primary)]">
              Đã xảy ra lỗi giao diện không mong muốn
            </h1>
            <p className="text-[13px] text-[var(--text-secondary)]">
              Dữ liệu công việc và tiến trình chạy nền của bạn vẫn an toàn. Hãy thử tải lại khu vực này hoặc quay về trang tổng quan.
            </p>
          </div>
        </div>

        {error?.message && (
          <pre className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-[12px] text-[var(--st-rose-tx)] whitespace-pre-wrap break-words overflow-x-auto">
            {error.message}
          </pre>
        )}

        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={reset}>
            <RotateCcw className="w-4 h-4" /> Thử lại
          </Button>
          <Button asChild variant="secondary">
            <Link href="/">
              <Home className="w-4 h-4" /> Về Trang chủ
            </Link>
          </Button>
        </div>
      </Card>
    </div>
  );
}
