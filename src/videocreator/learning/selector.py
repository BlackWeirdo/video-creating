"""Epsilon-greedy Format × Angle selector for Campaign Conductor (WP-2.5, D19)."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one
from videocreator.paths import AppPaths


def _resolve_db_file(db: Path | AppPaths) -> Path:
    return db.db_file if isinstance(db, AppPaths) else Path(db)


def choose_format_and_angle(
    db: Path | AppPaths,
    workspace_id: int,
    content_kind: str,
    *,
    rng: random.Random,
    epsilon: float = 0.3,
) -> dict[str, Any]:
    """Selects `{format_id, angle, mode}` via epsilon-greedy (`epsilon=0.3` -> ~70% exploit / 30% explore).

    - No `active`/`fading` format in workspace -> `{"format_id": None, "angle": None, "mode": "none"}`.
    - Exploit candidate: highest-scoring `format_stats` group for `(workspace_id, content_kind)` with
      `posts >= 3` whose format is still `active`/`fading` (tie -> smaller `format_id`).
    - When `rng.random() < epsilon` or no exploit candidate exists -> explore: pick the `active`/`fading`
      format with the fewest total posts in `format_stats` (missing = 0, tie -> `rng.choice`), and
      for `promo` pick `rng.choice(VALID_PROMO_ANGLES)` (`None` for `growth`).
    """
    from videocreator.trends.suggest import VALID_PROMO_ANGLES

    db_file = _resolve_db_file(db)
    ws_id = int(workspace_id)
    clean_kind = str(content_kind or "promo").strip().lower()

    fmt_rows = query_all(
        db_file,
        """
        SELECT f.id,
               COALESCE(SUM(fs.posts), 0) AS total_posts
        FROM formats f
        LEFT JOIN format_stats fs
               ON fs.workspace_id = f.workspace_id AND fs.format_id = f.id
        WHERE f.workspace_id = ?
          AND f.status IN ('active', 'fading')
        GROUP BY f.id
        ORDER BY f.id ASC
        """,
        (ws_id,),
    )
    if not fmt_rows:
        return {"format_id": None, "angle": None, "mode": "none"}

    best_exploit = query_one(
        db_file,
        """
        SELECT fs.format_id, fs.angle, fs.posts, fs.score
        FROM format_stats fs
        JOIN formats f ON f.id = fs.format_id AND f.workspace_id = fs.workspace_id
        WHERE fs.workspace_id = ?
          AND fs.content_kind = ?
          AND fs.posts >= 3
          AND f.status IN ('active', 'fading')
        ORDER BY fs.score DESC, fs.format_id ASC, fs.angle ASC
        LIMIT 1
        """,
        (ws_id, clean_kind),
    )

    roll = rng.random()
    if best_exploit is not None and roll >= float(epsilon):
        chosen_fmt = int(best_exploit["format_id"])
        if clean_kind == "promo":
            raw_ang = str(best_exploit.get("angle") or "").strip().lower()
            chosen_angle: str | None = raw_ang if raw_ang in VALID_PROMO_ANGLES else None
        else:
            chosen_angle = None
        return {
            "format_id": chosen_fmt,
            "angle": chosen_angle,
            "mode": "exploit",
        }

    min_posts = min(int(r["total_posts"] or 0) for r in fmt_rows)
    least_tested_ids = [
        int(r["id"]) for r in fmt_rows if int(r["total_posts"] or 0) == min_posts
    ]
    chosen_fmt = int(rng.choice(least_tested_ids))
    chosen_angle = (
        str(rng.choice(VALID_PROMO_ANGLES)) if clean_kind == "promo" else None
    )
    return {
        "format_id": chosen_fmt,
        "angle": chosen_angle,
        "mode": "explore",
    }
