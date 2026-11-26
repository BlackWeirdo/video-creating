-- Migration 034: Per-workspace Auto Trend Hunter config, schedule catch-up, hot filters, and quota guard

CREATE TABLE IF NOT EXISTS trend_auto_configs (
    workspace_id INTEGER PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    interval_hours INTEGER NOT NULL DEFAULT 12 CHECK (interval_hours IN (4, 6, 12, 24)),
    daily_auto_scan_cap INTEGER NOT NULL DEFAULT 2 CHECK (daily_auto_scan_cap >= 1 AND daily_auto_scan_cap <= 6),
    quota_reserve_pct INTEGER NOT NULL DEFAULT 20 CHECK (quota_reserve_pct >= 0 AND quota_reserve_pct <= 50),
    min_views INTEGER NOT NULL DEFAULT 10000 CHECK (min_views >= 0),
    min_outlier_mult REAL NOT NULL DEFAULT 1.5 CHECK (min_outlier_mult >= 0.0),
    hot_filter_mode TEXT NOT NULL DEFAULT 'or' CHECK (hot_filter_mode IN ('or', 'and')),
    notify_telegram INTEGER NOT NULL DEFAULT 1,
    last_auto_scan_at TEXT,
    last_trigger_kind TEXT NOT NULL DEFAULT '',
    last_auto_status TEXT NOT NULL DEFAULT 'idle',
    last_auto_summary TEXT NOT NULL DEFAULT '',
    last_new_items INTEGER NOT NULL DEFAULT 0,
    last_hot_items INTEGER NOT NULL DEFAULT 0,
    unseen_hot_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS trend_auto_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL DEFAULT 1,
    job_id INTEGER,
    trigger_kind TEXT NOT NULL DEFAULT 'scheduled' CHECK (trigger_kind IN ('startup_catchup', 'scheduled')),
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'quota_guarded', 'failed')),
    scanned_sources INTEGER NOT NULL DEFAULT 0,
    upserted_count INTEGER NOT NULL DEFAULT 0,
    new_items_count INTEGER NOT NULL DEFAULT 0,
    hot_items_count INTEGER NOT NULL DEFAULT 0,
    queued_analysis_count INTEGER NOT NULL DEFAULT 0,
    suggestions_count INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_trend_auto_runs_ws_created
    ON trend_auto_runs(workspace_id, created_at DESC);
