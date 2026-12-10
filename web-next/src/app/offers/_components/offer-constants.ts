import type { OfferStatus } from "@/app/offers/types";

export const NETWORK_OPTIONS = [
  { value: "", label: "Tự bán / Không qua sàn" },
  { value: "shopee", label: "Shopee Affiliate" },
  { value: "tiktok_shop", label: "TikTok Shop" },
  { value: "lazada", label: "Lazada" },
  { value: "accesstrade", label: "Accesstrade" },
  { value: "other", label: "Mạng lưới khác" },
];

export const STATUS_LABELS: Record<OfferStatus, string> = {
  active: "Đang hoạt động",
  paused: "Tạm dừng",
  expired: "Đã hết hạn",
};

export function splitLines(val: string): string[] {
  return val
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}
