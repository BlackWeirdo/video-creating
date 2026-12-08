-- pragma: foreign_keys=off
-- Migration 050: allow the 'glide' camera preset in papercraft_renders (P2A).
DROP TABLE IF EXISTS papercraft_renders_new;
CREATE TABLE papercraft_renders_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    world TEXT NOT NULL,
    preset TEXT NOT NULL CHECK (preset IN ('rise', 'idle', 'glide')),
    mood TEXT NOT NULL DEFAULT 'day' CHECK (mood IN ('day', 'golden', 'dusk', 'night')),
    duration_s REAL NOT NULL CHECK (duration_s >= 4 AND duration_s <= 15),
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    error TEXT,
    asset_id INTEGER,
    shot_id INTEGER,
    render_s REAL,
    gpu_renderer TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    finished_at TEXT
);
INSERT INTO papercraft_renders_new (
    id, workspace_id, world, preset, mood, duration_s, status,
    error, asset_id, shot_id, render_s, gpu_renderer, created_at, finished_at
)
SELECT
    id, workspace_id, world, preset, mood, duration_s, status,
    error, asset_id, shot_id, render_s, gpu_renderer, created_at, finished_at
FROM papercraft_renders;
DROP TABLE papercraft_renders;
ALTER TABLE papercraft_renders_new RENAME TO papercraft_renders;
CREATE INDEX IF NOT EXISTS idx_papercraft_renders_ws
    ON papercraft_renders (workspace_id, id DESC);
