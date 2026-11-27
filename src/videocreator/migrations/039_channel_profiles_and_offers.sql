-- Migration 039: channel profiles and offers (WP-1.1, WP-1.2).
CREATE TABLE IF NOT EXISTS channel_profiles (
    workspace_id INTEGER PRIMARY KEY,
    stage TEXT NOT NULL DEFAULT 'launch' CHECK (stage IN ('launch', 'growth', 'monetize')),
    stage_suggestion TEXT NOT NULL DEFAULT '' CHECK (stage_suggestion IN ('', 'launch', 'growth', 'monetize')),
    persona_json TEXT NOT NULL DEFAULT '{}',
    goal_mix_json TEXT NOT NULL DEFAULT '{}',
    stage_rules_json TEXT NOT NULL DEFAULT '{}',
    daily_post_cap INTEGER NOT NULL DEFAULT 3,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('own', 'affiliate')),
    source_url TEXT NOT NULL DEFAULT '',
    affiliate_url TEXT NOT NULL DEFAULT '',
    network TEXT NOT NULL DEFAULT '',
    price REAL,
    currency TEXT NOT NULL DEFAULT 'VND',
    commission_pct REAL,
    profile_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'expired')),
    last_checked_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_offers_workspace ON offers(workspace_id, status);
