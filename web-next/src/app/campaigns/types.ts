import type {
  SuggestionAssetRequest,
  SuggestionAssetSummary,
} from "@/app/trends/types";

export type CampaignStatus = "active" | "paused" | "ended";

export type ContentKind = "growth" | "promo";

export type ContentStage =
  | "idea"
  | "accepted"
  | "assets"
  | "scripting"
  | "rendering"
  | "qa"
  | "ready"
  | "approved"
  | "scheduled"
  | "posted"
  | "failed"
  | "dropped";

export interface CampaignOfferSummary {
  id: number;
  name: string;
  kind: "own" | "affiliate" | string;
  status: "active" | "paused" | "expired" | string;
  product_id: number;
}

export interface CampaignBudgets {
  muse_tasks_per_day?: number;
  renders_per_day?: number;
}

export interface AutonomyEligibility {
  eligible: boolean;
  clean: number;
  needed: number;
  reason: string;
}

export interface AutonomyLevel3Eligibility {
  eligible: boolean;
  days_at_level2: number;
  auto_approved: number;
  needed_days: number;
  needed_approved: number;
  reason: string;
}

export interface CampaignRecord {
  id: number;
  workspace_id: number;
  offer_id: number | null;
  offer: CampaignOfferSummary | null;
  name: string;
  status: CampaignStatus;
  daily_target: number;
  autonomy_level: number;
  autonomy_changed_at?: string | null;
  autonomy_eligibility?: AutonomyEligibility;
  autonomy_level3_eligibility?: AutonomyLevel3Eligibility;
  hook_variants?: number;
  accept_promotions?: boolean;
  budgets: CampaignBudgets;
  stage_counts: Record<string, number>;
  hold_reason?: string | null;
  created_at: string;
}

export interface ContentItemRecord {
  id: number;
  campaign_id: number;
  workspace_id: number;
  kind: ContentKind;
  stage: ContentStage;
  suggestion_id: number | null;
  suggestion_text: string;
  video_id: number | null;
  chosen_video_id?: number | null;
  video_title: string;
  video_status: string | null;
  quality_score: number | null;
  format_id: number | null;
  angle: string;
  attempts: number;
  next_action_at: string | null;
  error: string | null;
  asset_summary: SuggestionAssetSummary | null;
  created_at: string;
  updated_at: string;
}

export interface ConductorTickResult {
  created: number;
  series?: number;
  cross_promo?: number;
  advanced: number;
  auto_scheduled?: number;
  variants_resolved?: number;
  failed: number;
  held_by_budget: number;
  held_backlog?: number;
  held_no_footage?: number;
  no_candidates: number;
  offer_inactive: number;
  explore?: number;
  exploit?: number;
}

export interface KanbanColumnSpec {
  id: string;
  label: string;
  stages: ContentStage[];
}

export interface CampaignVideoResult {
  video_id: number;
  title: string;
  kind: ContentKind;
  posts: number;
  views: number;
  clicks: number;
  orders: number;
  revenue: number;
  commission: number;
  commission_per_1k_views: number | null;
}

export interface CsvPreviewResponse {
  columns: string[];
  rows: string[][];
  delimiter: string;
}

export interface CsvImportResponse {
  imported: number;
  matched: number;
  unmatched: string[];
  skipped_rows: number;
  replaced: number;
}

export const KANBAN_COLUMNS: KanbanColumnSpec[] = [
  { id: "idea", label: "Ý tưởng", stages: ["idea", "accepted"] },
  { id: "assets", label: "Sinh cảnh", stages: ["assets"] },
  { id: "scripting", label: "Kịch bản", stages: ["scripting"] },
  { id: "rendering", label: "Dựng", stages: ["rendering"] },
  { id: "qa", label: "Kiểm định", stages: ["qa"] },
  { id: "ready", label: "Sẵn sàng", stages: ["ready"] },
  { id: "approved", label: "Đã duyệt · chờ lịch", stages: ["approved"] },
  { id: "scheduled", label: "Đã lên lịch", stages: ["scheduled"] },
  { id: "posted", label: "Đã đăng", stages: ["posted"] },
];

export type { SuggestionAssetRequest, SuggestionAssetSummary };
