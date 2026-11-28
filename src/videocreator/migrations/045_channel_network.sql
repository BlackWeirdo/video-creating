-- Migration 045: channel network health, series, promotions, offer scout & presenter/CTA columns (WP-3.1..WP-3.6).

CREATE TABLE IF NOT EXISTS channel_stats (
    account_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    followers INTEGER,
    posts INTEGER NOT NULL DEFAULT 0,
    median_views_72h REAL,
    collected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (account_id, day)
);

CREATE TABLE IF NOT EXISTS series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    format_id INTEGER,
    cadence TEXT NOT NULL DEFAULT 'daily' CHECK (cadence IN ('daily', 'weekdays', 'weekly')),
    title_template TEXT NOT NULL DEFAULT '',
    next_number INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_series_ws ON series(workspace_id, enabled);

CREATE TABLE IF NOT EXISTS promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    audience_brief TEXT NOT NULL DEFAULT '',
    start_day TEXT,
    end_day TEXT,
    max_items_per_channel INTEGER NOT NULL DEFAULT 10,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS promotion_assignments (
    promotion_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    fit_score REAL NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    selected INTEGER NOT NULL DEFAULT 0 CHECK (selected IN (0, 1)),
    offer_id INTEGER,
    assigned_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (promotion_id, workspace_id)
);

CREATE TABLE IF NOT EXISTS offer_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    network TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    affiliate_url TEXT NOT NULL DEFAULT '',
    price REAL,
    currency TEXT NOT NULL DEFAULT 'VND',
    commission_pct REAL,
    rating REAL,
    reviews INTEGER,
    opportunity_score REAL NOT NULL DEFAULT 0,
    score_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'promoted', 'ignored')),
    offer_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (workspace_id, url)
);

ALTER TABLE content_items ADD COLUMN series_id INTEGER;
ALTER TABLE content_items ADD COLUMN promotion_id INTEGER;
ALTER TABLE campaigns ADD COLUMN accept_promotions INTEGER NOT NULL DEFAULT 0 CHECK (accept_promotions IN (0, 1));
ALTER TABLE channel_profiles ADD COLUMN presenter_character_id INTEGER;
ALTER TABLE channel_profiles ADD COLUMN bio_ctas_json TEXT NOT NULL DEFAULT '[]';
