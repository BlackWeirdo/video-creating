"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Layers, RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { Card, CardTitleRow, SectionHeading } from "@/components/ui/card";
import { Badge, type PillTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextInput } from "@/components/ui/form-controls";
import type {
  PapercraftRenderItem,
  PapercraftRenderStatus,
  PapercraftStatus,
  PapercraftWorldOption,
} from "../types";

const FALLBACK_WORLDS: PapercraftWorldOption[] = [
  {
    id: "countryside",
    label: "Làng quê mùa thu (mẫu của papercraft)",
    description: "",
    presets: [
      { id: "rise", label: "Dựng lên từ mặt giấy" },
      { id: "idle", label: "Thế giới đã dựng, chuyển động nhẹ" },
    ],
    moods: [
      { id: "day", label: "Ban ngày" },
      { id: "golden", label: "Nắng chiều" },
      { id: "dusk", label: "Hoàng hôn" },
      { id: "night", label: "Ban đêm" },
    ],
  },
];

const STATUS_META: Record<
  PapercraftRenderStatus,
  { label: string; tone: PillTone }
> = {
  queued: { label: "Đang chờ", tone: "amber" },
  running: { label: "Đang render", tone: "sky" },
  succeeded: { label: "Hoàn tất", tone: "emerald" },
  failed: { label: "Thất bại", tone: "rose" },
};

interface PapercraftPanelProps {
  workspaceId: number;
  onRenderSucceeded?: () => void;
}

export function PapercraftPanel({
  workspaceId,
  onRenderSucceeded,
}: PapercraftPanelProps) {
  const [world, setWorld] = useState("countryside");
  const [preset, setPreset] = useState("rise");
  const [mood, setMood] = useState("day");
  const [durationS, setDurationS] = useState(8);
  const [submitting, setSubmitting] = useState(false);
  const [refreshingGpu, setRefreshingGpu] = useState(false);
  const [refreshedStatus, setRefreshedStatus] =
    useState<PapercraftStatus | null>(null);

  const {
    data: initialStatus,
    loading: statusLoading,
    error: statusError,
  } = useApiQuery<PapercraftStatus>(
    (signal) => apiFetch<PapercraftStatus>("/api/v1/papercraft/status", { signal }),
    [],
    { fallbackError: "Không kiểm tra được trạng thái GPU cảnh giấy" }
  );

  const status = refreshedStatus ?? initialStatus;

  const {
    data: rendersBundle,
    error: rendersError,
    reload: reloadRenders,
  } = useApiQuery<{ items: PapercraftRenderItem[] }>(
    (signal) =>
      apiFetch<{ items: PapercraftRenderItem[] }>(
        `/api/v1/papercraft/renders?workspace_id=${workspaceId}&limit=20`,
        { signal }
      ),
    [workspaceId],
    { fallbackError: "Không tải được danh sách lượt tạo cảnh giấy" }
  );

  const items = useMemo(() => rendersBundle?.items ?? [], [rendersBundle]);
  const hasActiveRender = items.some(
    (item) => item.status === "queued" || item.status === "running"
  );

  // Notify parent when an active render finishes so the Shot library list stays fresh
  const prevActiveIdsRef = useRef<Set<number>>(new Set());
  const onSucceededRef = useRef(onRenderSucceeded);
  onSucceededRef.current = onRenderSucceeded;

  useEffect(() => {
    const prevActive = prevActiveIdsRef.current;
    const newlySucceeded = items.some(
      (item) => item.status === "succeeded" && prevActive.has(item.id)
    );
    prevActiveIdsRef.current = new Set(
      items
        .filter((item) => item.status === "queued" || item.status === "running")
        .map((item) => item.id)
    );
    if (newlySucceeded) {
      onSucceededRef.current?.();
    }
  }, [items]);

  // Poll every 5 seconds while any render is queued or running
  useEffect(() => {
    if (!hasActiveRender) return;
    const timer = setInterval(() => {
      void reloadRenders();
    }, 5000);
    return () => clearInterval(timer);
  }, [hasActiveRender, reloadRenders]);

  const minDuration = status?.duration.min ?? 4;
  const maxDuration = status?.duration.max ?? 15;
  const worlds = status?.worlds?.length ? status.worlds : FALLBACK_WORLDS;
  const selectedWorld = worlds.find((w) => w.id === world) ?? worlds[0];
  const presets = selectedWorld?.presets ?? [];
  const moods = selectedWorld?.moods ?? [];

  useEffect(() => {
    if (!selectedWorld) return;
    if (selectedWorld.id !== world) {
      setWorld(selectedWorld.id);
    }
    if (
      selectedWorld.presets.length > 0 &&
      !selectedWorld.presets.some((p) => p.id === preset)
    ) {
      setPreset(selectedWorld.presets[0].id);
    }
    if (
      selectedWorld.moods.length > 0 &&
      !selectedWorld.moods.some((m) => m.id === mood)
    ) {
      setMood(selectedWorld.moods[0].id);
    }
  }, [selectedWorld, world, preset, mood]);

  const handleWorldChange = (nextWorldId: string) => {
    setWorld(nextWorldId);
    const nextWorld = worlds.find((w) => w.id === nextWorldId);
    if (!nextWorld) return;
    if (
      nextWorld.presets.length > 0 &&
      !nextWorld.presets.some((p) => p.id === preset)
    ) {
      setPreset(nextWorld.presets[0].id);
    }
    if (
      nextWorld.moods.length > 0 &&
      !nextWorld.moods.some((m) => m.id === mood)
    ) {
      setMood(nextWorld.moods[0].id);
    }
  };

  const worldById = (id: string) => worlds.find((w) => w.id === id);
  const worldLabel = (id: string) => worldById(id)?.label ?? id;
  const presetLabel = (worldId: string, presetId: string) =>
    worldById(worldId)?.presets.find((p) => p.id === presetId)?.label ??
    worlds.flatMap((w) => w.presets).find((p) => p.id === presetId)?.label ??
    presetId;
  const moodLabel = (worldId: string, moodId: string) =>
    worldById(worldId)?.moods.find((m) => m.id === moodId)?.label ?? moodId;

  const handleRefreshGpu = async () => {
    setRefreshingGpu(true);
    try {
      const fresh = await apiFetch<PapercraftStatus>(
        "/api/v1/papercraft/status?refresh=true"
      );
      setRefreshedStatus(fresh);
      if (fresh.available) {
        toast.success("Đã cập nhật trạng thái GPU cảnh giấy.");
      } else if (fresh.reason) {
        toast.error(fresh.reason);
      }
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể kiểm tra lại trạng thái GPU."
      );
    } finally {
      setRefreshingGpu(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!status?.available || submitting) return;
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/papercraft/renders", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: workspaceId,
          world,
          preset,
          mood,
          duration_s: durationS,
        }),
      });
      toast.success("Đã xếp hàng tạo cảnh giấy pop-up.");
      await reloadRenders();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể tạo cảnh giấy pop-up."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card tinted className="space-y-4">
      <CardTitleRow>
        <div className="space-y-1">
          <SectionHeading>
            <Layers className="w-4 h-4 text-[var(--c-icon)]" /> Cảnh giấy pop-up
          </SectionHeading>
          <p className="text-[13px] text-[var(--text-secondary)]">
            Dựng clip mô hình giấy 3D dọc 9:16 bằng GPU cục bộ và tự động nhập vào kho shot của workspace.
          </p>
        </div>

        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={refreshingGpu}
          onClick={() => void handleRefreshGpu()}
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${refreshingGpu ? "animate-spin" : ""}`}
          />
          Kiểm tra lại
        </Button>
      </CardTitleRow>

      <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2.5 text-[12.5px] flex flex-wrap items-center justify-between gap-2">
        {statusLoading && !status ? (
          <span className="text-[var(--text-muted)]">
            Đang kiểm tra GPU cho cảnh giấy…
          </span>
        ) : statusError && !status ? (
          <span className="text-[var(--st-rose-tx)]">{statusError}</span>
        ) : status?.available ? (
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="emerald">GPU sẵn sàng</Badge>
            <span className="text-[var(--text-secondary)] break-all">
              {status.renderer || "WebGL2 GPU"}
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="rose">Không khả dụng</Badge>
            <span className="text-[var(--st-rose-tx)]">
              {status?.reason || "Không phát hiện GPU tương thích cho cảnh giấy."}
            </span>
          </div>
        )}
      </div>

      <form onSubmit={handleCreate} className="space-y-3.5">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <FieldLabel htmlFor="pc-world">Thế giới giấy</FieldLabel>
            <SelectBox
              id="pc-world"
              value={world}
              onChange={(e) => handleWorldChange(e.target.value)}
            >
              {worlds.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.label}
                </option>
              ))}
            </SelectBox>
          </div>

          <div>
            <FieldLabel htmlFor="pc-preset">Kiểu quay</FieldLabel>
            <SelectBox
              id="pc-preset"
              value={preset}
              onChange={(e) => setPreset(e.target.value)}
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </SelectBox>
          </div>

          <div>
            <FieldLabel htmlFor="pc-mood">Bầu không khí</FieldLabel>
            <SelectBox
              id="pc-mood"
              value={mood}
              onChange={(e) => setMood(e.target.value)}
            >
              {moods.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </SelectBox>
          </div>

          <div>
            <FieldLabel htmlFor="pc-duration">
              Thời lượng ({minDuration}–{maxDuration} giây)
            </FieldLabel>
            <TextInput
              id="pc-duration"
              type="number"
              min={minDuration}
              max={maxDuration}
              step={1}
              value={durationS}
              onChange={(e) => {
                const parsed = Number(e.target.value);
                if (!Number.isNaN(parsed)) {
                  setDurationS(parsed);
                }
              }}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button
            type="submit"
            disabled={!status?.available || submitting}
          >
            <Sparkles className="w-4 h-4" />
            {submitting ? "Đang gửi yêu cầu…" : "Tạo cảnh giấy"}
          </Button>
          {hasActiveRender && (
            <span className="text-[12px] text-[var(--text-muted)]">
              Đang tự động cập nhật tiến độ mỗi 5 giây…
            </span>
          )}
        </div>
      </form>

      {rendersError && (
        <div
          role="alert"
          className="rounded-[10px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3.5 py-2 text-[12.5px] text-[var(--st-rose-tx)]"
        >
          {rendersError}
        </div>
      )}

      {items.length > 0 && (
        <div className="space-y-2.5 pt-1">
          <h3 className="text-[13.5px] font-semibold text-[var(--text-primary)] tabular-nums">
            Các lượt gần đây ({items.length})
          </h3>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {items.map((item) => {
              const badge = STATUS_META[item.status] ?? {
                label: item.status,
                tone: "neutral" as PillTone,
              };
              return (
                <div
                  key={item.id}
                  className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-semibold text-[var(--text-primary)] tabular-nums">
                      Lượt #{item.id}
                    </span>
                    <Badge tone={badge.tone}>{badge.label}</Badge>
                  </div>

                  <div className="text-[12px] text-[var(--text-secondary)] space-y-0.5">
                    <div>{worldLabel(item.world)}</div>
                    <div className="text-[var(--text-muted)] tabular-nums">
                      {presetLabel(item.world, item.preset)} •{" "}
                      {moodLabel(item.world, item.mood)} • {item.duration_s}s
                    </div>
                    <div className="text-[var(--text-muted)] tabular-nums">
                      {item.render_s != null
                        ? `Thời gian render: ${item.render_s.toFixed(1)}s`
                        : "Chưa có thời gian render"}
                      {item.shot_id != null ? ` • Shot #${item.shot_id}` : ""}
                    </div>
                  </div>

                  {item.video_url && (
                    <div className="aspect-[9/16] max-h-72 w-full overflow-hidden rounded-[8px] bg-[var(--bg-canvas)]">
                      <video
                        src={item.video_url}
                        controls
                        muted
                        playsInline
                        className="h-full w-full object-contain"
                      />
                    </div>
                  )}

                  {item.status === "failed" && item.error && (
                    <div className="rounded-[8px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-2.5 py-1.5 text-[12px] text-[var(--st-rose-tx)] break-words">
                      {item.error}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </Card>
  );
}
