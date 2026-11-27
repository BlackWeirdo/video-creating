-- Migration 038: scope watch_items uniqueness per workspace (WP-1.0).
DROP TABLE IF EXISTS watch_items_new;
CREATE TABLE watch_items_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL CHECK (source IN ('youtube', 'ig_discovery', 'ad_library', 'ig_hashtag', 'tiktok', 'facebook')),
    kind TEXT NOT NULL CHECK (kind IN ('account', 'hashtag', 'keyword', 'page')),
    value TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    workspace_id INTEGER NOT NULL DEFAULT 1,
    UNIQUE (workspace_id, source, kind, value)
);
INSERT INTO watch_items_new (id, source, kind, value, enabled, created_at, workspace_id)
SELECT id, source, kind, value, enabled, created_at, COALESCE(workspace_id, 1) FROM watch_items;
DROP TABLE watch_items;
ALTER TABLE watch_items_new RENAME TO watch_items;
CREATE INDEX IF NOT EXISTS idx_watch_items_workspace_id ON watch_items(workspace_id);
