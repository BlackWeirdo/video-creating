-- Migration 033: allow 'muse_video' in autopilot_rules.source_mode CHECK constraint.
-- pragma: foreign_keys=off
-- SQLite cannot alter a CHECK constraint in place; rebuild autopilot_rules while preserving autopilot_runs.

DROP TABLE IF EXISTS autopilot_rules_new;
CREATE TABLE autopilot_rules_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    source_mode TEXT NOT NULL CHECK (source_mode IN ('suggestions', 'products_ab', 'rss_feed', 'localize_trends', 'muse_video')),
    feed_url TEXT NOT NULL DEFAULT '',
    target_account_ids_json TEXT NOT NULL DEFAULT '[]',
    daily_cap INTEGER NOT NULL DEFAULT 3 CHECK (daily_cap BETWEEN 1 AND 20),
    min_quality_score REAL NOT NULL DEFAULT 8.0,
    style_preset TEXT NOT NULL DEFAULT 'tiktok_karaoke',
    aspect_ratio TEXT NOT NULL DEFAULT '9:16',
    interval_minutes INTEGER NOT NULL DEFAULT 60,
    last_run_at TEXT,
    last_status TEXT NOT NULL DEFAULT 'idle',
    last_error TEXT,
    total_generated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

INSERT INTO autopilot_rules_new (
    id, workspace_id, name, enabled, source_mode, feed_url,
    target_account_ids_json, daily_cap, min_quality_score,
    style_preset, aspect_ratio, interval_minutes,
    last_run_at, last_status, last_error, total_generated, created_at
)
SELECT
    id, workspace_id, name, enabled, source_mode, feed_url,
    target_account_ids_json, daily_cap, min_quality_score,
    style_preset, aspect_ratio, interval_minutes,
    last_run_at, last_status, last_error, total_generated, created_at
FROM autopilot_rules;

DROP TABLE autopilot_rules;
ALTER TABLE autopilot_rules_new RENAME TO autopilot_rules;

CREATE INDEX IF NOT EXISTS idx_autopilot_rules_workspace
    ON autopilot_rules(workspace_id, enabled, id DESC);
