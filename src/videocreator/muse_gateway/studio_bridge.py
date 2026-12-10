"""Non-blocking bridge connecting Trends Motion Remix & Telegram notifications to `muse_tasks`."""
from __future__ import annotations

from typing import Any

from videocreator.config import load_settings
from videocreator.db import query_one
from videocreator.muse_gateway.dispatcher import register_muse_downstream_hook
from videocreator.muse_gateway.refs import validate_muse_refs_policy
from videocreator.muse_gateway.store import (
    ACTIVE_MUSE_TASK_STATUSES,
    create_muse_task,
)
from videocreator.paths import AppPaths
from videocreator.safe_paths import resolve_within
from videocreator.trends.download import get_live_reference_video_rel


def create_trend_motion_remix_task(
    paths: AppPaths,
    *,
    workspace_id: int,
    trend_id: int,
    prompt: str,
    rights_confirmed: bool,
    duration_sec: int = 10,
    ratio: str = "9:16",
    max_ref_seconds: float = 12.0,
    actor: str = "api",
) -> dict[str, Any]:
    """Queues a Muse motion-remix video task using a downloaded trend clip (`full_ai` + consent only)."""
    trend_row = query_one(
        paths.db_file,
        "SELECT id, caption FROM trend_items WHERE id = ? AND workspace_id = ?",
        (int(trend_id), int(workspace_id)),
    )
    if trend_row is None:
        raise LookupError(f"Trend #{trend_id} not found")

    settings = load_settings(paths.config_file)
    keep_days = max(1, int(settings.trends.reference_keep_days))
    missing_msg = (
        f"Xu hướng #{int(trend_id)} chưa có video tham chiếu trên máy "
        f"(chưa tải hoặc đã tự dọn sau {keep_days} ngày). "
        "Hãy bấm Phân tích lại để tải clip, rồi thử Remix."
    )
    rel = get_live_reference_video_rel(paths.db_file, int(trend_id))
    if not rel:
        raise ValueError(missing_msg)
    try:
        ref_file = resolve_within(paths.media_dir, rel)
    except ValueError as exc:
        raise ValueError(missing_msg) from exc
    if not ref_file.is_file():
        raise ValueError(missing_msg)

    refs = [
        {
            "type": "trend_clip",
            "id": int(trend_id),
            "rights_confirmed": bool(rights_confirmed),
            "max_seconds": max_ref_seconds,
        }
    ]
    validate_muse_refs_policy(paths, workspace_id=workspace_id, refs=refs, actor=actor)
    cfg = settings.muse_gateway
    clean_prompt = (prompt or "").strip() or f"Tạo biến thể chuyển động mới từ ý tưởng: {str(trend_row.get('caption') or '')[:120]}"
    return create_muse_task(
        paths.db_file,
        workspace_id=workspace_id,
        kind="video",
        model=cfg.default_video_model or "muse-video",
        purpose="trend_remix",
        ref_type="trend_item",
        ref_id=int(trend_id),
        prompt=clean_prompt,
        params={
            "duration": max(4, min(60, int(duration_sec))),
            "ratio": ratio if ratio in ("9:16", "16:9", "1:1", "4:3", "3:4") else "9:16",
        },
        refs=refs,
        priority=5,
    )


def _on_downstream_task_finished(paths: AppPaths, task_row: dict[str, Any]) -> None:
    if task_row["status"] in ACTIVE_MUSE_TASK_STATUSES:
        return

    if task_row.get("purpose") == "telegram":
        from videocreator.tg.muse_commands import notify_telegram_muse_result

        notify_telegram_muse_result(paths, task_row)


register_muse_downstream_hook(_on_downstream_task_finished)

__all__ = [
    "create_trend_motion_remix_task",
]
