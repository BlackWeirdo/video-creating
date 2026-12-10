export type ChannelStage = "launch" | "growth" | "monetize";

export interface ChannelPersona {
  voice: string;
  audience: string;
  visual_style: string;
  do: string[];
  dont: string[];
}

export interface StageGoalMix {
  growth: number;
  promo: number;
}

export type BioCtaKind = "zalo" | "telegram" | "email";

export interface BioCtaItem {
  kind: BioCtaKind;
  label: string;
  url: string;
}

export interface ChannelProfileData {
  workspace_id: number;
  stage: ChannelStage;
  stage_suggestion: "" | ChannelStage;
  persona: ChannelPersona;
  goal_mix: Record<ChannelStage, StageGoalMix>;
  current_mix: StageGoalMix;
  stage_rules: Partial<Record<ChannelStage, { min_posts?: number }>>;
  daily_post_cap: number;
  bio_url?: string;
  bio_published_at?: string | null;
  bio_ctas?: BioCtaItem[];
  presenter_character_id?: number | null;
  papercraft_worlds?: string[];
  updated_at: string;
}

export interface CharacterOption {
  id: number;
  name: string;
}

export interface BootstrapWatchItem {
  source: string;
  kind: string;
  value: string;
}

export interface ChannelBootstrapDraft {
  workspace_id: number;
  niche: string;
  offer_id: number | null;
  ready_sources: string[];
  watch_items: BootstrapWatchItem[];
  hot_thresholds: {
    min_views: number;
    min_outlier_mult: number;
  };
  persona: ChannelPersona;
}

export const STAGE_OPTIONS: Array<{
  value: ChannelStage;
  label: string;
  hint: string;
}> = [
  {
    value: "launch",
    label: "Khởi động (Launch)",
    hint: "Ưu tiên nội dung kéo tương tác và xây tệp người xem nền tảng (mặc định 95% Growth / 5% Promo).",
  },
  {
    value: "growth",
    label: "Tăng trưởng (Growth)",
    hint: "Mở rộng tệp khán giả ổn định kết hợp lồng ghép sản phẩm chọn lọc (mặc định 80% Growth / 20% Promo).",
  },
  {
    value: "monetize",
    label: "Chuyển đổi (Monetize)",
    hint: "Tăng tần suất nội dung bán hàng/affiliate khi kênh đã có độ tin cậy (mặc định 60% Growth / 40% Promo).",
  },
];

export const STAGE_LABELS: Record<ChannelStage, string> = {
  launch: "Khởi động (Launch)",
  growth: "Tăng trưởng (Growth)",
  monetize: "Chuyển đổi (Monetize)",
};

export const DEFAULT_GOAL_MIX: Record<ChannelStage, StageGoalMix> = {
  launch: { growth: 95, promo: 5 },
  growth: { growth: 80, promo: 20 },
  monetize: { growth: 60, promo: 40 },
};
