"use client";

import React from "react";
import { ExternalLink, Globe, Layers, Loader2, RefreshCw, Save } from "lucide-react";
import type { PapercraftStatus } from "@/app/footage/types";
import { Card, SectionHeading } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  FieldLabel,
  SelectBox,
  TextareaBox,
  TextInput,
} from "@/components/ui/form-controls";
import {
  BioCtaItem,
  BioCtaKind,
  CharacterOption,
} from "@/app/settings/_components/channel-profile-types";

export function ChannelPersonaAndBioCard({
  voice,
  setVoice,
  audience,
  setAudience,
  visualStyle,
  setVisualStyle,
  doLines,
  setDoLines,
  dontLines,
  setDontLines,
  presenterCharacterId,
  setPresenterCharacterId,
  workspaceCharacters,
  isFullAi,
  papercraftStatus,
  papercraftWorlds,
  setPapercraftWorlds,
  bioCtas,
  setBioCtas,
  saving,
  loading,
  bioUrl,
  bioPublishedAt,
  publishingBio,
  onPublishBioPage,
}: {
  voice: string;
  setVoice: (v: string) => void;
  audience: string;
  setAudience: (v: string) => void;
  visualStyle: string;
  setVisualStyle: (v: string) => void;
  doLines: string;
  setDoLines: (v: string) => void;
  dontLines: string;
  setDontLines: (v: string) => void;
  presenterCharacterId: string;
  setPresenterCharacterId: (v: string) => void;
  workspaceCharacters: CharacterOption[];
  isFullAi: boolean;
  papercraftStatus: PapercraftStatus | null | undefined;
  papercraftWorlds: string[];
  setPapercraftWorlds: React.Dispatch<React.SetStateAction<string[]>>;
  bioCtas: BioCtaItem[];
  setBioCtas: React.Dispatch<React.SetStateAction<BioCtaItem[]>>;
  saving: boolean;
  loading: boolean;
  bioUrl: string;
  bioPublishedAt: string | null;
  publishingBio: boolean;
  onPublishBioPage: () => Promise<void>;
}) {
  return (
    <>
      <Card className="space-y-4">
        <SectionHeading>Bản sắc &amp; Persona của kênh</SectionHeading>

        <div className="grid md:grid-cols-3 gap-3.5">
          <div>
            <FieldLabel htmlFor="ch-voice">Giọng điệu thương hiệu (voice)</FieldLabel>
            <TextInput
              id="ch-voice"
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
              placeholder="VD: Thân thiện, súc tích, chuyên gia thực chiến"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-audience">Khán giả mục tiêu (audience)</FieldLabel>
            <TextInput
              id="ch-audience"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
              placeholder="VD: Nữ văn phòng 22–35 tuổi yêu thích chăm sóc da"
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-visual">Phong cách hình ảnh (visual_style)</FieldLabel>
            <TextInput
              id="ch-visual"
              value={visualStyle}
              onChange={(e) => setVisualStyle(e.target.value)}
              placeholder="VD: Ánh sáng tự nhiên ấm, cận cảnh chi tiết thật"
            />
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-3.5">
          <div>
            <FieldLabel htmlFor="ch-do">Nguyên tắc nên làm (mỗi dòng 1 ý)</FieldLabel>
            <TextareaBox
              id="ch-do"
              rows={3}
              value={doLines}
              onChange={(e) => setDoLines(e.target.value)}
              placeholder={"Mở đầu bằng tình huống thực tế trong 2 giây đầu\nDùng từ ngữ đời thường dễ hiểu"}
            />
          </div>
          <div>
            <FieldLabel htmlFor="ch-dont">Điều cấm / tránh làm (mỗi dòng 1 ý)</FieldLabel>
            <TextareaBox
              id="ch-dont"
              rows={3}
              value={dontLines}
              onChange={(e) => setDontLines(e.target.value)}
              placeholder={"Không hứa hẹn công dụng thần tốc\nKhông mở đầu bằng câu chào dài dòng"}
            />
          </div>
        </div>

        <div className="max-w-md">
          <FieldLabel htmlFor="ch-presenter">Người dẫn AI của kênh (tùy chọn)</FieldLabel>
          <SelectBox
            id="ch-presenter"
            value={presenterCharacterId}
            onChange={(e) => setPresenterCharacterId(e.target.value)}
          >
            <option value="">Không dùng</option>
            {workspaceCharacters.map((ch) => (
              <option key={ch.id} value={String(ch.id)}>
                {ch.name}
              </option>
            ))}
          </SelectBox>
          <p className="text-[11.5px] text-[var(--text-muted)] mt-1">
            Khi kịch bản có nhịp người dẫn (presenter), Muse sẽ giữ đồng bộ ngoại hình theo ảnh nhân vật này.
          </p>
        </div>

        {isFullAi && (
          <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-3">
            <div>
              <div className="flex items-center gap-1.5 text-[13.5px] font-bold text-[var(--text-primary)]">
                <Layers className="w-4 h-4 text-[var(--c-icon)]" />
                <span>Cảnh giấy tự dựng</span>
              </div>
              <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                AI sẽ tự xếp tối đa 2 cảnh giấy mỗi video, không bao giờ ở cảnh mở đầu.
              </p>
            </div>

            {papercraftStatus && !papercraftStatus.available && papercraftStatus.reason && (
              <div
                role="alert"
                className="rounded-[9px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3 py-2 text-[12px] text-[var(--st-amber-tx)]"
              >
                {papercraftStatus.reason}
              </div>
            )}

            <div className="grid md:grid-cols-2 gap-2.5">
              {(papercraftStatus?.worlds || []).map((w) => {
                const checked = papercraftWorlds.includes(w.id);
                return (
                  <label
                    key={w.id}
                    className={`flex items-start gap-2.5 rounded-[9px] border p-2.5 cursor-pointer transition-colors ${
                      checked
                        ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="mt-0.5 h-4 w-4 accent-[var(--c-solid)] cursor-pointer"
                      checked={checked}
                      onChange={(e) => {
                        const on = e.target.checked;
                        setPapercraftWorlds((prev) =>
                          on
                            ? prev.includes(w.id)
                              ? prev
                              : [...prev, w.id]
                            : prev.filter((id) => id !== w.id)
                        );
                      }}
                    />
                    <div className="min-w-0">
                      <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                        {w.label}
                      </div>
                      {w.description && (
                        <p className="text-[11.5px] text-[var(--text-secondary)] mt-0.5 leading-snug">
                          {w.description}
                        </p>
                      )}
                    </div>
                  </label>
                );
              })}
            </div>
          </div>
        )}

        <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-[13.5px] font-bold text-[var(--text-primary)]">
                Nút trên trang bio (tối đa 3)
              </div>
              <p className="text-[12px] text-[var(--text-muted)]">
                Gắn tối đa 3 nút Zalo / Telegram / Email ở đầu trang Link-in-Bio, tự gắn UTM đo lượt bấm về kênh.
              </p>
            </div>
            {bioCtas.length < 3 && (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  const used = new Set(bioCtas.map((c) => c.kind));
                  const nextKind =
                    (["zalo", "telegram", "email"] as BioCtaKind[]).find(
                      (k) => !used.has(k)
                    ) || "zalo";
                  setBioCtas((prev) => [
                    ...prev,
                    { kind: nextKind, label: "", url: "" },
                  ]);
                }}
              >
                + Thêm nút CTA
              </Button>
            )}
          </div>

          {bioCtas.length > 0 && (
            <div className="space-y-2">
              {bioCtas.map((cta, idx) => (
                <div
                  key={idx}
                  className="grid md:grid-cols-12 gap-2 items-end rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5"
                >
                  <div className="md:col-span-3">
                    <FieldLabel>Kênh liên hệ</FieldLabel>
                    <SelectBox
                      value={cta.kind}
                      onChange={(e) => {
                        const k = e.target.value as BioCtaKind;
                        setBioCtas((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, kind: k } : item
                          )
                        );
                      }}
                    >
                      <option value="zalo">Zalo OA</option>
                      <option value="telegram">Telegram</option>
                      <option value="email">Email / Form</option>
                    </SelectBox>
                  </div>
                  <div className="md:col-span-4">
                    <FieldLabel>Nhãn nút (1–40 ký tự)</FieldLabel>
                    <TextInput
                      maxLength={40}
                      value={cta.label}
                      onChange={(e) => {
                        const v = e.target.value;
                        setBioCtas((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, label: v } : item
                          )
                        );
                      }}
                      placeholder="VD: Nhận tư vấn qua Zalo"
                    />
                  </div>
                  <div className="md:col-span-4">
                    <FieldLabel>Đường dẫn đích (https://...)</FieldLabel>
                    <TextInput
                      value={cta.url}
                      onChange={(e) => {
                        const v = e.target.value;
                        setBioCtas((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, url: v } : item
                          )
                        );
                      }}
                      placeholder="https://zalo.me/..."
                    />
                  </div>
                  <div className="md:col-span-1 flex justify-end">
                    <Button
                      type="button"
                      size="sm"
                      variant="danger"
                      onClick={() =>
                        setBioCtas((prev) => prev.filter((_, i) => i !== idx))
                      }
                    >
                      Xóa
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="flex justify-end pt-1">
          <Button type="submit" disabled={saving || loading}>
            {saving ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Đang lưu hồ sơ...
              </>
            ) : (
              <>
                <Save className="w-4 h-4" /> Lưu Hồ Sơ Kênh
              </>
            )}
          </Button>
        </div>
      </Card>

      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <SectionHeading>
            <Globe className="w-4 h-4 text-[var(--c-icon)]" /> Trang Link-in-Bio tĩnh (Cloudflare R2)
          </SectionHeading>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={publishingBio}
            onClick={() => void onPublishBioPage()}
          >
            {publishingBio ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang đăng lại...
              </>
            ) : (
              <>
                <RefreshCw className="w-3.5 h-3.5" /> Đăng lại trang bio
              </>
            )}
          </Button>
        </div>

        <p className="text-[12.5px] text-[var(--text-secondary)]">
          Dùng đặt vào phần Tiểu sử (Bio) trên TikTok, Instagram và YouTube Shorts. Khi kênh đã có trang bio, bài đăng quảng bá trên các nền tảng này sẽ tự ghi mã tham chiếu ngắn để người xem mở đúng sản phẩm.
        </p>

        {bioUrl ? (
          <div className="rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2.5 text-[12.5px] flex flex-wrap items-center justify-between gap-2">
            <a
              href={bioUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 font-semibold text-[var(--c-icon)] hover:underline truncate max-w-full"
            >
              <ExternalLink className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">{bioUrl}</span>
            </a>
            {bioPublishedAt && (
              <span className="text-[11.5px] text-[var(--text-muted)] tabular-nums">
                Cập nhật: {new Date(bioPublishedAt).toLocaleString("vi-VN")}
              </span>
            )}
          </div>
        ) : (
          <div className="text-[12px] text-[var(--text-muted)]">
            Chưa đăng trang bio công khai cho kênh này. Cấu hình Cloudflare R2 rồi bấm <strong>Đăng lại trang bio</strong> để khởi tạo URL cố định.
          </div>
        )}
      </Card>
    </>
  );
}
