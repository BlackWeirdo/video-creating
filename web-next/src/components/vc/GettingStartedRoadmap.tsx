"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Circle,
  Compass,
  Eye,
  EyeOff,
  LifeBuoy,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch, useWorkspace } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { GuideProgressResponse } from "@/lib/guide";
import { PolicyBadge } from "@/components/vc/PolicyBadge";
import { Card, CardTitleRow, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export const ROADMAP_DISMISSED_KEY = "vc.guide.roadmap.dismissed";

export function GettingStartedRoadmap({
  mode = "dashboard",
}: {
  mode?: "dashboard" | "guide";
}) {
  const { activeWorkspaceId } = useWorkspace();
  const [dismissed, setDismissed] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  const { data, error, reload } = useApiQuery<GuideProgressResponse>(
    (signal) =>
      apiFetch<GuideProgressResponse>(
        `/api/v1/guide/progress?workspace_id=${activeWorkspaceId}`,
        { signal }
      ),
    [activeWorkspaceId],
    { fallbackError: "Không thể tải Lộ trình bắt đầu" }
  );

  useEffect(() => {
    try {
      setDismissed(localStorage.getItem(ROADMAP_DISMISSED_KEY) === "1");
    } catch {
      setDismissed(false);
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    const onRefresh = () => {
      void reload();
    };
    window.addEventListener("vc:onboarding-updated", onRefresh);
    return () => window.removeEventListener("vc:onboarding-updated", onRefresh);
  }, [reload]);

  const handleDismiss = () => {
    try {
      localStorage.setItem(ROADMAP_DISMISSED_KEY, "1");
    } catch {
      // ignore
    }
    setDismissed(true);
    toast.info(
      "Đã ẩn Lộ trình bắt đầu trên Tổng quan. Bạn luôn xem lại được trong mục Hướng dẫn sử dụng."
    );
  };

  const handleRestoreOnDashboard = () => {
    try {
      localStorage.removeItem(ROADMAP_DISMISSED_KEY);
    } catch {
      // ignore
    }
    setDismissed(false);
    toast.success("Đã bật hiển thị lại Lộ trình bắt đầu trên trang Tổng quan.");
  };

  if (mode === "dashboard") {
    if (!hydrated || dismissed) return null;
    if (!data && !error) return null;
    if (data?.all_completed) return null;
  }

  if (!data) {
    if (error && mode === "guide") {
      return (
        <div
          role="alert"
          className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-4 py-3 text-[13px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      );
    }
    return null;
  }

  const pct =
    data.total_count > 0
      ? Math.round((data.completed_count / data.total_count) * 100)
      : 0;

  return (
    <Card tinted className="space-y-4">
      <CardTitleRow>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <SectionHeading>
              <Compass className="w-4 h-4 text-[var(--c-icon)]" /> Lộ trình bắt đầu cho người mới —{" "}
              {data.workspace_name}
            </SectionHeading>
            <PolicyBadge policy={data.content_policy} />
            <Badge tone={data.all_completed ? "emerald" : "cluster"} className="tabular-nums">
              Hoàn thành {data.completed_count}/{data.total_count} bước ({pct}%)
            </Badge>
          </div>
          <p className="text-[12.5px] text-[var(--text-muted)]">
            Danh sách dưới đây tự động kiểm tra dữ liệu thật của kênh và đánh dấu ✓ ngay khi bạn làm xong từng bước.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => void reload()}
            title="Kiểm tra lại tiến độ mới nhất"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Làm mới
          </Button>
          {mode === "dashboard" ? (
            <>
              <Button asChild size="sm" variant="secondary">
                <Link href="/guide">
                  <LifeBuoy className="w-3.5 h-3.5" /> Hướng dẫn chi tiết
                </Link>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={handleDismiss}
              >
                <EyeOff className="w-3.5 h-3.5" /> Ẩn lộ trình
              </Button>
            </>
          ) : (
            dismissed && (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={handleRestoreOnDashboard}
              >
                <Eye className="w-3.5 h-3.5" /> Hiện lại trên Tổng quan
              </Button>
            )
          )}
        </div>
      </CardTitleRow>

      {/* Progress bar */}
      <div
        aria-label={`Tiến độ hoàn thành ${pct}%`}
        className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)] border border-[var(--border-subtle)]"
      >
        <div
          className="h-full transition-all duration-300 bg-[var(--c-solid)]"
          style={{ width: `${pct}%` }}
        />
      </div>

      {data.all_completed && (
        <div className="rounded-[11px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] px-4 py-2.5 text-[13px] font-medium text-[var(--st-emerald-tx)] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          Chúc mừng! Kênh này đã hoàn tất toàn bộ các bước cốt lõi từ thiết lập đến xuất &amp; duyệt video.
        </div>
      )}

      <div className="grid gap-2.5">
        {data.steps.map((step, idx) => (
          <div
            key={step.id}
            className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-[12px] border px-4 py-3 transition-colors ${
              step.done
                ? "border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-card)]"
            }`}
          >
            <div className="flex items-start gap-3 min-w-0">
              <span className="mt-0.5 shrink-0">
                {step.done ? (
                  <CheckCircle2 className="w-5 h-5 text-[var(--st-emerald-tx)]" />
                ) : (
                  <Circle className="w-5 h-5 text-[var(--text-muted)]" />
                )}
              </span>
              <div className="space-y-0.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[13.5px] font-bold text-[var(--text-primary)]">
                    Bước {idx + 1}: {step.title}
                  </span>
                  <Badge tone={step.done ? "emerald" : "amber"}>
                    {step.done ? "✓ Đã xong" : "Chưa làm"}
                  </Badge>
                </div>
                <p className="text-[12.5px] text-[var(--text-secondary)]">
                  {step.description}
                </p>
                <p className="text-[12px] font-medium text-[var(--text-muted)]">
                  Trạng thái hiện tại: {step.detail}
                </p>
              </div>
            </div>

            <div className="shrink-0 sm:pl-2">
              <Button
                asChild
                size="sm"
                variant={step.done ? "secondary" : undefined}
              >
                <Link href={step.href}>
                  {step.done ? "Xem lại" : step.cta_label}
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </Button>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
