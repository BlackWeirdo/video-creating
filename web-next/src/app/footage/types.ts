export interface FootageItem {
  id: number;
  media_url: string | null;
  duration_s: number;
  width: number;
  height: number;
  orientation: string;
  product_names: string[];
  status: string;
}

export interface ShotItem {
  id: number;
  footage_id: number | null;
  start_s: number;
  end_s: number;
  duration_s: number;
  description: string;
  tags: string[];
  has_product: boolean;
  product_names: string[];
  quality: number;
  focus_x: number | null;
  media_url: string | null;
}

export interface PapercraftOption {
  id: string;
  label: string;
}

export interface PapercraftWorldOption {
  id: string;
  label: string;
  description?: string;
  presets: PapercraftOption[];
  moods: PapercraftOption[];
}

export interface PapercraftStatus {
  available: boolean;
  renderer: string | null;
  reason: string | null;
  worlds: PapercraftWorldOption[];
  duration: {
    min: number;
    max: number;
    default: number;
  };
}

export type PapercraftRenderStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "failed";

export interface PapercraftRenderItem {
  id: number;
  workspace_id: number;
  world: string;
  preset: string;
  mood: string;
  duration_s: number;
  status: PapercraftRenderStatus;
  error: string | null;
  asset_id: number | null;
  shot_id: number | null;
  render_s: number | null;
  gpu_renderer: string | null;
  created_at: string;
  finished_at: string | null;
  video_url: string | null;
}
