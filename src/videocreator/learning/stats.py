"""Aggregates 72h post metrics and attributed conversions into `format_stats` (WP-2.5, D17, D18)."""
from __future__ import annotations

import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

from videocreator.db import get_write_conn, query_all
from videocreator.paths import AppPaths
from videocreator.timeutil import utc_now, utc_now_iso


def _resolve_db_file(db: Path | AppPaths) -> Path:
    return db.db_file if isinstance(db, AppPaths) else Path(db)


def refresh_format_stats(
    db: Path | AppPaths,
    now_dt: datetime | None = None,
) -> int:
    """Recomputes `format_stats` atomically from `posted` posts with a `72h` checkpoint (D17, D18).

    Returns the number of `(workspace_id, format_id, angle, content_kind)` rows written.
    """
    db_file = _resolve_db_file(db)
    updated_iso = utc_now_iso(utc_now(now_dt))

    with get_write_conn(db_file) as conn:
        # Workspace median of per-post 72h engagement (`views + 5*likes + 20*shares`) across all posted 72h posts
        ws_post_rows = conn.execute(
            """
            SELECT COALESCE(s.workspace_id, v.workspace_id, 1) AS ws_id,
                   COALESCE(m.views, 0) + 5 * COALESCE(m.likes, 0) + 20 * COALESCE(m.shares, 0) AS engagement
            FROM posts p
            JOIN post_metrics m ON m.post_id = p.id AND m.checkpoint = '72h'
            JOIN videos v ON v.id = p.video_id
            LEFT JOIN suggestions s ON s.id = v.suggestion_id
            WHERE p.status = 'posted'
            """
        ).fetchall()

        eng_by_ws: dict[int, list[float]] = {}
        for r in ws_post_rows:
            ws_id = int(r["ws_id"])
            eng_by_ws.setdefault(ws_id, []).append(float(r["engagement"] or 0.0))

        median_by_ws: dict[int, float] = {
            ws_id: float(statistics.median(vals)) if vals else 0.0
            for ws_id, vals in eng_by_ws.items()
        }

        # Per-post 72h metrics + attributed conversions for suggestions linked to a format (D17)
        stat_rows = conn.execute(
            """
            SELECT s.workspace_id AS workspace_id,
                   s.format_id AS format_id,
                   COALESCE(s.content_kind, 'promo') AS content_kind,
                   COALESCE(json_extract(s.formula_json, '$.angle'), '') AS raw_angle,
                   COUNT(*) AS posts,
                   SUM(COALESCE(m.views, 0)) AS views,
                   SUM(COALESCE(m.likes, 0)) AS likes,
                   SUM(COALESCE(m.shares, 0)) AS shares,
                   SUM(COALESCE(conv.clicks, 0)) AS clicks,
                   SUM(COALESCE(conv.orders, 0)) AS orders,
                   SUM(COALESCE(conv.commission, 0.0)) AS commission
            FROM posts p
            JOIN post_metrics m ON m.post_id = p.id AND m.checkpoint = '72h'
            JOIN videos v ON v.id = p.video_id
            JOIN suggestions s ON s.id = v.suggestion_id
            LEFT JOIN (
                SELECT workspace_id,
                       post_id,
                       SUM(COALESCE(clicks, 0)) AS clicks,
                       SUM(COALESCE(orders, 0)) AS orders,
                       SUM(COALESCE(commission, 0.0)) AS commission
                FROM conversions
                WHERE post_id IS NOT NULL
                GROUP BY workspace_id, post_id
            ) conv ON conv.post_id = p.id AND conv.workspace_id = s.workspace_id
            WHERE p.status = 'posted'
              AND s.format_id IS NOT NULL
            GROUP BY
                s.workspace_id,
                s.format_id,
                CASE
                    WHEN COALESCE(s.content_kind, 'promo') = 'promo'
                    THEN TRIM(COALESCE(json_extract(s.formula_json, '$.angle'), ''))
                    ELSE ''
                END,
                COALESCE(s.content_kind, 'promo')
            """
        ).fetchall()

        conn.execute("DELETE FROM format_stats")

        written = 0
        for row in stat_rows:
            ws_id = int(row["workspace_id"])
            fmt_id = int(row["format_id"])
            kind = str(row["content_kind"] or "promo").strip().lower()
            angle = str(row["raw_angle"] or "").strip() if kind == "promo" else ""

            posts_cnt = int(row["posts"] or 0)
            views = int(row["views"] or 0)
            likes = int(row["likes"] or 0)
            shares = int(row["shares"] or 0)
            clicks = int(row["clicks"] or 0)
            orders = int(row["orders"] or 0)
            commission = round(float(row["commission"] or 0.0), 4)

            if kind == "growth":
                ws_med = median_by_ws.get(ws_id, 0.0)
                if posts_cnt <= 0 or ws_med <= 0.0:
                    score = 0.0
                else:
                    raw = (views + 5 * likes + 20 * shares) / float(posts_cnt)
                    score = raw / ws_med
            else:
                if views <= 0:
                    score = 0.0
                elif commission > 0.0:
                    score = (commission * 1000.0) / float(views)
                else:
                    score = (orders * 1000.0) / float(views)

            conn.execute(
                """
                INSERT INTO format_stats (
                    workspace_id, format_id, angle, content_kind,
                    posts, views, likes, shares,
                    clicks, orders, commission, score, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ws_id,
                    fmt_id,
                    angle,
                    kind,
                    posts_cnt,
                    views,
                    likes,
                    shares,
                    clicks,
                    orders,
                    commission,
                    round(float(score), 6),
                    updated_iso,
                ),
            )
            written += 1

    return written


def top_format_stats(
    db: Path | AppPaths,
    workspace_id: int | None,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Returns up to `limit` highest-scoring `format_stats` groups for `workspace_id` (joined with format name)."""
    if workspace_id is None or int(workspace_id) <= 0:
        return []
    db_file = _resolve_db_file(db)
    rows = query_all(
        db_file,
        """
        SELECT fs.format_id,
               COALESCE(f.name, 'Format #' || fs.format_id) AS format_name,
               fs.angle,
               fs.content_kind,
               fs.posts,
               ROUND(fs.score, 4) AS score
        FROM format_stats fs
        LEFT JOIN formats f ON f.id = fs.format_id AND f.workspace_id = fs.workspace_id
        WHERE fs.workspace_id = ?
        ORDER BY fs.score DESC, fs.posts DESC, fs.format_id ASC, fs.angle ASC
        LIMIT ?
        """,
        (int(workspace_id), max(1, int(limit))),
    )
    return [
        {
            "format_id": int(r["format_id"]),
            "format_name": str(r["format_name"]),
            "angle": str(r["angle"] or ""),
            "content_kind": str(r["content_kind"]),
            "posts": int(r["posts"] or 0),
            "score": float(r["score"] or 0.0),
        }
        for r in rows
    ]
