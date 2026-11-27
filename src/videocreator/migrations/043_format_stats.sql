-- WP-2.5: Format x Angle learning stats table (72h post_metrics + conversions)

CREATE TABLE IF NOT EXISTS format_stats (
    workspace_id INTEGER NOT NULL,
    format_id INTEGER NOT NULL,
    angle TEXT NOT NULL DEFAULT '',
    content_kind TEXT NOT NULL,
    posts INTEGER NOT NULL DEFAULT 0,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    clicks INTEGER NOT NULL DEFAULT 0,
    orders INTEGER NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    score REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (workspace_id, format_id, angle, content_kind)
);
