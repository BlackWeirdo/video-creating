"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  HelpCircle,
  LifeBuoy,
  ListOrdered,
  Sparkles,
} from "lucide-react";
import { useWorkspace } from "@/lib/api";
import {
  isPageAllowedForPolicy,
  POLICY_PLAIN_LABELS,
  resolvePageGuide,
} from "@/lib/guide";
import { SideDrawer } from "@/components/ui/overlays";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function ContextualHelpDrawer({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const pathname = usePathname();
  const { activeWorkspace } = useWorkspace();
  const guide = resolvePageGuide(pathname);
  const policy = activeWorkspace?.content_policy || "strict_footage";
  const allowed = isPageAllowedForPolicy(guide, policy);

  return (
    <SideDrawer
      open={open}
      onOpenChange={onOpenChange}
      title={
        <span className="inline-flex items-center gap-2">
          <HelpCircle className="w-4 h-4 text-[var(--c-icon)] shrink-0" />
          <span>{guide.title}</span>
        </span>
      }
      description="Ngăn hướng dẫn đọc song song — bạn vẫn bấm thao tác trực tiếp được trên trang bên trái."
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[12px] text-[var(--text-muted)]">
            Cần xem sơ đồ 5 luồng tổng thể?
          </span>
          <Button
            asChild
            size="sm"
            onClick={() => onOpenChange(false)}
          >
            <Link href="/guide">
              <LifeBuoy className="w-3.5 h-3.5" /> Xem toàn bộ Hướng dẫn
            </Link>
          </Button>
        </div>
      }
    >
      <div className="space-y-5 text-[13px]">
        {/* Badges */}
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="cluster">{guide.clusterLabel}</Badge>
          {guide.isStudio && (
            <Badge tone={guide.studioBadge === "Thử nghiệm" ? "amber" : "sky"}>
              Studio #{guide.studioOrder} • {guide.studioBadge}
            </Badge>
          )}
          <Badge tone="neutral">{guide.route}</Badge>
        </div>

        {/* Policy alert if blocked or nuanced */}
        {!allowed ? (
          <div className="rounded-[11px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] p-3 text-[12.5px] text-[var(--st-rose-tx)] space-y-1">
            <div className="font-bold flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              Đang khóa với kênh &ldquo;{POLICY_PLAIN_LABELS[policy].short}&rdquo;
            </div>
            <p>
              {guide.policyNote ||
                "Hãy chuyển hoặc tạo Workspace có chính sách 'Phối trộn' hoặc 'AI hoàn toàn' ở góc trên bên trái để mở khóa trang này."}
            </p>
          </div>
        ) : guide.policyNote ? (
          <div className="rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] p-3 text-[12.5px] text-[var(--st-amber-tx)]">
            <strong>Lưu ý chính sách kênh:</strong> {guide.policyNote}
          </div>
        ) : null}

        {/* 1. Purpose */}
        <section className="space-y-1.5">
          <h3 className="text-[13.5px] font-bold text-[var(--text-primary)] flex items-center gap-1.5">
            <Sparkles className="w-4 h-4 text-[var(--c-icon)]" />
            1. Trang này dùng để làm gì?
          </h3>
          <p className="leading-relaxed text-[var(--text-secondary)]">
            {guide.purpose}
          </p>
        </section>

        {/* 2. Do before & prerequisites */}
        {(guide.doBefore.length > 0 || guide.prerequisites.length > 0) && (
          <section className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 space-y-2.5">
            <h3 className="text-[13.5px] font-bold text-[var(--text-primary)]">
              2. Cần làm gì trước khi vào đây?
            </h3>
            {guide.doBefore.length > 0 && (
              <div className="space-y-1.5">
                {guide.doBefore.map((item) => (
                  <div
                    key={item.href + item.label}
                    className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 space-y-0.5"
                  >
                    <Link
                      href={item.href}
                      className="inline-flex items-center gap-1 font-semibold text-[var(--c-tx)] hover:underline"
                    >
                      <span>Làm trước: {item.label}</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                    {item.reason && (
                      <p className="text-[12px] text-[var(--text-muted)]">
                        {item.reason}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
            {guide.prerequisites.length > 0 && (
              <ul className="list-disc pl-4 space-y-1 text-[12.5px] text-[var(--text-secondary)]">
                {guide.prerequisites.map((pr) => (
                  <li key={pr}>{pr}</li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* 3. Ordered steps */}
        <section className="space-y-2.5">
          <h3 className="text-[13.5px] font-bold text-[var(--text-primary)] flex items-center gap-1.5">
            <ListOrdered className="w-4 h-4 text-[var(--c-icon)]" />
            3. Các bước bấm theo thứ tự
          </h3>
          <div className="space-y-2">
            {guide.steps.map((s, idx) => (
              <div
                key={s.title}
                className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-bold text-[var(--text-primary)]">
                    Bước {idx + 1}: {s.title}
                  </span>
                  {s.buttonLabel && (
                    <Badge tone="cluster">Nút: {s.buttonLabel}</Badge>
                  )}
                </div>
                <p className="text-[12.5px] leading-relaxed text-[var(--text-secondary)]">
                  {s.detail}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* 4. Output & Next page */}
        <section className="rounded-[12px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] p-3.5 space-y-2">
          <h3 className="text-[13.5px] font-bold text-[var(--st-emerald-tx)] flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            4. Kết quả ra đâu &amp; Bước tiếp theo?
          </h3>
          <p className="text-[12.5px] text-[var(--text-primary)] leading-relaxed">
            {guide.outputWhere}
          </p>
          {guide.doAfter.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              {guide.doAfter.map((nxt) => (
                <Button key={nxt.href + nxt.label} asChild size="sm" variant="emerald">
                  <Link href={nxt.href}>
                    Sang tiếp: {nxt.label} <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </Button>
              ))}
            </div>
          )}
        </section>

        {/* 5. Common errors */}
        {guide.commonErrors.length > 0 && (
          <section className="space-y-2">
            <h3 className="text-[13.5px] font-bold text-[var(--text-primary)] flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-[var(--st-amber-tx)]" />
              5. Vướng mắc thường gặp &amp; Cách gỡ
            </h3>
            <div className="space-y-2">
              {guide.commonErrors.map((err) => (
                <div
                  key={err.problem}
                  className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-card)] p-3 space-y-1"
                >
                  <div className="font-semibold text-[var(--st-rose-tx)] text-[12.5px]">
                    • {err.problem}
                  </div>
                  <p className="text-[12.5px] text-[var(--text-secondary)]">
                    <strong>Cách xử lý:</strong> {err.fix}
                  </p>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </SideDrawer>
  );
}
