"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  ListOrdered,
} from "lucide-react";
import {
  ContentPolicy,
  isPageAllowedForPolicy,
  PageGuide,
  POLICY_PLAIN_LABELS,
} from "@/lib/guide";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function PageGuideCard({
  guide,
  activePolicy,
}: {
  guide: PageGuide;
  activePolicy: ContentPolicy;
}) {
  const allowed = isPageAllowedForPolicy(guide, activePolicy);
  const openHref =
    guide.route === "/videos/view"
      ? "/videos"
      : guide.route === "/campaigns/view"
        ? "/campaigns"
        : guide.route;

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            {guide.isStudio && (
              <Badge tone={guide.studioBadge === "Thử nghiệm" ? "amber" : "cluster"}>
                Studio #{guide.studioOrder} • {guide.studioBadge}
              </Badge>
            )}
            <Badge tone="neutral">{guide.clusterLabel}</Badge>
            <Badge tone="neutral" className="font-mono">
              {guide.route}
            </Badge>
            {!allowed && (
              <Badge tone="rose">
                Đang khóa ở kênh {POLICY_PLAIN_LABELS[activePolicy].short}
              </Badge>
            )}
          </div>
          <h3 className="text-[16px] font-bold text-[var(--text-primary)]">
            {guide.title}
          </h3>
          <p className="text-[13.5px] leading-relaxed text-[var(--text-secondary)]">
            {guide.purpose}
          </p>
        </div>

        <Button asChild size="sm" variant={allowed ? undefined : "secondary"}>
          <Link href={openHref}>
            Mở trang <ExternalLink className="w-3.5 h-3.5" />
          </Link>
        </Button>
      </div>

      {guide.policyNote && (
        <div
          className={`rounded-[10px] border px-3.5 py-2.5 text-[12.5px] ${
            allowed
              ? "border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] text-[var(--st-amber-tx)]"
              : "border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] text-[var(--st-rose-tx)]"
          }`}
        >
          <strong>Chính sách kênh:</strong> {guide.policyNote}
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-3 text-[13px]">
        {/* Left: Prerequisites & Do before */}
        <div className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 space-y-2">
          <div className="font-bold text-[var(--text-primary)]">
            Cần chuẩn bị gì &amp; Làm trang nào trước?
          </div>
          {guide.doBefore.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {guide.doBefore.map((b) => (
                <Link
                  key={b.href + b.label}
                  href={b.href}
                  className="inline-flex items-center gap-1 rounded-[7px] border border-[var(--c-bd)] bg-[var(--c-soft)] px-2.5 py-1 text-[12px] font-semibold text-[var(--c-tx)] hover:underline"
                >
                  <span>Trước: {b.label}</span>
                  <ArrowRight className="w-3 h-3" />
                </Link>
              ))}
            </div>
          )}
          {guide.prerequisites.length > 0 ? (
            <ul className="list-disc pl-4 space-y-1 text-[12.5px] text-[var(--text-secondary)]">
              {guide.prerequisites.map((pr) => (
                <li key={pr}>{pr}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[12.5px] text-[var(--text-muted)]">
              Có thể mở và thao tác trực tiếp ngay, không đòi hỏi bước phụ thuộc trước đó.
            </p>
          )}
        </div>

        {/* Right: Output & Do after */}
        <div className="rounded-[11px] border border-[var(--st-emerald-bd)] bg-[var(--st-emerald-bg)] p-3.5 space-y-2">
          <div className="font-bold text-[var(--st-emerald-tx)] flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            Kết quả ra đâu &amp; Bước kế tiếp?
          </div>
          <p className="text-[12.5px] text-[var(--text-primary)] leading-relaxed">
            {guide.outputWhere}
          </p>
          {guide.doAfter.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-0.5">
              {guide.doAfter.map((nxt) => (
                <Link
                  key={nxt.href + nxt.label}
                  href={nxt.href}
                  className="inline-flex items-center gap-1 rounded-[7px] border border-[var(--st-emerald-bd)] bg-[var(--bg-card)] px-2.5 py-1 text-[12px] font-semibold text-[var(--st-emerald-tx)] hover:underline"
                >
                  <span>Tiếp theo: {nxt.label}</span>
                  <ArrowRight className="w-3 h-3" />
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Ordered Steps */}
      <div className="space-y-2">
        <div className="text-[13px] font-bold text-[var(--text-primary)] flex items-center gap-1.5">
          <ListOrdered className="w-4 h-4 text-[var(--c-icon)]" />
          Các bước bấm theo thứ tự
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {guide.steps.map((st, idx) => (
            <div
              key={st.title}
              className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 space-y-1.5 flex flex-col justify-between"
            >
              <div className="space-y-1">
                <div className="text-[12.5px] font-bold text-[var(--text-primary)]">
                  Bước {idx + 1}. {st.title}
                </div>
                <p className="text-[12px] leading-relaxed text-[var(--text-secondary)]">
                  {st.detail}
                </p>
              </div>
              {st.buttonLabel && (
                <div>
                  <Badge tone="cluster">Nút bấm: {st.buttonLabel}</Badge>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Common errors */}
      {guide.commonErrors.length > 0 && (
        <div className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-card)] p-3.5 space-y-2">
          <div className="text-[13px] font-bold text-[var(--text-primary)] flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-[var(--st-amber-tx)]" />
            Lỗi thường gặp tại trang này
          </div>
          <div className="grid md:grid-cols-2 gap-2.5">
            {guide.commonErrors.map((err) => (
              <div
                key={err.problem}
                className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5 text-[12.5px] space-y-1"
              >
                <div className="font-semibold text-[var(--st-rose-tx)]">
                  • {err.problem}
                </div>
                <div className="text-[var(--text-secondary)]">
                  <strong>Cách sửa:</strong> {err.fix}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
