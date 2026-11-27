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

export interface AutoHunterConfig {
  workspace_id: number;
  enabled: boolean;
  interval_hours: 4 | 6 | 12 | 24 | number;
  daily_auto_scan_cap: number;
  quota_reserve_pct: number;
  min_views: number;
  min_outlier_mult: number;
  hot_filter_mode: "or" | "and";
  notify_telegram: boolean;
  last_auto_scan_at: string | null;
  last_trigger_kind: string;
  last_auto_status: string;
  last_auto_summary: string;
  last_new_items: number;
  last_hot_items: number;
  unseen_hot_count: number;
}

export interface AutoQuotaGuard {
  reserve_pct: number;
  max_auto_pct: number;
  youtube_used: number;
  youtube_limit: number;
  youtube_auto_ceiling: number;
  youtube_guarded: boolean;
  apify_used_usd: number | null;
  apify_ceiling_usd: number | null;
  apify_auto_ceiling_usd: number | null;
  apify_guarded: boolean;
}

export interface AutoHunterRun {
  id: number;
  job_id: number | null;
  trigger_kind: string;
  status: string;
  upserted_count: number;
  new_items_count: number;
  hot_items_count: number;
  queued_analysis_count: number;
  suggestions_count: number;
  summary: string;
  created_at: string;
  finished_at: string | null;
}

export interface AutoHunterStatus {
  config: AutoHunterConfig;
  used_scans_today: number;
  remaining_scans_today: number;
  last_auto_scan_label: string;
  next_auto_scan_at: string | null;
  next_run_state:
    | "disabled"
    | "running"
    | "no_sources"
    | "daily_cap_reached"
    | "quota_guarded"
    | "due_now"
    | "scheduled";
  next_run_label: string;
  quota_guard: AutoQuotaGuard;
  recent_runs: AutoHunterRun[];
}

export interface WatchlistResponse {
  watchlist: WatchItem[];
  sources: TrendSourceStatus[];
  scan_readiness: ScanReadiness;
  ai_readiness: AiReadiness;
  link_readiness: LinkReadiness;
  auto_hunter?: AutoHunterStatus;
  workspace_id: number;
}

export interface SourceTestResult {
  source: string;
  ok: boolean;
  state: TrendSourceState;
  message: string;
}

export interface TrendBeat {
  t?: string;
  duration_s?: number;
  role?: string;
  what?: string;
  visual_tags?: string[];
}

export interface TrendAnalysis {
  hook?: string;
  why_it_works?: string;
  structure?: TrendBeat[];
  cut_pace_s?: number;
  text_style?: string;
  music_mood?: string;
  analysis_mode?: "video" | "metadata_only" | string;
  reference_duration_s?: number;
  audio_mode?: "voiceover" | "music_only" | "asmr_original" | string;
  hook_layout?:
    | "big_center_title"
    | "top_banner"
    | "kinetic_words"
    | "clean_bottom"
    | string;
  energy_level?: "calm" | "moderate" | "energetic" | string;
}

export interface TrendItem {
  id: number;
  source: string;
  external_id?: string;
  author?: string;
  title: string;
  url: string;
  score: number;
  metrics?: Record<string, unknown>;
  is_hot?: boolean;
  analysis_status: string;
  analysis_error?: string | null;
  analysis_attempts?: number;
  analysis_retry_at?: string | null;
  analysis: TrendAnalysis | Record<string, unknown> | null;
}

export interface RetryFailedTrendsResponse {
  workspace_id: number;
  reset_count: number;
  queued_ids: number[];
  queued_count: number;
}

export interface SuggestionAssetSummary {
  total: number;
  ready: number;
  generating: number;
  rejected: number;
  failed: number;
}

export interface SuggestionAssetRequest {
  id: number;
  workspace_id: number;
  suggestion_id: number;
  beat_idx: number;
  role: string;
  prompt: string;
  product_id: number | null;
  muse_task_id: number | null;
  shot_id: number | null;
  status: "pending" | "generating" | "ready" | "rejected" | "failed" | string;
  attempts: number;
  error: string | null;
  created_at: string;
  media_url: string | null;
}

export interface SuggestionItem {
  id: number;
  text: string;
  status: string;
  formula: Record<string, unknown>;
  asset_summary?: SuggestionAssetSummary | null;
}

export type FormatStatus = "active" | "fading" | "retired";

export interface FormatStatEntry {
  content_kind: "growth" | "promo" | string;
  angle: string;
  posts: number;
  score: number;
}

export interface FormatItem {
  id: number;
  workspace_id: number;
  name: string;
  hook_type: string;
  structure: TrendBeat[];
  cut_pace_s: number | null;
  audio_mode: string;
  trend_score: number;
  first_seen_at: string;
  last_seen_at: string;
  status: FormatStatus;
  trend_item_count: number;
  stats?: FormatStatEntry[];
}
