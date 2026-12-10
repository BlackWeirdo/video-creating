-- pragma: foreign_keys=off
-- Migration 052: add the 'approved' stage to content_items.
DROP TABLE IF EXISTS content_items_new;
CREATE TABLE content_items_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('growth', 'promo')),
    stage TEXT NOT NULL DEFAULT 'idea' CHECK (stage IN (
        'idea', 'accepted', 'assets', 'scripting', 'rendering',
        'qa', 'ready', 'approved', 'scheduled', 'posted', 'failed', 'dropped'
    )),
    suggestion_id INTEGER UNIQUE,
    video_id INTEGER,
    format_id INTEGER,
    angle TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_action_at TEXT,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    series_id INTEGER,
    promotion_id INTEGER,
    chosen_video_id INTEGER,
    cross_promotion_id INTEGER
);
INSERT INTO content_items_new (
    id, campaign_id, workspace_id, kind, stage,
    suggestion_id, video_id, format_id, angle, attempts,
    next_action_at, error, created_at, updated_at,
    series_id, promotion_id, chosen_video_id, cross_promotion_id
)
SELECT
    id, campaign_id, workspace_id, kind, stage,
    suggestion_id, video_id, format_id, angle, attempts,
    next_action_at, error, created_at, updated_at,
    series_id, promotion_id, chosen_video_id, cross_promotion_id
FROM content_items;
DROP TABLE content_items;
ALTER TABLE content_items_new RENAME TO content_items;
CREATE INDEX IF NOT EXISTS idx_content_items_campaign_stage ON content_items(campaign_id, stage);
