import type { JobRecord } from "@/lib/api/types";
import type {
  AiReadiness,
  ScanReadiness,
  TrendSourceStatus,
} from "@/app/trends/types";

export const SOURCE_KIND_LABELS: Record<string, string> = {
  keyword: "Từ khóa",
  hashtag: "Thẻ Hashtag",
  account: "Tài khoản",
  page: "Trang Fanpage",
};

export const JOB_KIND_LABELS: Record<string, string> = {
  localize_extract: "Tách lời & Dịch",
  localize_render: "Xuất Việt hóa",
  scan_trends: "Quét xu hướng",
  trend_scan: "Quét xu hướng",
  auto_scan_trends: "Tự động săn xu hướng",
  analyse_trend: "Phân tích xu hướng",
  render: "Xuất video",
  plan: "Lập kịch bản",
  replan: "Lập lại kịch bản",
  analyse: "Phân tích footage",
  describe: "Mô tả cảnh quay",
  batch_run: "Chạy hàng loạt",
  podcast_render: "Xuất Podcast",
  novel_render: "Xuất Truyện",
  news_render: "Xuất Tin tức",
  lipsync_render: "Xuất Lip-sync",
  editor_render: "Xuất Trình dựng",
  restyle_video: "Đổi phong cách video",
  revoice_video: "Lồng tiếng lại video",
  workflow_run: "Quy trình tự động",
  download_model: "Tải mô hình AI",
  autopilot_tick: "Autopilot",
  muse_storyboard_assemble: "Ghép Muse Storyboard",
  studio_agent: "Studio AI",
};

export function isSourceHardLocked(src: TrendSourceStatus | undefined): boolean {
  return !src || src.state === "locked";
}

export function resolveKindForSource(
  src: TrendSourceStatus | undefined,
  currentKind: string
): string {
  if (!src || src.kinds.length === 0) return currentKind;
  if (src.kinds.includes(currentKind)) return currentKind;
  return src.kinds[0];
}

export function shouldAutoExpandGuide(
  sources: TrendSourceStatus[],
  scanReadiness: ScanReadiness | null,
  aiReadiness: AiReadiness | null
): boolean {
  if (!scanReadiness) return true;
  if (!scanReadiness.can_scan) return true;
  if (scanReadiness.state === "partial") return true;
  if (scanReadiness.ready_sources_count === 0) return true;
  if (aiReadiness && !aiReadiness.ready) return true;
  if (sources.some((s) => s.state === "temporarily_locked")) return true;
  return false;
}

export function formatElapsedSeconds(totalSec: number): string {
  const sec = Math.max(0, Math.floor(totalSec));
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    const remM = mins % 60;
    return `${hrs}g ${String(remM).padStart(2, "0")}p`;
  }
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export function computeJobElapsedSeconds(
  job: Pick<JobRecord, "status" | "created_at" | "started_at" | "finished_at"> | null,
  nowMs: number
): number | null {
  if (!job) return null;
  const startIso = job.started_at || job.created_at;
  if (!startIso) return null;
  const startMs = Date.parse(startIso);
  if (!Number.isFinite(startMs)) return null;
  const isTerminal = job.status === "done" || job.status === "failed";
  const endMs =
    isTerminal && job.finished_at && Number.isFinite(Date.parse(job.finished_at))
      ? Date.parse(job.finished_at)
      : nowMs;
  return Math.max(0, Math.round((endMs - startMs) / 1000));
}

export interface JobDisplayInfo {
  tone: "cluster" | "emerald" | "amber" | "sky" | "rose" | "neutral";
  badgeLabel: string;
  isCancelled: boolean;
  isActive: boolean;
  canCancel: boolean;
  stepText: string;
}

export function classifyJobDisplay(job: JobRecord): JobDisplayInfo {
  const errLower = (job.error || "").toLowerCase();
  const isCancelled =
    job.status === "failed" &&
    (errLower.includes("đã hủy") || (job.step || "").toLowerCase().includes("đã hủy"));
  const pct = Math.max(0, Math.min(100, Math.round((job.progress || 0) * 100)));

  if (job.status === "running") {
    return {
      tone: "sky",
      badgeLabel: `Đang chạy ${pct}%`,
      isCancelled: false,
      isActive: true,
      canCancel: false,
      stepText: job.step || "Đang xử lý...",
    };
  }
  if (job.status === "queued") {
    return {
      tone: "neutral",
      badgeLabel: "Đang chờ",
      isCancelled: false,
      isActive: true,
      canCancel: true,
      stepText: job.step || "Đang chờ tới lượt...",
    };
  }
  if (job.status === "waiting_quota") {
    return {
      tone: "amber",
      badgeLabel: "Chờ hạn mức",
      isCancelled: false,
      isActive: true,
      canCancel: true,
      stepText: job.step || job.error || "Đang chờ hạn mức AI...",
    };
  }
  if (job.status === "done") {
    const staleRunningStep =
      !job.step || job.step.startsWith("Đang khởi chạy") || job.step.startsWith("Đang ");
    const stepClean = staleRunningStep ? "Hoàn tất" : job.step;
    const combined = `${stepClean} ${job.log_tail || ""}`;
    const hasSkippedOrError =
      combined.includes("Nguồn lỗi/bỏ qua:") || combined.includes("bỏ qua ");
    const zeroTrends = combined.includes("0 xu hướng");
    if (hasSkippedOrError) {
      return {
        tone: zeroTrends ? "rose" : "amber",
        badgeLabel: zeroTrends ? "⚠ Nguồn quét báo lỗi" : "⚠ Hoàn tất một phần",
        isCancelled: false,
        isActive: false,
        canCancel: false,
        stepText: stepClean,
      };
    }
    return {
      tone: "emerald",
      badgeLabel: "✓ Hoàn tất",
      isCancelled: false,
      isActive: false,
      canCancel: false,
      stepText: stepClean,
    };
  }
  if (isCancelled) {
    return {
      tone: "neutral",
      badgeLabel: "Đã hủy",
      isCancelled: true,
      isActive: false,
      canCancel: false,
      stepText: "Đã hủy bởi người dùng",
    };
  }
  return {
    tone: "rose",
    badgeLabel: "✗ Lỗi",
    isCancelled: false,
    isActive: false,
    canCancel: false,
    stepText: job.error || job.step || "Tác vụ gặp lỗi",
  };
}

export type TrendAnalysisView = "running" | "queued" | "failed" | "done" | "idle";

export function trendAnalysisView(
  status: string | null | undefined,
  hasAnalysis: boolean
): TrendAnalysisView {
  const s = (status || "").trim().toLowerCase();
  if (s === "running") return "running";
  if (s === "queued") return "queued";
  if (s === "failed") return "failed";
  if (s === "done" || hasAnalysis) return "done";
  return "idle";
}
