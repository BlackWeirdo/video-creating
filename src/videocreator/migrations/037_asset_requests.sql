-- Migration 037: beat-level AI asset generation requests for suggestions
CREATE TABLE IF NOT EXISTS asset_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    suggestion_id INTEGER NOT NULL,
    beat_idx INTEGER NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    prompt TEXT NOT NULL,
    product_id INTEGER,
    muse_task_id INTEGER,
    shot_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'generating', 'ready', 'rejected', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (suggestion_id, beat_idx)
);

CREATE INDEX IF NOT EXISTS idx_asset_requests_suggestion
    ON asset_requests(suggestion_id, beat_idx);

CREATE INDEX IF NOT EXISTS idx_asset_requests_shot
    ON asset_requests(shot_id);
