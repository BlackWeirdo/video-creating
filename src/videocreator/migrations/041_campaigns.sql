-- Migration 041: campaigns and content_items tables for Campaign Conductor (WP-1.9).
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    daily_target INTEGER NOT NULL DEFAULT 2,
    autonomy_level INTEGER NOT NULL DEFAULT 1 CHECK (autonomy_level IN (1, 2, 3)),
    budgets_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_campaigns_ws_status ON campaigns(workspace_id, status);

CREATE TABLE IF NOT EXISTS content_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('growth', 'promo')),
    stage TEXT NOT NULL DEFAULT 'idea' CHECK (stage IN (
        'idea', 'accepted', 'assets', 'scripting', 'rendering',
        'qa', 'ready', 'scheduled', 'posted', 'failed', 'dropped'
    )),
    suggestion_id INTEGER UNIQUE,
    video_id INTEGER,
    format_id INTEGER,
    angle TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_action_at TEXT,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_content_items_campaign_stage ON content_items(campaign_id, stage);
