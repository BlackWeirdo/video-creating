"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ExternalLink,
  Loader2,
  MessageSquare,
  RefreshCw,
  Send,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, SelectBox, TextareaBox } from "@/components/ui/form-controls";

interface CommentReplyRecord {
  id: number;
  workspace_id: number;
  workspace_name: string;
  account_id: number;
  account_name: string;
  post_id: number;
  platform: string;
  external_comment_id: string;
  author: string;
  comment_text: string;
  commented_at: string | null;
  draft_text: string;
  status: "new" | "drafted" | "sent" | "dismissed" | "failed" | string;
  reply_external_id: string;
  error: string;
  post_permalink: string | null;
}

interface CommentFetchErrorRecord {
  account_id: number;
  platform: string;
  account_name: string;
  workspace_id: number;
  workspace_name: string;
  message: string;
}

interface ChannelOption {
  workspace_id: number;
  name: string;
}

const STATUS_META: Record<
  string,
  { label: string; tone: "amber" | "sky" | "emerald" | "neutral" | "rose" }
> = {
  new: { label: "Mới thu", tone: "sky" },
  drafted: { label: "Chờ duyệt gửi", tone: "amber" },
  sent: { label: "Đã gửi", tone: "emerald" },
  dismissed: { label: "Đã bỏ qua", tone: "neutral" },
  failed: { label: "Gửi lỗi", tone: "rose" },
};

const PLATFORM_LABELS: Record<string, string> = {
  youtube: "YouTube",
  facebook: "Facebook",
  instagram: "Instagram",
  threads: "Threads",
};

export function CommentsSection({ channels }: { channels: ChannelOption[] }) {
  const [workspaceFilter, setWorkspaceFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("drafted");
  const [draftEdits, setDraftEdits] = useState<Record<number, string>>({});
  const [refreshingNow, setRefreshingNow] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const queryPath = (() => {
    const params = new URLSearchParams();
    params.set("status", statusFilter);
    if (workspaceFilter !== "all") {
      params.set("workspace_id", workspaceFilter);
    }
    return `/api/v1/comments?${params.toString()}`;
  })();

  const { data, loading, error, reload } = useApiQuery<{
    comments: CommentReplyRecord[];
    fetch_errors: CommentFetchErrorRecord[];
  }>((signal) => apiFetch(queryPath, { signal }), [queryPath], {
    fallbackError: "Không thể tải danh sách bình luận chờ trả lời",
  });

  const comments = useMemo(() => data?.comments || [], [data?.comments]);
  const fetchErrors = data?.fetch_errors || [];

  useEffect(() => {
    setDraftEdits((prev) => {
      const next = { ...prev };
      for (const item of comments) {
        if (next[item.id] === undefined) {
          next[item.id] = item.draft_text || "";
        }
      }
      return next;
    });
  }, [comments]);

  const handleFetchNow = async () => {
    setRefreshingNow(true);
    try {
      const body =
        workspaceFilter !== "all"
          ? { workspace_id: Number(workspaceFilter) }
          : {};
      const res = await apiFetch<{ fetched: number; drafted: number }>(
        "/api/v1/comments/refresh",
        {
          method: "POST",
          body: JSON.stringify(body),
        }
      );
      toast.success(
        `Đã thu ${res.fetched} bình luận mới và soạn nháp ${res.drafted} phản hồi.`
      );
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Không thể thu bình luận ngay lúc này"
      );
    } finally {
      setRefreshingNow(false);
    }
  };

  const handleSend = async (comment: CommentReplyRecord) => {
    const text = (draftEdits[comment.id] ?? comment.draft_text ?? "").trim();
    if (!text) {
      toast.error("Vui lòng nhập nội dung trả lời trước khi gửi.");
      return;
    }
    setBusyId(comment.id);
    try {
      await apiFetch(`/api/v1/comments/${comment.id}/send`, {
        method: "POST",
        body: JSON.stringify({ text }),
      });
      toast.success("Đã gửi trả lời bình luận.");
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không gửi được trả lời bình luận"
      );
      await reload();
    } finally {
      setBusyId(null);
    }
  };

  const handleDismiss = async (comment: CommentReplyRecord) => {
    setBusyId(comment.id);
    try {
      await apiFetch(`/api/v1/comments/${comment.id}/dismiss`, {
        method: "POST",
      });
      toast.success("Đã bỏ qua bình luận.");
      await reload();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Không thể bỏ qua bình luận"
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionHeading>
          <MessageSquare className="w-4 h-4 text-[var(--c-icon)]" /> Bình luận chờ trả lời
        </SectionHeading>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={loading || refreshingNow}
            onClick={() => void reload()}
          >
            <RefreshCw className="w-3.5 h-3.5" /> Làm mới
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={refreshingNow}
            onClick={() => void handleFetchNow()}
          >
            {refreshingNow ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Đang thu bình luận...
              </>
            ) : (
              <>
                <MessageSquare className="w-3.5 h-3.5" /> Thu bình luận ngay
              </>
            )}
          </Button>
        </div>
      </div>

      <p className="text-[12.5px] text-[var(--text-muted)]">
        Hệ thống tự thu bình luận từ bài đăng trong 7 ngày gần nhất và soạn sẵn câu trả lời nháp. Bạn tự kiểm tra, chỉnh sửa và bấm <strong>Gửi</strong> từng câu.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3">
        <div>
          <FieldLabel htmlFor="comments-ws-filter">Kênh</FieldLabel>
          <SelectBox
            id="comments-ws-filter"
            value={workspaceFilter}
            onChange={(e) => setWorkspaceFilter(e.target.value)}
          >
            <option value="all">Tất cả kênh</option>
            {channels.map((ch) => (
              <option key={ch.workspace_id} value={String(ch.workspace_id)}>
                {ch.name}
              </option>
            ))}
          </SelectBox>
        </div>
        <div>
          <FieldLabel htmlFor="comments-status-filter">Trạng thái</FieldLabel>
          <SelectBox
            id="comments-status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="drafted">Chờ duyệt gửi</option>
            <option value="failed">Gửi lỗi (gửi lại được)</option>
            <option value="sent">Đã gửi</option>
            <option value="dismissed">Đã bỏ qua</option>
            <option value="all">Tất cả</option>
          </SelectBox>
        </div>
      </div>

      {fetchErrors.length > 0 && (
        <div className="space-y-2">
          {fetchErrors.map((fe) => (
            <div
              key={fe.account_id}
              role="alert"
              className="rounded-[10px] border border-[var(--st-amber-bd)] bg-[var(--st-amber-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--st-amber-tx)] flex items-start gap-2"
            >
              <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
              <div>
                <strong>
                  {PLATFORM_LABELS[fe.platform] || fe.platform} · {fe.account_name}
                </strong>{" "}
                ({fe.workspace_name}): {fe.message}
              </div>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-[9px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-3 py-2 text-[12.5px] text-[var(--st-rose-tx)]"
        >
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="py-6 flex items-center justify-center gap-2 text-[13px] text-[var(--text-muted)]">
          <Loader2 className="w-4 h-4 animate-spin" /> Đang tải bình luận...
        </div>
      ) : comments.length === 0 ? (
        <div className="text-[12.5px] text-[var(--text-muted)] py-4 text-center">
          Chưa có bình luận nào ở trạng thái này.
        </div>
      ) : (
        <div className="space-y-3">
          {comments.map((cm) => {
            const meta = STATUS_META[cm.status] || {
              label: cm.status,
              tone: "neutral" as const,
            };
            const canAct = cm.status === "drafted" || cm.status === "failed";
            const isBusy = busyId === cm.id;
            const currentDraft = draftEdits[cm.id] ?? cm.draft_text ?? "";

            return (
              <div
                key={cm.id}
                className="rounded-[11px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/45 p-3.5 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
                    <Badge tone="sky">
                      {PLATFORM_LABELS[cm.platform] || cm.platform}
                    </Badge>
                    <strong className="text-[var(--text-primary)]">
                      {cm.author || "Khán giả"}
                    </strong>
                    <span className="text-[var(--text-muted)]">
                      trên {cm.account_name} ({cm.workspace_name})
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <Badge tone={meta.tone}>{meta.label}</Badge>
                    {cm.post_permalink && (
                      <a
                        href={cm.post_permalink}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-[12px] text-[var(--c-tx)] underline"
                      >
                        Xem bài <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                </div>

                <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-[13px] text-[var(--text-primary)] whitespace-pre-wrap">
                  {cm.comment_text}
                </div>

                {cm.error && (
                  <div className="rounded-[8px] border border-[var(--st-rose-bd)] bg-[var(--st-rose-bg)] px-2.5 py-1.5 text-[12px] text-[var(--st-rose-tx)]">
                    Lỗi lần gửi trước: {cm.error}
                  </div>
                )}

                {canAct ? (
                  <div className="space-y-2">
                    <TextareaBox
                      rows={2}
                      maxLength={1000}
                      value={currentDraft}
                      disabled={isBusy}
                      placeholder="Nhập hoặc chỉnh sửa câu trả lời nháp..."
                      onChange={(e) =>
                        setDraftEdits((prev) => ({
                          ...prev,
                          [cm.id]: e.target.value,
                        }))
                      }
                    />
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={isBusy}
                        onClick={() => void handleDismiss(cm)}
                      >
                        <XCircle className="w-3.5 h-3.5" /> Bỏ qua
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        disabled={isBusy || !currentDraft.trim()}
                        onClick={() => void handleSend(cm)}
                      >
                        {isBusy ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <Send className="w-3.5 h-3.5" />
                        )}
                        Gửi
                      </Button>
                    </div>
                  </div>
                ) : (
                  cm.draft_text && (
                    <div className="text-[12.5px] text-[var(--text-secondary)] border-t border-[var(--border-subtle)] pt-2">
                      <span className="font-medium text-[var(--text-muted)]">
                        Phản hồi:
                      </span>{" "}
                      {cm.draft_text}
                    </div>
                  )
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
