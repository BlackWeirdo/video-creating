"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BookMarked,
  Bot,
  Cpu,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import type {
  AdvancedTopicGuide,
  CpuModelGuide,
  FallbackBadgeGuide,
  GlossaryItem,
  TelegramCommandGuide,
  TroubleshootingItem,
} from "@/lib/guide";
import { Card, CardTitleRow, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function GlossaryAndFallbacksSection({
  glossary,
  fallbacks,
  cpuModels,
  troubleshooting,
}: {
  glossary: GlossaryItem[];
  fallbacks: FallbackBadgeGuide[];
  cpuModels: CpuModelGuide[];
  troubleshooting: TroubleshootingItem[];
}) {
  return (
    <div className="space-y-6">
      {/* 1. Common Troubleshooting */}
      {troubleshooting.length > 0 && (
        <Card className="space-y-4">
          <CardTitleRow>
            <SectionHeading>
              <Wrench className="w-4 h-4 text-[var(--c-icon)]" /> Xử lý Nhanh 10 Vướng mắc Thường gặp Nhất
            </SectionHeading>
            <Badge tone="amber">{troubleshooting.length} tình huống thực tế</Badge>
          </CardTitleRow>
          <div className="grid md:grid-cols-2 gap-3">
            {troubleshooting.map((item) => (
              <div
                key={item.symptom}
                className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 space-y-2 flex flex-col justify-between"
              >
                <div className="space-y-1.5">
                  <div className="text-[13.5px] font-bold text-[var(--st-rose-tx)]">
                    • {item.symptom}
                  </div>
                  <p className="text-[12.5px] text-[var(--text-muted)]">
                    <strong>Nguyên nhân:</strong> {item.cause}
                  </p>
                  <p className="text-[12.5px] text-[var(--text-primary)] leading-relaxed">
                    <strong>Cách khắc phục:</strong> {item.solution}
                  </p>
                </div>
                {item.actionHref && item.actionLabel && (
                  <div className="pt-1">
                    <Button asChild size="sm" variant="secondary">
                      <Link href={item.actionHref}>
                        {item.actionLabel} <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* 2. Yellow Simulation / Fallback Badges */}
      {fallbacks.length > 0 && (
        <Card className="space-y-4">
          <CardTitleRow>
            <div className="space-y-1">
              <SectionHeading>
                <AlertTriangle className="w-4 h-4 text-[var(--st-amber-tx)]" /> Ý nghĩa 11 Nhãn vàng Dự phòng &amp; Cách bật AI Thật 100%
              </SectionHeading>
              <p className="text-[12.5px] text-[var(--text-muted)]">
                Khi máy chưa tải mô hình AI CPU hoặc thiếu khóa API, phần mềm vẫn hoàn thành video bằng chế độ cơ bản và gắn nhãn vàng để bạn biết cần tải thêm gì.
              </p>
            </div>
          </CardTitleRow>

          <div className="grid md:grid-cols-2 gap-3">
            {fallbacks.map((fb) => (
              <div
                key={fb.flag}
                className="rounded-[12px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] p-3.5 space-y-2 flex flex-col justify-between"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="amber">{fb.badgeText}</Badge>
                    <span className="font-mono text-[11.5px] text-[var(--text-muted)]">
                      {fb.flag}
                    </span>
                  </div>
                  <p className="text-[12.5px] text-[var(--text-secondary)]">
                    <strong>Vì sao hiện:</strong> {fb.whyItAppears}
                  </p>
                  <p className="text-[12.5px] text-[var(--text-primary)]">
                    <strong>Cách lên AI thật:</strong> {fb.howToUpgradeRealAi}
                  </p>
                </div>
                <div>
                  <Button asChild size="sm" variant="secondary">
                    <Link href={fb.upgradeHref}>
                      {fb.upgradeLabel} <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* 3. 8 Local CPU Models */}
      {cpuModels.length > 0 && (
        <Card className="space-y-4">
          <CardTitleRow>
            <div className="space-y-1">
              <SectionHeading>
                <Cpu className="w-4 h-4 text-[var(--c-icon)]" /> Bảng 8 Mô hình AI chạy CPU trên máy (Tải 1 lần, dùng miễn phí mãi mãi)
              </SectionHeading>
              <p className="text-[12.5px] text-[var(--text-muted)]">
                Không cần card đồ họa rời đắt tiền — tải trực tiếp trong Cài đặt → Mô hình AI CPU.
              </p>
            </div>
            <Button asChild size="sm">
              <Link href="/settings?tab=models">
                Mở trang Tải Mô hình <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </Button>
          </CardTitleRow>

          <div className="grid md:grid-cols-2 gap-3">
            {cpuModels.map((m) => (
              <div
                key={m.id}
                className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[13.5px] font-bold text-[var(--text-primary)]">
                    {m.name}
                  </span>
                  <Badge tone="sky" className="tabular-nums">
                    {m.sizeMb} MB
                  </Badge>
                </div>
                <div className="font-mono text-[11.5px] text-[var(--text-muted)]">
                  Mã: {m.id}
                </div>
                <p className="text-[12.5px] text-[var(--text-secondary)]">
                  {m.usedFor}
                </p>
                <p className="text-[12px] font-medium text-[var(--st-emerald-tx)]">
                  Khuyên tải khi: {m.neededWhen}
                </p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* 4. Plain-Vietnamese Glossary */}
      {glossary.length > 0 && (
        <Card className="space-y-4">
          <CardTitleRow>
            <SectionHeading>
              <BookMarked className="w-4 h-4 text-[var(--c-icon)]" /> Giải nghĩa Thuật ngữ bằng Tiếng Việt Đời thường
            </SectionHeading>
            <Badge tone="neutral">{glossary.length} thuật ngữ cốt lõi</Badge>
          </CardTitleRow>

          <div className="grid md:grid-cols-2 gap-3">
            {glossary.map((g) => (
              <div
                key={g.term}
                className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 space-y-1.5"
              >
                <div className="text-[14px] font-bold text-[var(--text-primary)]">
                  {g.term}
                </div>
                <p className="text-[12.5px] leading-relaxed text-[var(--text-secondary)]">
                  {g.plainMeaning}
                </p>
                <div className="text-[11.5px] text-[var(--text-muted)]">
                  Gặp ở đâu: <strong>{g.whereUsed}</strong>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

export function AdvancedGuideSection({
  topics,
  telegramCommands,
}: {
  topics: AdvancedTopicGuide[];
  telegramCommands: TelegramCommandGuide[];
}) {
  return (
    <div className="space-y-6">
      <div className="rounded-[12px] border border-[var(--st-sky-bd)] bg-[var(--st-sky-bg)] px-4 py-3 text-[13px] text-[var(--st-sky-tx)] flex items-start gap-2.5">
        <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          Phần này dành cho chủ kênh hoặc quản trị viên sau khi đã sản xuất thành công những video đầu tiên và muốn mở rộng quy mô tự động hóa hoặc điều khiển từ xa.
        </span>
      </div>

      <div className="grid gap-4">
        {topics.map((tp) => (
          <Card key={tp.id} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h3 className="text-[16px] font-bold text-[var(--text-primary)]">
                  {tp.title}
                </h3>
                <p className="text-[13px] text-[var(--text-secondary)]">
                  {tp.summary}
                </p>
                <Badge tone="cluster">Khi nào dùng: {tp.whenToUse}</Badge>
              </div>
              <Button asChild size="sm">
                <Link href={tp.href}>
                  {tp.hrefLabel} <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </Button>
            </div>

            <ol className="list-decimal pl-5 space-y-1.5 text-[13px] text-[var(--text-primary)]">
              {tp.steps.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ol>

            {tp.notes.length > 0 && (
              <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-[12.5px] text-[var(--text-muted)] space-y-1">
                {tp.notes.map((n) => (
                  <p key={n}>• {n}</p>
                ))}
              </div>
            )}
          </Card>
        ))}
      </div>

      {/* Full 16 Telegram Commands Reference */}
      {telegramCommands.length > 0 && (
        <Card tinted className="space-y-4">
          <CardTitleRow>
            <SectionHeading>
              <Bot className="w-4 h-4 text-[var(--c-icon)]" /> Bảng Tra cứu Đầy đủ 16 Câu lệnh Telegram Bot
            </SectionHeading>
            <Badge tone="emerald">5 lệnh Xem • 11 lệnh Duyệt &amp; Điều khiển</Badge>
          </CardTitleRow>

          <div className="grid md:grid-cols-2 gap-2.5">
            {telegramCommands.map((cmd) => (
              <div
                key={cmd.command}
                className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3.5 py-2.5 flex items-start justify-between gap-3"
              >
                <div className="space-y-0.5">
                  <div className="font-mono text-[13px] font-bold text-[var(--c-tx)]">
                    {cmd.command}
                  </div>
                  <p className="text-[12.5px] text-[var(--text-secondary)]">
                    {cmd.description}
                  </p>
                </div>
                <Badge tone={cmd.role === "viewer" ? "neutral" : "cluster"}>
                  {cmd.role === "viewer" ? "Thành viên xem" : "Người duyệt"}
                </Badge>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
