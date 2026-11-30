export type SocialPlatform =
  | "facebook"
  | "instagram"
  | "threads"
  | "tiktok"
  | "youtube";

export const REJECT_REASONS = [
  { code: "boring_hook", label: "Mở đầu nhạt" },
  { code: "wrong_product", label: "Sai / thiếu sản phẩm" },
  { code: "ugly_visual", label: "Hình xấu / nền tạm" },
  { code: "bad_voice", label: "Giọng đọc chưa ổn" },
  { code: "wrong_text", label: "Sai chữ / phụ đề" },
  { code: "off_trend", label: "Lệch nhịp xu hướng" },
  { code: "off_brand", label: "Lệch phong cách kênh" },
  { code: "other", label: "Lý do khác" },
] as const;

export type RejectReasonCode = (typeof REJECT_REASONS)[number]["code"];

export const HARD_GATE_LABELS: Record<string, string> = {
  backdrop_only: "Chỉ có nền Studio chuyển động (chưa có cảnh quay hoặc cảnh AI)",
  product_late: "Sản phẩm xuất hiện trễ sau 2 giây đầu",
  unverified_claims: "Còn tuyên bố thông số chưa đối chiếu dữ kiện sản phẩm",
  fidelity_failed: "Có cảnh AI không khớp ngoại hình sản phẩm",
  fidelity_unchecked:
    "Chưa kiểm được cảnh AI có đúng sản phẩm không (Vision AI lỗi/hết hạn mức)",
};

export interface ApprovalVideo {
  id: number;
  engine: string;
  status: string;
  aspect_ratio: string;
  style_preset: string;
  duration_s: number | null;
  output_url: string | null;
  quality_score: number | null;
  unsupported_claims: string[];
  plan: { title?: string };
  qc: { passed?: boolean; issues?: string[]; hard_gates?: string[] };
}

export interface ChannelAccount {
  id: number;
  platform: string;
  external_id: string;
  name: string;
  lang: string;
  approval_mode: string;
  autopilot_min_score: number;
  slots: string[];
  enabled: boolean;
  has_token: boolean;
  profile_url?: string;
}

export interface PostItem {
  id: number;
  video_id: number;
  platform: string;
  account_name: string;
  status: string;
  scheduled_at: string;
  permalink: string | null;
  error: string | null;
}

export interface PerfItem {
  post_id: number;
  video_id: number;
  title: string;
  platform: string;
  account_name: string;
  checkpoints: Record<
    string,
    { views?: number | null; likes?: number | null; comments?: number | null } | null
  >;
}
