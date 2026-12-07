CREATE TABLE IF NOT EXISTS papercraft_renders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    world TEXT NOT NULL,
    preset TEXT NOT NULL CHECK (preset IN ('rise', 'idle')),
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

CREATE INDEX IF NOT EXISTS idx_papercraft_renders_ws
    ON papercraft_renders (workspace_id, id DESC);
