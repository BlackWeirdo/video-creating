-- Migration 035: automatic retry tracking for failed trend structure analyses
ALTER TABLE trend_items ADD COLUMN analysis_attempts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE trend_items ADD COLUMN analysis_retry_at TEXT;
