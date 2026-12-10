"use client";

import React from "react";
import { Loader2, Radio, Save } from "lucide-react";
import { Card, SectionHeading } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { FieldLabel, TextInput } from "@/components/ui/form-controls";

export function ChannelBasicInfoCard({
  channelName,
  channelNiche,
  channelTgChatId,
  savingInfo,
  onChangeName,
  onChangeNiche,
  onChangeTgChatId,
  onSubmit,
}: {
  channelName: string;
  channelNiche: string;
  channelTgChatId: string;
  savingInfo: boolean;
  onChangeName: (v: string) => void;
  onChangeNiche: (v: string) => void;
  onChangeTgChatId: (v: string) => void;
  onSubmit: (e: React.FormEvent) => void;
}) {
  return (
    <form onSubmit={onSubmit} className="mb-4">
      <Card className="space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <SectionHeading>
            <Radio className="w-4 h-4 text-[var(--c-icon)]" /> Thông tin kênh
          </SectionHeading>
          <Button type="submit" size="sm" disabled={savingInfo}>
            {savingInfo ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang lưu...
              </>
            ) : (
              <>
                <Save className="w-3.5 h-3.5" /> Lưu thông tin kênh
              </>
            )}
          </Button>
        </div>

        <div className="grid md:grid-cols-3 gap-3.5">
          <div>
            <FieldLabel htmlFor="ch-info-name">Tên kênh *</FieldLabel>
            <TextInput
              id="ch-info-name"
              value={channelName}
              onChange={(e) => onChangeName(e.target.value)}
              placeholder="VD: Kênh Chăm Sóc Da"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-info-niche">Ngách nội dung</FieldLabel>
            <TextInput
              id="ch-info-niche"
              value={channelNiche}
              onChange={(e) => onChangeNiche(e.target.value)}
              placeholder="VD: Gia dụng, Làm đẹp, general..."
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-info-tg-chat">Telegram Chat ID</FieldLabel>
            <TextInput
              id="ch-info-tg-chat"
              value={channelTgChatId}
              onChange={(e) => onChangeTgChatId(e.target.value)}
              placeholder="VD: -1001234567890"
            />
            <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
              ID nhóm chat Telegram gắn với kênh; lệnh /link trong nhóm này thêm video vào đúng kênh
            </p>
          </div>
        </div>
      </Card>
    </form>
  );
}
