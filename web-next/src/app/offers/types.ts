import type { Product } from "@/app/products/types";

export type OfferKind = "own" | "affiliate";
export type OfferStatus = "active" | "paused" | "expired";

export interface OfferProfile {
  usp: string[];
  pains: string[];
  personas: string[];
  objections: string[];
  cta: string;
  compliance_notes: string;
}

export interface OfferCheckInfo {
  status?: "ok" | "unverified" | "blocked";
  reason?: string;
  dead_link?: boolean;
}

export interface Offer {
  id: number;
  workspace_id: number;
  product_id: number;
  name: string;
  kind: OfferKind;
  source_url: string;
  affiliate_url: string;
  network: string;
  price: number | null;
  currency: string;
  commission_pct: number | null;
  profile: OfferProfile;
  status: OfferStatus;
  attributable?: boolean;
  checked_at?: string | null;
  check?: OfferCheckInfo;
  last_checked_at: string | null;
  created_at: string;
  product: Product | null;
}
