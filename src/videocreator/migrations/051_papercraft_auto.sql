-- Migration 051: channel papercraft world selection and papercraft_render_id on asset_requests (Papercraft P3).
ALTER TABLE channel_profiles ADD COLUMN papercraft_worlds_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE asset_requests ADD COLUMN papercraft_render_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_asset_requests_papercraft ON asset_requests (papercraft_render_id);
