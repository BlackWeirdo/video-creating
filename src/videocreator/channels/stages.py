"""Channel stage goal mix lookup, stage transition evaluation, and user stage confirmation."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from videocreator.channels import DEFAULT_GOAL_MIX, VALID_STAGES
from videocreator.channels.profiles import get_channel_profile, is_strict_int
from videocreator.db import get_write_conn, query_one, record_audit
from videocreator.paths import AppPaths
from videocreator.timeutil import utc_now_iso
from videocreator.workspaces import list_workspaces, require_workspace

logger = logging.getLogger("videocreator.channels")


def current_mix(db_file: Path, workspace_id: int) -> dict[str, int]:
    """Returns `{"growth": int, "promo": int}` for the channel's active stage (defaulting per D4)."""
    profile = get_channel_profile(db_file, int(workspace_id))
    stage = str(profile["stage"])
    mix = profile["goal_mix"].get(stage) or DEFAULT_GOAL_MIX[stage]
    return {"growth": int(mix["growth"]), "promo": int(mix["promo"])}


def count_workspace_posted_posts(db_file: Path, workspace_id: int) -> int:
    row = query_one(
        db_file,
        """
        SELECT COUNT(*) AS c
        FROM posts p
        JOIN videos v ON p.video_id = v.id
        WHERE v.workspace_id = ? AND p.status = 'posted'
        """,
        (int(workspace_id),),
    )
    return int((row or {}).get("c") or 0)


def count_workspace_followers(db_file: Path, workspace_id: int) -> int:
    """Sums the latest non-NULL `channel_stats.followers` across active accounts in `workspace_id` (P3-D8)."""
    row = query_one(
        db_file,
        """
        SELECT SUM(latest_f) AS total
        FROM (
            SELECT (
                SELECT cs.followers
                FROM channel_stats cs
                WHERE cs.account_id = a.id AND cs.followers IS NOT NULL
                ORDER BY cs.day DESC
                LIMIT 1
            ) AS latest_f
            FROM accounts a
            WHERE a.workspace_id = ? AND a.enabled = 1
        )
        """,
        (int(workspace_id),),
    )
    return int((row or {}).get("total") or 0)


def evaluate_stage_transition(db_file: Path, workspace_id: int) -> str:
    """Evaluates `min_posts` & `min_followers` transition rules (P1-D5, P3-D8) without changing `stage`."""
    ws_id = int(workspace_id)
    require_workspace(db_file, ws_id)
    profile = get_channel_profile(db_file, ws_id)
    cur_stage = str(profile["stage"])
    cur_idx = VALID_STAGES.index(cur_stage)
    posted_count = count_workspace_posted_posts(db_file, ws_id)
    followers_total: int | None = None

    suggested = ""
    for candidate_stage in VALID_STAGES[cur_idx + 1 :]:
        rule = profile["stage_rules"].get(candidate_stage)
        if not isinstance(rule, dict):
            continue
        min_posts = rule.get("min_posts")
        min_followers = rule.get("min_followers")
        has_posts_rule = is_strict_int(min_posts) and int(min_posts) >= 1
        has_followers_rule = is_strict_int(min_followers) and int(min_followers) >= 1
        if not (has_posts_rule or has_followers_rule):
            continue
        if has_posts_rule and posted_count < int(min_posts):
            continue
        if has_followers_rule:
            if followers_total is None:
                followers_total = count_workspace_followers(db_file, ws_id)
            if followers_total < int(min_followers):
                continue
        suggested = candidate_stage

    if suggested != str(profile["stage_suggestion"] or ""):
        now_iso = utc_now_iso()
        with get_write_conn(db_file) as conn:
            conn.execute(
                """
                INSERT INTO channel_profiles (
                    workspace_id, stage, stage_suggestion, persona_json,
                    goal_mix_json, stage_rules_json, daily_post_cap, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    stage_suggestion = excluded.stage_suggestion,
                    updated_at = excluded.updated_at
                """,
                (
                    ws_id,
                    cur_stage,
                    suggested,
                    json.dumps(profile["persona"], ensure_ascii=False),
                    json.dumps(profile["goal_mix"], ensure_ascii=False),
                    json.dumps(profile["stage_rules"], ensure_ascii=False),
                    int(profile["daily_post_cap"]),
                    now_iso,
                ),
            )
    return suggested


def evaluate_all_stage_transitions(paths: AppPaths) -> dict[int, str]:
    """Nightly helper evaluating stage transition suggestions across all active workspaces."""
    results: dict[int, str] = {}
    for ws in list_workspaces(paths.db_file, include_archived=False):
        ws_id = int(ws["id"])
        try:
            results[ws_id] = evaluate_stage_transition(paths.db_file, ws_id)
        except Exception as exc:
            logger.warning("Failed evaluating stage transition for workspace %s: %s", ws_id, exc)
    return results


def confirm_stage_suggestion(
    db_file: Path,
    workspace_id: int,
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Copies `stage_suggestion` into `stage` and clears `stage_suggestion`."""
    ws_id = int(workspace_id)
    require_workspace(db_file, ws_id)
    profile = get_channel_profile(db_file, ws_id)
    suggested = str(profile["stage_suggestion"] or "").strip()
    if not suggested or suggested not in VALID_STAGES:
        raise ValueError("Hiện không có đề xuất chuyển giai đoạn nào để xác nhận.")

    old_stage = str(profile["stage"])
    now_iso = utc_now_iso()
    with get_write_conn(db_file) as conn:
        conn.execute(
            """
            UPDATE channel_profiles
            SET stage = ?, stage_suggestion = '', updated_at = ?
            WHERE workspace_id = ?
            """,
            (suggested, now_iso, ws_id),
        )
        record_audit(
            conn,
            actor=actor,
            action="channel.stage_confirmed",
            object_type="workspace",
            object_id=ws_id,
            detail=f"{old_stage}->{suggested}",
        )
    return get_channel_profile(db_file, ws_id)


__all__ = [
    "confirm_stage_suggestion",
    "count_workspace_followers",
    "count_workspace_posted_posts",
    "current_mix",
    "evaluate_all_stage_transitions",
    "evaluate_stage_transition",
]
