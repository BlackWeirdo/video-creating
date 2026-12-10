"""Campaign Conductor: observation-based `content_items` state machine & daily quota replenisher (WP-1.9)."""
from __future__ import annotations

import logging
import random
import threading
from datetime import datetime, timedelta
from typing import Any

from videocreator.ai import AIProvider
from videocreator.ai.budget import app_timezone
from videocreator.campaigns.cross_promo import due_cross_promotions
from videocreator.campaigns.crud import TERMINAL_CONTENT_STAGES, campaign_hold_reason
from videocreator.campaigns.router import choose_promo_offer, eligible_promotion_offers
from videocreator.campaigns.series import due_series, render_episode_title
from videocreator.campaigns.variants import (
    VARIANT_IN_FLIGHT_STATUSES,
    follow_chosen_video,
    resolve_variant_group,
    variant_group,
)
from videocreator.channels import current_mix
from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.jobs import enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.learning.selector import choose_format_and_angle
from videocreator.offers import get_offer
from videocreator.paths import AppPaths
from videocreator.pipeline.asset_resolver import (
    MAX_GENERATED_SCENES_PER_SUGGESTION,
    RESOLVE_ASSETS_JOB_KIND,
)
from videocreator.posting.slots import assign_auto_slots_for_video
from videocreator.state import transition
from videocreator.timeutil import local_day_start_utc_iso, parse_iso_utc, utc_now, utc_now_iso
from videocreator.trends.suggest import make_suggestions
from videocreator.trends.suggestion_actions import accept_suggestion

logger = logging.getLogger("videocreator.campaigns.conductor")

RETRY_BACKOFF_HOURS: tuple[int, ...] = (1, 6, 24)
MAX_AUTO_RETRIES = 3
_TICK_LOCK = threading.Lock()


class ConductorBusy(RuntimeError):
    """Raised when another `run_conductor_tick` invocation is already in progress."""


def derive_stage(
    *,
    video_status: str | None = None,
    has_active_assets: bool = False,
    all_assets_failed: bool = False,
    plan_job_status: str | None = None,
    suggestion_status: str | None = None,
    attempts: int = 0,
) -> str:
    """Pure function mapping observed DB state (video, assets, plan job, suggestion) to `content_items.stage`."""
    if video_status is not None and str(video_status).strip():
        v_st = str(video_status).strip().lower()
        if v_st in ("planned", "rendering"):
            return "rendering"
        if v_st in ("rendered", "scoring"):
            return "qa"
        if v_st == "pending_approval":
            return "ready"
        if v_st == "approved":
            return "approved"
        if v_st in ("scheduled", "partially_posted"):
            return "scheduled"
        if v_st == "posted":
            return "posted"
        if v_st == "rejected":
            return "dropped"
        if v_st == "failed":
            return "failed" if int(attempts) >= MAX_AUTO_RETRIES else "rendering"

    if has_active_assets:
        return "assets"
    if plan_job_status is not None and str(plan_job_status).strip():
        pj_st = str(plan_job_status).strip().lower()
        if pj_st in ("queued", "running", "waiting_quota"):
            return "scripting"
        if pj_st == "failed":
            return "failed"
    if all_assets_failed:
        return "failed"
    if suggestion_status is not None and str(suggestion_status).strip():
        s_st = str(suggestion_status).strip().lower()
        if s_st == "accepted":
            return "accepted"
        if s_st == "dismissed":
            return "dropped"
    return "idea"


def _backoff_iso(now_utc: datetime, attempt_num: int) -> str:
    idx = max(0, min(len(RETRY_BACKOFF_HOURS) - 1, int(attempt_num) - 1))
    return utc_now_iso(now_utc + timedelta(hours=RETRY_BACKOFF_HOURS[idx]))


def _is_due(next_action_at: str | None, now_utc: datetime) -> bool:
    if not next_action_at:
        return True
    parsed = parse_iso_utc(next_action_at)
    if parsed is None:
        return True
    return now_utc >= parsed


def _campaign_muse_used_today(paths: AppPaths, campaign_id: int, day_start: str) -> int:
    row = query_one(
        paths.db_file,
        """
        SELECT COUNT(*) AS c
        FROM muse_tasks mt
        WHERE mt.ref_type = 'suggestion'
          AND mt.created_at >= ?
          AND mt.ref_id IN (
              SELECT ci.suggestion_id
              FROM content_items ci
              WHERE ci.campaign_id = ? AND ci.suggestion_id IS NOT NULL
          )
        """,
        (day_start, int(campaign_id)),
    )
    return int((row or {}).get("c") or 0)


def _campaign_renders_used_today(paths: AppPaths, campaign_id: int, day_start: str) -> int:
    row = query_one(
        paths.db_file,
        """
        SELECT COUNT(*) AS c
        FROM videos v
        JOIN content_items ci ON ci.suggestion_id = v.suggestion_id
        WHERE ci.campaign_id = ? AND v.created_at >= ?
        """,
        (int(campaign_id), day_start),
    )
    return int((row or {}).get("c") or 0)


def run_conductor_tick(
    paths: AppPaths,
    *,
    now_dt: datetime | None = None,
    writer_provider: AIProvider | None = None,
    campaign_id: int | None = None,
    rng: random.Random | None = None,
) -> dict[str, int]:
    """Observes non-terminal `content_items`, advances `idea` items within budget, and replenishes `active` campaigns."""
    if not _TICK_LOCK.acquire(blocking=False):
        raise ConductorBusy("Conductor đang chạy một lượt khác; hãy thử lại sau ít giây.")
    try:
        return _run_conductor_tick_locked(
            paths,
            now_dt=now_dt,
            writer_provider=writer_provider,
            campaign_id=campaign_id,
            rng=rng,
        )
    finally:
        _TICK_LOCK.release()


def _run_conductor_tick_locked(
    paths: AppPaths,
    *,
    now_dt: datetime | None = None,
    writer_provider: AIProvider | None = None,
    campaign_id: int | None = None,
    rng: random.Random | None = None,
) -> dict[str, int]:
    if campaign_id is not None:
        camp_exists = query_one(
            paths.db_file, "SELECT id FROM campaigns WHERE id = ?", (int(campaign_id),)
        )
        if camp_exists is None:
            raise LookupError(f"Không tìm thấy chiến dịch #{campaign_id}")

    eff_rng = rng if rng is not None else random.Random()
    now_utc = utc_now(now_dt)
    now_iso = utc_now_iso(now_utc)
    day_start = local_day_start_utc_iso(app_timezone(paths.db_file), now_dt=now_utc)
    schedule_auto = load_settings(paths.config_file).schedule.auto

    stats = {
        "created": 0,
        "series": 0,
        "cross_promo": 0,
        "advanced": 0,
        "auto_scheduled": 0,
        "variants_resolved": 0,
        "failed": 0,
        "held_by_budget": 0,
        "held_backlog": 0,
        "held_no_footage": 0,
        "no_candidates": 0,
        "offer_inactive": 0,
        "explore": 0,
        "exploit": 0,
    }

    # ---------- 1. Observe non-terminal items & handle failed video retries (D12) ----------
    item_sql = f"""
        SELECT ci.*, c.status AS campaign_status, c.hook_variants
        FROM content_items ci
        JOIN campaigns c ON c.id = ci.campaign_id
        WHERE ci.stage NOT IN ({','.join('?' for _ in TERMINAL_CONTENT_STAGES)})
    """
    item_params: list[Any] = list(TERMINAL_CONTENT_STAGES)
    if campaign_id is not None:
        item_sql += " AND ci.campaign_id = ?"
        item_params.append(int(campaign_id))
    item_sql += " ORDER BY ci.id ASC"

    open_items = query_all(paths.db_file, item_sql, item_params)

    for item in open_items:
        iid = int(item["id"])
        ws_id = int(item["workspace_id"])
        sid = int(item["suggestion_id"]) if item.get("suggestion_id") is not None else None
        cur_stage = str(item["stage"])
        cur_vid = int(item["video_id"]) if item.get("video_id") is not None else None
        chosen_vid = (
            int(item["chosen_video_id"])
            if item.get("chosen_video_id") is not None
            else None
        )
        cur_attempts = int(item.get("attempts") or 0)

        video_row: dict[str, Any] | None = None
        if chosen_vid is not None:
            video_row = follow_chosen_video(paths.db_file, chosen_vid)
        elif sid is not None:
            group = variant_group(paths.db_file, sid)
            if len(group) > 1:
                in_flight = [
                    v
                    for v in group
                    if str(v.get("status") or "") in VARIANT_IN_FLIGHT_STATUSES
                ]
                if in_flight:
                    rep = next(
                        (
                            v
                            for v in in_flight
                            if str(v.get("status") or "") in ("planned", "rendering")
                        ),
                        in_flight[0],
                    )
                    rep_vid = int(rep["id"])
                    next_stage = derive_stage(
                        video_status=str(rep.get("status") or ""),
                        attempts=cur_attempts,
                    )
                    if next_stage != cur_stage or rep_vid != cur_vid:
                        with get_conn(paths.db_file) as conn:
                            conn.execute(
                                "UPDATE content_items SET stage = ?, video_id = ?, updated_at = ? WHERE id = ?",
                                (next_stage, rep_vid, now_iso, iid),
                            )
                    continue
                if all(str(v.get("status") or "") == "failed" for v in group):
                    video_row = group[-1]
                else:
                    resolved_vid = resolve_variant_group(paths, iid, now_dt=now_utc)
                    if resolved_vid is not None:
                        stats["variants_resolved"] += 1
                        video_row = query_one(
                            paths.db_file,
                            "SELECT id, status, error FROM videos WHERE id = ?",
                            (resolved_vid,),
                        )
                    else:
                        non_failed = [
                            v
                            for v in group
                            if str(v.get("status") or "") != "failed"
                        ]
                        video_row = non_failed[-1] if non_failed else None
            else:
                video_row = group[0] if group else None
        elif cur_vid is not None:
            video_row = query_one(
                paths.db_file,
                "SELECT id, status, error FROM videos WHERE id = ? AND status != 'superseded'",
                (cur_vid,),
            )

        observed_vid = int(video_row["id"]) if video_row is not None else cur_vid
        video_status = str(video_row["status"]) if video_row is not None else None
        chosen_changed = (
            chosen_vid is not None
            and video_row is not None
            and int(video_row["id"]) != chosen_vid
        )
        next_chosen_vid = (
            int(video_row["id"]) if chosen_changed and video_row is not None else chosen_vid
        )

        # Handle `video.status == 'failed'` retry policy per D12 (1h / 6h / 24h, max 3 retries -> 4th failure marks item failed)
        if video_row is not None and video_status == "failed":
            vid_id = int(video_row["id"])
            active_render = query_one(
                paths.db_file,
                """
                SELECT id FROM jobs
                WHERE kind = 'render' AND ref_id = ?
                  AND status IN ('queued', 'running', 'waiting_quota')
                LIMIT 1
                """,
                (vid_id,),
            )
            if active_render is not None:
                if cur_stage != "rendering" or cur_vid != vid_id or chosen_changed:
                    with get_conn(paths.db_file) as conn:
                        conn.execute(
                            "UPDATE content_items SET stage = 'rendering', video_id = ?, chosen_video_id = ?, updated_at = ? WHERE id = ?",
                            (vid_id, next_chosen_vid, now_iso, iid),
                        )
                continue

            if cur_attempts >= MAX_AUTO_RETRIES:
                err_msg = str(video_row.get("error") or "Dựng video lỗi quá 3 lần thử lại.")[:400]
                with get_conn(paths.db_file) as conn:
                    conn.execute(
                        """
                        UPDATE content_items
                        SET stage = 'failed', video_id = ?, chosen_video_id = ?, attempts = ?,
                            next_action_at = NULL, error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (vid_id, next_chosen_vid, cur_attempts + 1, err_msg, now_iso, iid),
                    )
                stats["failed"] += 1
                continue

            if not _is_due(item.get("next_action_at"), now_utc):
                if cur_stage != "rendering" or cur_vid != vid_id or chosen_changed:
                    with get_conn(paths.db_file) as conn:
                        conn.execute(
                            "UPDATE content_items SET stage = 'rendering', video_id = ?, chosen_video_id = ?, updated_at = ? WHERE id = ?",
                            (vid_id, next_chosen_vid, now_iso, iid),
                        )
                continue

            next_attempts = cur_attempts + 1
            next_due = _backoff_iso(now_utc, next_attempts)
            err_note = str(video_row.get("error") or "")[:400] or None
            transition(
                paths.db_file,
                vid_id,
                "rendering",
                expected_from="failed",
                actor="conductor",
                error="",
            )
            enqueue_job(
                paths.db_file,
                "render",
                ref_id=vid_id,
                lane="compute",
                workspace_id=ws_id,
                dedupe_active=True,
            )
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    """
                    UPDATE content_items
                    SET stage = 'rendering', video_id = ?, chosen_video_id = ?, attempts = ?,
                        next_action_at = ?, error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (vid_id, next_chosen_vid, next_attempts, next_due, err_note, now_iso, iid),
                )
            stats["advanced"] += 1
            continue

        has_active_assets = False
        all_assets_failed = False
        plan_job_status: str | None = None
        plan_job_error: str | None = None
        suggestion_status: str | None = None

        if video_row is None and sid is not None:
            sug_row = query_one(
                paths.db_file, "SELECT status FROM suggestions WHERE id = ?", (sid,)
            )
            suggestion_status = str(sug_row["status"]) if sug_row is not None else None

            res_job = query_one(
                paths.db_file,
                """
                SELECT status FROM jobs
                WHERE kind = ? AND ref_id = ?
                  AND status IN ('queued', 'running', 'waiting_quota')
                ORDER BY id DESC LIMIT 1
                """,
                (RESOLVE_ASSETS_JOB_KIND, sid),
            )
            req_rows = query_all(
                paths.db_file,
                "SELECT status, error FROM asset_requests WHERE suggestion_id = ?",
                (sid,),
            )
            if res_job is not None or any(
                str(r["status"]) in ("pending", "generating") for r in req_rows
            ):
                has_active_assets = True
            elif req_rows and not any(str(r["status"]) == "ready" for r in req_rows):
                all_assets_failed = True

            p_job = query_one(
                paths.db_file,
                "SELECT status, error FROM jobs WHERE kind = 'plan' AND ref_id = ? ORDER BY id DESC LIMIT 1",
                (-sid,),
            )
            if p_job is not None:
                plan_job_status = str(p_job["status"])
                plan_job_error = str(p_job["error"]) if p_job.get("error") else None

        if (
            video_row is not None
            and video_status == "approved"
            and schedule_auto
            and str(item.get("campaign_status") or "") == "active"
        ):
            if assign_auto_slots_for_video(
                paths.db_file,
                int(video_row["id"]),
                config_file=paths.config_file,
                now_dt=now_utc,
                actor="conductor",
            ):
                video_status = "scheduled"
                stats["auto_scheduled"] += 1

        next_stage = derive_stage(
            video_status=video_status,
            has_active_assets=has_active_assets,
            all_assets_failed=all_assets_failed,
            plan_job_status=plan_job_status,
            suggestion_status=suggestion_status,
            attempts=cur_attempts,
        )

        if next_stage != cur_stage or observed_vid != cur_vid or chosen_changed:
            err_val = item.get("error")
            if next_stage == "failed":
                if plan_job_status == "failed":
                    err_val = (plan_job_error or "Tác vụ lập kịch bản (plan) gặp lỗi.")[:400]
                elif all_assets_failed:
                    err_val = "Tất cả cảnh sinh tự động (Muse) đều lỗi."
                stats["failed"] += 1
            with get_conn(paths.db_file) as conn:
                if chosen_changed:
                    conn.execute(
                        """
                        UPDATE content_items
                        SET stage = ?, video_id = ?, chosen_video_id = ?, error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_stage, observed_vid, next_chosen_vid, err_val, now_iso, iid),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE content_items
                        SET stage = ?, video_id = ?, error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_stage, observed_vid, err_val, now_iso, iid),
                    )

    # ---------- 2. Push `idea` items of `active` campaigns (checking daily budgets) ----------
    idea_sql = """
        SELECT ci.*, c.budgets_json, c.autonomy_level, c.hook_variants
        FROM content_items ci
        JOIN campaigns c ON c.id = ci.campaign_id
        WHERE ci.stage = 'idea' AND c.status = 'active'
    """
    idea_params: list[Any] = []
    if campaign_id is not None:
        idea_sql += " AND ci.campaign_id = ?"
        idea_params.append(int(campaign_id))
    idea_sql += " ORDER BY ci.id ASC"

    idea_items = query_all(paths.db_file, idea_sql, idea_params)
    reserved_muse_by_cid: dict[int, int] = {}
    reserved_renders_by_cid: dict[int, int] = {}

    for item in idea_items:
        iid = int(item["id"])
        cid = int(item["campaign_id"])
        ws_id = int(item["workspace_id"])
        sid = int(item["suggestion_id"]) if item.get("suggestion_id") is not None else None
        if sid is None:
            continue
        if not _is_due(item.get("next_action_at"), now_utc):
            continue

        budgets = loads_or(item.get("budgets_json"), {})
        if not isinstance(budgets, dict):
            budgets = {}

        if (
            str(item.get("kind") or "") == "promo"
            and int(item.get("autonomy_level") or 1) >= 2
        ):
            variant_count = max(1, min(3, int(item.get("hook_variants") or 1)))
        else:
            variant_count = 1

        muse_cap = budgets.get("muse_tasks_per_day")
        if muse_cap is not None:
            used_muse = _campaign_muse_used_today(paths, cid, day_start) + reserved_muse_by_cid.get(cid, 0)
            if used_muse + MAX_GENERATED_SCENES_PER_SUGGESTION > int(muse_cap):
                stats["held_by_budget"] += 1
                continue

        render_cap = budgets.get("renders_per_day")
        if render_cap is not None:
            used_renders = _campaign_renders_used_today(paths, cid, day_start) + reserved_renders_by_cid.get(cid, 0)
            if used_renders + variant_count > int(render_cap):
                stats["held_by_budget"] += 1
                continue

        try:
            accept_suggestion(
                paths,
                sid,
                count=variant_count,
                auto_render=True,
                actor="conductor",
                workspace_id=ws_id,
            )
            reserved_muse_by_cid[cid] = reserved_muse_by_cid.get(cid, 0) + MAX_GENERATED_SCENES_PER_SUGGESTION
            reserved_renders_by_cid[cid] = reserved_renders_by_cid.get(cid, 0) + variant_count
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    """
                    UPDATE content_items
                    SET stage = 'accepted', attempts = 0, next_action_at = NULL,
                        error = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, iid),
                )
            stats["advanced"] += 1
        except Exception as exc:
            next_attempts = int(item.get("attempts") or 0) + 1
            err_msg = str(exc)[:400]
            if next_attempts > MAX_AUTO_RETRIES:
                with get_conn(paths.db_file) as conn:
                    conn.execute(
                        """
                        UPDATE content_items
                        SET stage = 'failed', attempts = ?, next_action_at = NULL,
                            error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_attempts, err_msg, now_iso, iid),
                    )
                stats["failed"] += 1
            else:
                next_due = _backoff_iso(now_utc, next_attempts)
                with get_conn(paths.db_file) as conn:
                    conn.execute(
                        """
                        UPDATE content_items
                        SET attempts = ?, next_action_at = ?, error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_attempts, next_due, err_msg, now_iso, iid),
                    )

    # ---------- 3. Replenish missing today's items for `active` campaigns (D3, D4, D11, P3-D9) ----------
    primary_rows = query_all(
        paths.db_file,
        "SELECT workspace_id, MIN(id) AS min_id FROM campaigns WHERE status = 'active' GROUP BY workspace_id",
    )
    primary_campaign_by_ws = {int(r["workspace_id"]): int(r["min_id"]) for r in primary_rows}

    camp_sql = "SELECT * FROM campaigns WHERE status = 'active'"
    camp_params: list[Any] = []
    if campaign_id is not None:
        camp_sql += " AND id = ?"
        camp_params.append(int(campaign_id))
    camp_sql += " ORDER BY id ASC"

    active_campaigns = query_all(paths.db_file, camp_sql, camp_params)
    for camp in active_campaigns:
        cid = int(camp["id"])
        ws_id = int(camp["workspace_id"])
        daily_target = max(1, int(camp["daily_target"] or 2))
        camp_offer_id = int(camp["offer_id"]) if camp.get("offer_id") is not None else None

        today_rows = query_all(
            paths.db_file,
            "SELECT kind FROM content_items WHERE campaign_id = ? AND created_at >= ?",
            (cid, day_start),
        )
        total_today = len(today_rows)
        if total_today >= daily_target:
            continue

        hold = campaign_hold_reason(paths.db_file, camp)
        if hold is not None:
            stats[f"held_{hold[0]}"] += 1
            continue

        growth_today = sum(1 for r in today_rows if str(r["kind"]) == "growth")
        promo_today = sum(1 for r in today_rows if str(r["kind"]) == "promo")

        if primary_campaign_by_ws.get(ws_id) == cid:
            for ser in due_series(paths.db_file, ws_id, now_dt=now_utc):
                if total_today >= daily_target:
                    break
                ser_id = int(ser["id"])
                ep_num = int(ser.get("next_number") or 1)
                ep_title = render_episode_title(str(ser.get("title_template") or ""), ep_num)
                ser_payload = {
                    "id": ser_id,
                    "number": ep_num,
                    "title": ep_title,
                    "name": str(ser.get("name") or ""),
                }
                ser_fmt_id = (
                    int(ser["format_id"]) if ser.get("format_id") is not None else None
                )
                try:
                    created_sids = make_suggestions(
                        paths,
                        writer_provider=writer_provider,
                        max_suggestions=1,
                        workspace_id=ws_id,
                        content_kind="growth",
                        offer_id=None,
                        preferred_format_id=ser_fmt_id,
                        preferred_angle=None,
                        series=ser_payload,
                        enforce_daily_cap=False,
                        notify=False,
                        auto_produce=False,
                    )
                except Exception as exc:
                    logger.warning(
                        "Conductor failed to generate series #%d item for campaign #%d: %s",
                        ser_id,
                        cid,
                        exc,
                    )
                    continue

                if not created_sids:
                    stats["no_candidates"] += 1
                    continue

                sid = int(created_sids[0])
                sug_meta = query_one(
                    paths.db_file,
                    "SELECT format_id FROM suggestions WHERE id = ?",
                    (sid,),
                )
                fmt_id = (
                    int(sug_meta["format_id"])
                    if sug_meta and sug_meta.get("format_id") is not None
                    else None
                )
                with get_conn(paths.db_file) as conn:
                    conn.execute(
                        """
                        INSERT INTO content_items (
                            campaign_id, workspace_id, kind, stage,
                            suggestion_id, format_id, angle, series_id, created_at, updated_at
                        )
                        VALUES (?, ?, 'growth', 'idea', ?, ?, '', ?, ?, ?)
                        """,
                        (cid, ws_id, sid, fmt_id, ser_id, now_iso, now_iso),
                    )
                    conn.execute(
                        "UPDATE series SET next_number = next_number + 1 WHERE id = ?",
                        (ser_id,),
                    )
                total_today += 1
                growth_today += 1
                stats["created"] += 1
                stats["series"] += 1

            for cp in due_cross_promotions(paths.db_file, ws_id, now_dt=now_utc):
                if total_today >= daily_target:
                    break
                cp_id = int(cp["id"])
                cp_payload = {
                    "id": cp_id,
                    "target_workspace_id": int(cp["target_workspace_id"]),
                    "target_name": str(cp.get("target_workspace_name") or ""),
                    "target_niche": str(cp.get("target_niche") or "general"),
                }
                try:
                    created_sids = make_suggestions(
                        paths,
                        writer_provider=writer_provider,
                        max_suggestions=1,
                        workspace_id=ws_id,
                        content_kind="growth",
                        offer_id=None,
                        cross_promo=cp_payload,
                        enforce_daily_cap=False,
                        notify=False,
                        auto_produce=False,
                    )
                except Exception as exc:
                    logger.warning(
                        "Conductor failed to generate cross-promo #%d item for campaign #%d: %s",
                        cp_id,
                        cid,
                        exc,
                    )
                    continue

                if not created_sids:
                    stats["no_candidates"] += 1
                    continue

                sid = int(created_sids[0])
                sug_meta = query_one(
                    paths.db_file,
                    "SELECT format_id FROM suggestions WHERE id = ?",
                    (sid,),
                )
                fmt_id = (
                    int(sug_meta["format_id"])
                    if sug_meta and sug_meta.get("format_id") is not None
                    else None
                )
                with get_conn(paths.db_file) as conn:
                    conn.execute(
                        """
                        INSERT INTO content_items (
                            campaign_id, workspace_id, kind, stage,
                            suggestion_id, format_id, angle, cross_promotion_id, created_at, updated_at
                        )
                        VALUES (?, ?, 'growth', 'idea', ?, ?, '', ?, ?, ?)
                        """,
                        (cid, ws_id, sid, fmt_id, cp_id, now_iso, now_iso),
                    )
                total_today += 1
                growth_today += 1
                stats["created"] += 1
                stats["cross_promo"] += 1

        if total_today >= daily_target:
            continue

        accept_promotions = int(camp.get("accept_promotions") or 0) == 1
        eff_camp_offer_id: int | None = camp_offer_id
        if camp_offer_id is not None:
            offer_obj = get_offer(paths.db_file, camp_offer_id)
            if offer_obj is None or str(offer_obj.get("status") or "") != "active":
                stats["offer_inactive"] += 1
                logger.warning(
                    "Campaign #%d references inactive/missing offer #%d; falling back to 100%% growth",
                    cid,
                    camp_offer_id,
                )
                eff_camp_offer_id = None

        has_promo_source = eff_camp_offer_id is not None
        if accept_promotions and not has_promo_source:
            has_promo_source = bool(
                eligible_promotion_offers(paths.db_file, camp, now_dt=now_utc)
            )

        if not has_promo_source:
            target_promo = 0
            target_growth = daily_target
        else:
            mix = current_mix(paths.db_file, ws_id)
            promo_pct = int(mix.get("promo", 0))
            target_promo = max(0, min(daily_target, int(round(daily_target * promo_pct / 100.0))))
            target_growth = daily_target - target_promo

        remaining = daily_target - total_today
        need_growth = min(remaining, max(0, target_growth - growth_today))
        need_promo = min(remaining - need_growth, max(0, target_promo - promo_today))
        leftover = remaining - need_growth - need_promo
        if leftover > 0:
            if not has_promo_source:
                need_growth += leftover
            else:
                need_promo += leftover

        wanted_kinds = (["growth"] * need_growth) + (["promo"] * need_promo)
        for kind in wanted_kinds:
            eff_offer_id = eff_camp_offer_id if kind == "promo" else None
            eff_promotion_id: int | None = None
            if kind == "promo" and accept_promotions:
                chosen = choose_promo_offer(paths.db_file, camp, now_dt=now_utc)
                if chosen is None:
                    kind = "growth"
                    eff_offer_id = None
                    eff_promotion_id = None
                else:
                    eff_offer_id = int(chosen["offer_id"])
                    eff_promotion_id = chosen["promotion_id"]

            choice = choose_format_and_angle(paths.db_file, ws_id, kind, rng=eff_rng)
            pref_fmt_id = (
                int(choice["format_id"]) if choice.get("format_id") is not None else None
            )
            pref_angle = (
                str(choice["angle"])
                if (kind == "promo" and eff_offer_id is not None and choice.get("angle"))
                else None
            )
            try:
                created_sids = make_suggestions(
                    paths,
                    writer_provider=writer_provider,
                    max_suggestions=1,
                    workspace_id=ws_id,
                    content_kind=kind,
                    offer_id=eff_offer_id,
                    preferred_format_id=pref_fmt_id,
                    preferred_angle=pref_angle,
                    enforce_daily_cap=False,
                    notify=False,
                    auto_produce=False,
                )
            except Exception as exc:
                logger.warning(
                    "Conductor failed to generate %s suggestion for campaign #%d: %s",
                    kind,
                    cid,
                    exc,
                )
                continue

            if not created_sids:
                stats["no_candidates"] += 1
                continue

            sid = int(created_sids[0])
            sug_meta = query_one(
                paths.db_file,
                "SELECT format_id, formula_json FROM suggestions WHERE id = ?",
                (sid,),
            )
            fmt_id = (
                int(sug_meta["format_id"])
                if sug_meta and sug_meta.get("format_id") is not None
                else None
            )
            formula_dict = loads_or((sug_meta or {}).get("formula_json"), {})
            angle = (
                str(formula_dict.get("angle") or "")
                if isinstance(formula_dict, dict)
                else ""
            )

            with get_conn(paths.db_file) as conn:
                conn.execute(
                    """
                    INSERT INTO content_items (
                        campaign_id, workspace_id, kind, stage,
                        suggestion_id, format_id, angle, promotion_id, created_at, updated_at
                    )
                    VALUES (?, ?, ?, 'idea', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cid,
                        ws_id,
                        kind,
                        sid,
                        fmt_id,
                        angle,
                        eff_promotion_id,
                        now_iso,
                        now_iso,
                    ),
                )
            stats["created"] += 1
            mode = str(choice.get("mode") or "")
            if mode in ("explore", "exploit"):
                stats[mode] += 1

    return stats
