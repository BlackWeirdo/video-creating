export type TrendSourceState = "ready" | "temporarily_locked" | "locked";

export interface WatchItem {
  id: number;
  source: string;
  kind: string;
  value: string;
  enabled: number;
  workspace_id?: number;
}

export interface SourceLastTest {
  ok: boolean;
  message: string;
  checked_at: string;
}

export interface ApifyUsageInfo {
  used_usd: number | null;
  ceiling_usd: number | null;
  checked_at: string;
}

export interface TrendSourceStatus {
  name: string;
  label: string;
  kinds: string[];
  enabled: boolean;
  state: TrendSourceState;
  reason: string;
  mode: "apify" | "official";
  mode_label: string;
  requirement_summary: string;
  format_hint: string;
  notes: string;
  setup_href: string;
  setup_label: string;
  alt_setup_href: string | null;
  alt_setup_label: string | null;
  reopens_at: string | null;
  quota_summary: string | null;
  warning: string | null;
  can_test: boolean;
  last_test: SourceLastTest | null;
  apify_usage: ApifyUsageInfo | null;
}

export interface SkippedWatchItem {
  id: number;
  source: string;
  source_label: string;
  kind: string;
  value: string;
  state: TrendSourceState;
  reason: string;
}

export interface ScanReadiness {
  can_scan: boolean;
  state: "ready" | "partial" | "blocked";
  reason: string;
  runnable_count: number;
  skipped_count: number;
  skipped_items: SkippedWatchItem[];
  ready_sources_count: number;
  total_sources_count: number;
  estimated_seconds: number;
  estimated_min_seconds: number;
  estimated_max_seconds: number;
  estimated_label: string;
  eta_learned: boolean;
  setup_href: string;
}

export interface AiReadiness {
  ready: boolean;
  providers: string[];
  warning: string | null;
  setup_href: string;
}

export interface LinkReadiness {
  ready: boolean;
  state: TrendSourceState;
  used_today: number;
  daily_limit: number;
  supported_platforms: string[];
  reason: string | null;
}

export interface WatchlistResponse {
  watchlist: WatchItem[];
  sources: TrendSourceStatus[];
  scan_readiness: ScanReadiness;
  ai_readiness: AiReadiness;
  link_readiness: LinkReadiness;
  workspace_id: number;
}

export interface SourceTestResult {
  source: string;
  ok: boolean;
  state: TrendSourceState;
  message: string;
}

export interface TrendItem {
  id: number;
  source: string;
  title: string;
  url: string;
  score: number;
  analysis_status: string;
  analysis: Record<string, unknown> | null;
}

export interface SuggestionItem {
  id: number;
  text: string;
  status: string;
  formula: Record<string, unknown>;
}
