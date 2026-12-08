-- Reset crash-loop attempt counters inflated by past waiting_quota cycles; keep 1 for in-flight running jobs.
UPDATE jobs
SET attempts = CASE WHEN status = 'running' THEN 1 ELSE 0 END
WHERE status IN ('queued', 'running', 'waiting_quota');
