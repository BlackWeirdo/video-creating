import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  classifyJobDisplay,
  computeJobElapsedSeconds,
  formatElapsedSeconds,
  isSourceHardLocked,
  resolveKindForSource,
  shouldAutoExpandGuide,
  trendAnalysisView,
} from "../app/trends/readiness-utils.ts";
import type {
  AiReadiness,
  ScanReadiness,
  TrendSourceStatus,
} from "../app/trends/types.ts";
import type { JobRecord } from "../lib/api/types.ts";

function makeSource(
  overrides: Partial<TrendSourceStatus>
): TrendSourceStatus {
  return {
    name: "youtube",
    label: "YouTube Shorts",
    kinds: ["keyword", "account"],
    enabled: true,
    state: "ready",
    reason: "Sẵn sàng",
    mode: "official",
    mode_label: "API chính thức",
    requirement_summary: "YOUTUBE_API_KEY",
    format_hint: "Từ khóa",
    notes: "",
    setup_href: "/settings?tab=keys",
    setup_label: "Cài khóa",
    alt_setup_href: null,
    alt_setup_label: null,
    reopens_at: null,
    quota_summary: null,
    warning: null,
    can_test: true,
    last_test: null,
    apify_usage: null,
    ...overrides,
  };
}

describe("trends readiness-utils", () => {
  it("hard-locks only red 'locked' sources while allowing 'temporarily_locked' amber sources", () => {
    assert.equal(isSourceHardLocked(makeSource({ state: "locked" })), true);
    assert.equal(
      isSourceHardLocked(makeSource({ state: "temporarily_locked" })),
      false
    );
    assert.equal(isSourceHardLocked(makeSource({ state: "ready" })), false);
  });

  it("auto-aligns watch kind when switching to a source with restricted kinds", () => {
    const igHashtag = makeSource({ name: "ig_hashtag", kinds: ["hashtag"] });
    assert.equal(resolveKindForSource(igHashtag, "keyword"), "hashtag");
    assert.equal(resolveKindForSource(igHashtag, "hashtag"), "hashtag");
  });

  it("auto-expands guide when blocked, partial, temp-locked, or missing AI, and collapses when healthy", () => {
    const healthySources = [makeSource({ state: "ready" })];
    const healthyScan: ScanReadiness = {
      can_scan: true,
      state: "ready",
      reason: "OK",
      runnable_count: 2,
      skipped_count: 0,
      skipped_items: [],
      ready_sources_count: 1,
      total_sources_count: 6,
      estimated_seconds: 15,
      estimated_min_seconds: 10,
      estimated_max_seconds: 21,
      estimated_label: "2 mục ≈ 10–21 giây",
      eta_learned: false,
      setup_href: "/settings?tab=keys",
    };
    const aiReady: AiReadiness = {
      ready: true,
      providers: ["Claude CLI"],
      warning: null,
      setup_href: "/settings?tab=keys",
    };

    assert.equal(shouldAutoExpandGuide(healthySources, healthyScan, aiReady), false);
    assert.equal(
      shouldAutoExpandGuide(
        healthySources,
        { ...healthyScan, can_scan: false, state: "blocked" },
        aiReady
      ),
      true
    );
    assert.equal(
      shouldAutoExpandGuide(
        healthySources,
        { ...healthyScan, state: "partial", skipped_count: 1 },
        aiReady
      ),
      true
    );
    assert.equal(
      shouldAutoExpandGuide(
        healthySources,
        healthyScan,
        { ...aiReady, ready: false, warning: "Thiếu AI" }
      ),
      true
    );
    assert.equal(
      shouldAutoExpandGuide(
        [makeSource({ state: "temporarily_locked" })],
        healthyScan,
        aiReady
      ),
      true
    );
  });

  it("classifies job statuses cleanly and neutralizes stale 'Đang khởi chạy...' text on done jobs", () => {
    const baseJob: JobRecord = {
      id: 1,
      workspace_id: 1,
      kind: "scan_trends",
      lane: "io",
      status: "done",
      progress: 1.0,
      step: "Đang khởi chạy scan_trends...",
      error: null,
      log_tail: null,
      created_at: "2026-11-26T01:59:39Z",
      started_at: "2026-11-26T01:59:39Z",
      finished_at: "2026-11-26T01:59:53Z",
    };
    const doneDisp = classifyJobDisplay(baseJob);
    assert.equal(doneDisp.tone, "emerald");
    assert.equal(doneDisp.badgeLabel, "✓ Hoàn tất");
    assert.equal(doneDisp.stepText, "Hoàn tất");
    assert.equal(doneDisp.canCancel, false);

    const cancelledDisp = classifyJobDisplay({
      ...baseJob,
      status: "failed",
      error: "Đã hủy bởi người dùng",
      step: "Đã hủy bởi người dùng",
    });
    assert.equal(cancelledDisp.isCancelled, true);
    assert.equal(cancelledDisp.tone, "neutral");
    assert.equal(cancelledDisp.badgeLabel, "Đã hủy");

    const queuedDisp = classifyJobDisplay({
      ...baseJob,
      status: "queued",
      step: "",
    });
    assert.equal(queuedDisp.canCancel, true);
    assert.equal(queuedDisp.badgeLabel, "Đang chờ");

    assert.equal(computeJobElapsedSeconds(baseJob, Date.now()), 14);
    assert.equal(formatElapsedSeconds(14), "00:14");
    assert.equal(formatElapsedSeconds(125), "02:05");

    const zeroSkippedDisp = classifyJobDisplay({
      ...baseJob,
      step: "Hoàn tất: 0 xu hướng, bỏ qua 1 nguồn",
      log_tail:
        "Hoàn tất: 0 xu hướng, bỏ qua 1 nguồn | Nguồn lỗi/bỏ qua: youtube: HTTP 401",
    });
    assert.equal(zeroSkippedDisp.tone, "rose");
    assert.equal(zeroSkippedDisp.badgeLabel, "⚠ Nguồn quét báo lỗi");

    const partialSkippedDisp = classifyJobDisplay({
      ...baseJob,
      step: "Hoàn tất: 12 xu hướng, bỏ qua 1 nguồn",
      log_tail:
        "Hoàn tất: 12 xu hướng, bỏ qua 1 nguồn | Nguồn lỗi/bỏ qua: youtube: HTTP 401",
    });
    assert.equal(partialSkippedDisp.tone, "amber");
    assert.equal(partialSkippedDisp.badgeLabel, "⚠ Hoàn tất một phần");
  });

  it("prioritizes latest job status over stale analysis in trendAnalysisView", () => {
    assert.equal(trendAnalysisView("failed", true), "failed");
    assert.equal(trendAnalysisView("failed", false), "failed");
    assert.equal(trendAnalysisView("done", false), "done");
    assert.equal(trendAnalysisView("", true), "done");
    assert.equal(trendAnalysisView(null, true), "done");
    assert.equal(trendAnalysisView("running", true), "running");
    assert.equal(trendAnalysisView("QUEUED", true), "queued");
    assert.equal(trendAnalysisView(undefined, false), "idle");
    assert.equal(trendAnalysisView("", false), "idle");
  });
});
