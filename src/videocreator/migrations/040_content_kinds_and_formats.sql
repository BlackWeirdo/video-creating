-- Migration 040: suggestion content kinds (growth/promo) and formats library (WP-1.5, WP-1.7).
ALTER TABLE suggestions ADD COLUMN content_kind TEXT NOT NULL DEFAULT 'promo' CHECK (content_kind IN ('growth', 'promo'));
ALTER TABLE suggestions ADD COLUMN offer_id INTEGER;
ALTER TABLE suggestions ADD COLUMN format_id INTEGER;

ALTER TABLE trend_items ADD COLUMN format_id INTEGER;

CREATE TABLE IF NOT EXISTS formats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    hook_type TEXT NOT NULL DEFAULT '',
    structure_json TEXT NOT NULL DEFAULT '[]',
    cut_pace_s REAL,
    audio_mode TEXT NOT NULL DEFAULT '',
    trend_score REAL NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'fading', 'retired'))
);

CREATE INDEX IF NOT EXISTS idx_formats_ws_status ON formats(workspace_id, status, trend_score DESC);
