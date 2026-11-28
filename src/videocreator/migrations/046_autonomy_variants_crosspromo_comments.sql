ALTER TABLE campaigns ADD COLUMN autonomy_changed_at TEXT;
ALTER TABLE campaigns ADD COLUMN hook_variants INTEGER NOT NULL DEFAULT 1 CHECK (hook_variants BETWEEN 1 AND 3);
UPDATE campaigns SET autonomy_changed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE autonomy_level = 2;

ALTER TABLE content_items ADD COLUMN chosen_video_id INTEGER;
ALTER TABLE content_items ADD COLUMN cross_promotion_id INTEGER;

ALTER TABLE accounts ADD COLUMN profile_url TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS cross_promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_workspace_id INTEGER NOT NULL,
    target_workspace_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (source_workspace_id, target_workspace_id),
    CHECK (source_workspace_id != target_workspace_id)
);

CREATE TABLE IF NOT EXISTS comment_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    external_comment_id TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    comment_text TEXT NOT NULL,
    commented_at TEXT,
    draft_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'drafted', 'sent', 'dismissed', 'failed')),
    reply_external_id TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (account_id, external_comment_id)
);
CREATE INDEX IF NOT EXISTS idx_comment_replies_ws_status ON comment_replies(workspace_id, status);
