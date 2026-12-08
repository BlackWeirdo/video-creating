"""SQLite persistence for `papercraft_renders` and shot-library import."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.db_rows import file_media_url
from videocreator.papercraft.engine import PRESETS, VENDOR_COMMIT, WORLDS, world_moods
from videocreator.paths import AppPaths
from videocreator.pipeline.broll import normalize_broll_clip
from videocreator.pipeline.probe import probe_video
from videocreator.timeutil import utc_now_iso

_UPDATABLE_COLUMNS: frozenset[str] = frozenset(
    {
        "workspace_id",
        "world",
        "preset",
        "mood",
        "duration_s",
        "status",
        "error",
        "asset_id",
        "shot_id",
        "render_s",
        "gpu_renderer",
        "finished_at",
    }
)


def create_papercraft_render(
    db_file: Path,
    *,
    workspace_id: int,
    world: str,
    preset: str,
    mood: str,
    duration_s: float,
) -> dict[str, Any]:
    """Inserts a queued `papercraft_renders` row and returns it."""
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(workspace_id), str(world), str(preset), str(mood), float(duration_s)),
        )
        render_id = int(cur.lastrowid or 0)
        row = conn.execute(
            "SELECT * FROM papercraft_renders WHERE id = ?",
            (render_id,),
        ).fetchone()
    assert row is not None
    return dict(row)


def get_papercraft_render(db_file: Path, render_id: int) -> dict[str, Any] | None:
    """Returns one `papercraft_renders` row by ID, or `None`."""
    return query_one(
        db_file,
        "SELECT * FROM papercraft_renders WHERE id = ?",
        (int(render_id),),
    )


def list_papercraft_renders(
    db_file: Path,
    workspace_id: int,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Lists recent `papercraft_renders` rows for a workspace with resolved `video_url`."""
    rows = query_all(
        db_file,
        """
        SELECT r.*, a.path AS _asset_path
        FROM papercraft_renders r
        LEFT JOIN assets a ON a.id = r.asset_id
        WHERE r.workspace_id = ?
        ORDER BY r.id DESC
        LIMIT ?
        """,
        (int(workspace_id), max(1, int(limit))),
    )
    items: list[dict[str, Any]] = []
    for row in rows:
        asset_path = row.pop("_asset_path", None)
        row["video_url"] = (
            file_media_url(asset_path, empty=None) if row.get("status") == "succeeded" else None
        )
        items.append(row)
    return items


def mark_papercraft_render(db_file: Path, render_id: int, **fields: Any) -> None:
    """Updates allowed columns on a `papercraft_renders` row."""
    if not fields:
        return
    invalid = sorted(set(fields) - _UPDATABLE_COLUMNS)
    if invalid:
        raise ValueError(f"Unsupported papercraft_renders column(s): {', '.join(invalid)}")
    assignments = ", ".join(f"{col} = ?" for col in fields)
    params = [*fields.values(), int(render_id)]
    with get_conn(db_file) as conn:
        conn.execute(
            f"UPDATE papercraft_renders SET {assignments} WHERE id = ?",
            params,
        )


def import_papercraft_clip(
    paths: AppPaths,
    render: dict[str, Any],
    mp4: Path,
    *,
    gpu_renderer: str | None,
    render_s: float,
) -> tuple[int, int]:
    """Copies/normalizes a rendered MP4 into `media/assets/` and creates `assets` + `shots` rows atomically."""
    render_id = int(render["id"])
    ws_id = int(render["workspace_id"])
    world = str(render["world"])
    preset = str(render["preset"])
    mood = str(render["mood"])

    rel_dest = f"assets/papercraft_{render_id}.mp4"
    abs_dest = paths.media_dir / rel_dest
    abs_dest.parent.mkdir(parents=True, exist_ok=True)

    info = probe_video(mp4)
    if info.width == 1080 and info.height == 1920:
        shutil.copy2(mp4, abs_dest)
        dur_s = float(info.duration_s)
    else:
        dur_s = normalize_broll_clip(mp4, abs_dest)

    world_desc = WORLDS[world]["description"]
    mood_label = world_moods(world)[mood]
    description = f"Cảnh giấy pop-up: {world_desc} — {PRESETS[preset]}, {mood_label.lower()}"
    tags = ["papercraft", f"papercraft_world:{world}"]
    meta = {
        "source": "papercraft",
        "papercraft_render_id": render_id,
        "world": world,
        "preset": preset,
        "mood": mood,
        "gpu_renderer": gpu_renderer,
        "vendor_commit": VENDOR_COMMIT,
    }
    finished_at = utc_now_iso()

    with get_conn(paths.db_file) as conn:
        asset_id = int(
            conn.execute(
                """
                INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)
                VALUES (?, 'broll', ?, ?, ?)
                """,
                (ws_id, rel_dest, round(dur_s, 3), json.dumps(meta, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                """
                INSERT INTO shots (
                    footage_id, asset_id, idx, start_s, end_s,
                    description, tags_json, has_product, product_ids_json, quality
                )
                VALUES (NULL, ?, 0, 0.0, ?, ?, ?, 0, '[]', 4)
                """,
                (
                    asset_id,
                    round(dur_s, 3),
                    description,
                    json.dumps(tags, ensure_ascii=False),
                ),
            ).lastrowid
            or 0
        )
        record_audit(
            conn,
            actor="papercraft",
            action="papercraft.rendered",
            object_type="shot",
            object_id=shot_id,
            detail=f"render={render_id} world={world} preset={preset} mood={mood} {render_s:.1f}s",
        )
        conn.execute(
            """
            UPDATE papercraft_renders
            SET status = 'succeeded',
                error = NULL,
                asset_id = ?,
                shot_id = ?,
                render_s = ?,
                gpu_renderer = ?,
                finished_at = ?
            WHERE id = ?
            """,
            (asset_id, shot_id, round(float(render_s), 2), gpu_renderer, finished_at, render_id),
        )

    return asset_id, shot_id
