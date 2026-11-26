"use client";

import React from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowRight,
  Clock,
  Lightbulb,
  Lock,
  Sparkles,
} from "lucide-react";
import {
  ContentPolicy,
  isWorkflowAllowedForPolicy,
  POLICY_PLAIN_LABELS,
  WorkflowGuide,
} from "@/lib/guide";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function WorkflowsSection({
  workflows,
  activePolicy,
}: {
  workflows: WorkflowGuide[];
  activePolicy: ContentPolicy;
}) {
  return (
    <div className="space-y-5">
      <div className="rounded-[12px] border border-[var(--c-bd)] bg-[var(--c-soft)] px-4 py-3 text-[13px] text-[var(--text-primary)]">
        <strong>Nguyên tắc nhớ nhanh:</strong> Bạn không cần dùng tất cả các menu! Hãy chọn{" "}
        <strong>1 luồng duy nhất</strong> đúng với mục đích kênh của mình và bấm lần lượt từ Bước 1 đến Bước cuối theo chiều mũi tên.
      </div>

      {workflows.map((wf) => {
        const check = isWorkflowAllowedForPolicy(wf, activePolicy);
        return (
          <Card
            key={wf.id}
            tinted={check.allowed}
            className={`space-y-4 ${!check.allowed ? "opacity-90" : ""}`}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {check.allowed ? (
                    <Badge tone="emerald">
                      Phù hợp với kênh hiện tại ({POLICY_PLAIN_LABELS[activePolicy].short})
                    </Badge>
                  ) : (
                    <Badge tone="neutral">
                      <Lock className="w-3 h-3 mr-1" />
                      Tạm khóa ở kênh {POLICY_PLAIN_LABELS[activePolicy].short}
                    </Badge>
                  )}
                  <Badge tone="sky">
                    <Clock className="w-3 h-3 mr-1" />
                    {wf.estimatedTime}
                  </Badge>
                  <Badge tone="cluster">Dành cho: {wf.bestFor}</Badge>
                </div>
                <h3 className="text-[16.5px] font-bold text-[var(--text-primary)]">
                  {wf.title}
                </h3>
                <p className="text-[13.5px] text-[var(--text-secondary)]">
                  {wf.subtitle}
                </p>
              </div>
            </div>

            {!check.allowed && check.reason && (
              <div className="rounded-[11px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-4 py-2.5 text-[12.5px] text-[var(--st-amber-tx)]">
                <strong>Vì sao luồng này đang báo khóa trên kênh của bạn?</strong> {check.reason}
              </div>
            )}

            {/* Step-by-step UI diagram with arrow connectors */}
            <div className="space-y-2">
              {wf.steps.map((step, idx) => {
                const isLast = idx === wf.steps.length - 1;
                return (
                  <React.Fragment key={step.stepNum}>
                    <div className="rounded-[12px] border border-[var(--border-strong)] bg-[var(--bg-card)] p-3.5 flex flex-col md:flex-row md:items-center justify-between gap-3">
                      <div className="flex items-start gap-3 min-w-0">
                        <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--c-solid)] text-[13px] font-bold text-[var(--c-on)]">
                          {step.stepNum}
                        </span>
                        <div className="space-y-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-[14px] font-bold text-[var(--text-primary)]">
                              {step.title}
                            </span>
                            <Badge tone="neutral">{step.routeLabel}</Badge>
                            <Badge tone="cluster">
                              <Sparkles className="w-3 h-3 mr-1" />
                              Bấm: {step.keyAction}
                            </Badge>
                          </div>
                          <p className="text-[13px] text-[var(--text-secondary)] leading-relaxed">
                            {step.summary}
                          </p>
                          {step.tip && (
                            <p className="text-[12px] text-[var(--st-emerald-tx)] flex items-center gap-1.5 pt-0.5">
                              <Lightbulb className="w-3.5 h-3.5 shrink-0" />
                              <span>
                                <strong>Mẹo nhỏ:</strong> {step.tip}
                              </span>
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="shrink-0">
                        <Button asChild size="sm" variant="secondary">
                          <Link href={step.route}>
                            Mở {step.routeLabel} <ArrowRight className="w-3.5 h-3.5" />
                          </Link>
                        </Button>
                      </div>
                    </div>

                    {!isLast && (
                      <div
                        aria-hidden="true"
                        className="flex items-center justify-center py-0.5 text-[var(--c-icon)]"
                      >
                        <ArrowDown className="w-4 h-4" />
                      </div>
                    )}
                  </React.Fragment>
                );
              })}
            </div>
          </Card>
        );
      })}
    </div>
  );
}
