-- pragma: foreign_keys=off
-- Migration 044: scope trend_items uniqueness per workspace (WP-3.0, D1, D2).
DROP TABLE IF EXISTS trend_items_new;
CREATE TABLE trend_items_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    url TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    score REAL NOT NULL DEFAULT 0.0,
    analysis_json TEXT,
    fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    analysis_status TEXT,
    analysis_error TEXT,
    workspace_id INTEGER NOT NULL DEFAULT 1,
    analysis_attempts INTEGER NOT NULL DEFAULT 0,
    analysis_retry_at TEXT,
    format_id INTEGER,
    UNIQUE (workspace_id, source, external_id)
);
INSERT INTO trend_items_new (
    id, source, external_id, url, author, caption, published_at,
    metrics_json, score, analysis_json, fetched_at, analysis_status,
    analysis_error, workspace_id, analysis_attempts, analysis_retry_at, format_id
)
SELECT
    id, source, external_id, url, author, caption, published_at,
    metrics_json, score, analysis_json, fetched_at, analysis_status,
    analysis_error, COALESCE(workspace_id, 1), COALESCE(analysis_attempts, 0),
    analysis_retry_at, format_id
FROM trend_items;
DROP TABLE trend_items;
ALTER TABLE trend_items_new RENAME TO trend_items;
CREATE INDEX IF NOT EXISTS idx_trend_items_source_score ON trend_items(source, score DESC);
CREATE INDEX IF NOT EXISTS idx_trend_items_workspace_id ON trend_items(workspace_id);
