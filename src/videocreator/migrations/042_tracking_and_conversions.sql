-- Migration 042: tracked_links, conversions, offer precheck cache, and channel bio page columns (WP-2.1..WP-2.4).
CREATE TABLE IF NOT EXISTS tracked_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL UNIQUE,
    video_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('utm', 'affiliate')),
    target_url TEXT NOT NULL,
    tracked_url TEXT NOT NULL,
    sub_id TEXT NOT NULL UNIQUE,
    attributable INTEGER NOT NULL DEFAULT 1 CHECK (attributable IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_tracked_links_video ON tracked_links(video_id);

CREATE TABLE IF NOT EXISTS conversions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    sub_id TEXT NOT NULL,
    post_id INTEGER,
    video_id INTEGER,
    offer_id INTEGER,
    clicks INTEGER NOT NULL DEFAULT 0,
    orders INTEGER NOT NULL DEFAULT 0,
    revenue REAL NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (workspace_id, source, sub_id, period_start, period_end)
);

CREATE INDEX IF NOT EXISTS idx_conversions_post ON conversions(post_id);

ALTER TABLE offers ADD COLUMN checked_at TEXT;
ALTER TABLE offers ADD COLUMN check_json TEXT NOT NULL DEFAULT '{}';

ALTER TABLE channel_profiles ADD COLUMN bio_key TEXT NOT NULL DEFAULT '';
ALTER TABLE channel_profiles ADD COLUMN bio_url TEXT NOT NULL DEFAULT '';
ALTER TABLE channel_profiles ADD COLUMN bio_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE channel_profiles ADD COLUMN bio_published_at TEXT;
