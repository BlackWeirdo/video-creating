"""Per-workspace Auto Trend Hunter: interval + startup catch-up, hotness filter, quota guard & alerts."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from videocreator.ai.base import AIError
from videocreator.localday import app_timezone, local_day_window_utc
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.job_store import report_active_job_progress
from videocreator.jobs import enqueue_job
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.tg.sender import send_text
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now
from videocreator.trends.apify import APIFY_SOURCE_CLASSES, APIFY_TOKEN_KEY
from videocreator.trends.download import cleanup_expired_reference_videos
from videocreator.trends.youtube import (
    DAILY_YOUTUBE_QUOTA_LIMIT,
    SEARCH_COST_UNITS,
    VIDEOS_COST_UNITS,
    get_youtube_quota_used,
    youtube_quota_day,
)

logger = logging.getLogger("videocreator.trends.auto_hunter")

AUTO_SCAN_JOB_KIND = "auto_scan_trends"
VALID_INTERVAL_HOURS: tuple[int, ...] = (4, 6, 12, 24)
VALID_FILTER_MODES: tuple[str, ...] = ("or", "and")

DEFAULT_AUTO_CONFIG: dict[str, Any] = {
    "enabled": True,
    "interval_hours": 12,
    "daily_auto_scan_cap": 2,
    "quota_reserve_pct": 20,
    "min_views": 10000,
    "min_outlier_mult": 1.5,
    "hot_filter_mode": "or",
    "notify_telegram": True,
    "last_auto_scan_at": None,
    "last_trigger_kind": "",
    "last_auto_status": "idle",
    "last_auto_summary": "",
    "last_new_items": 0,
    "last_hot_items": 0,
    "unseen_hot_count": 0,
}


def _hydrate_auto_config(row: dict[str, Any] | None, workspace_id: int) -> dict[str, Any]:
    if row is None:
        return {"workspace_id": int(workspace_id), **DEFAULT_AUTO_CONFIG}
    return {
        "workspace_id": int(row.get("workspace_id") or workspace_id),
        "enabled": bool(int(row.get("enabled") if row.get("enabled") is not None else 1)),
        "interval_hours": int(row.get("interval_hours") or 12),
        "daily_auto_scan_cap": int(row.get("daily_auto_scan_cap") or 2),
        "quota_reserve_pct": int(
            row["quota_reserve_pct"] if row.get("quota_reserve_pct") is not None else 20
        ),
        "min_views": int(row["min_views"] if row.get("min_views") is not None else 10000),
        "min_outlier_mult": round(
            float(row["min_outlier_mult"] if row.get("min_outlier_mult") is not None else 1.5), 2
        ),
        "hot_filter_mode": (
            str(row.get("hot_filter_mode") or "or")
            if str(row.get("hot_filter_mode") or "or") in VALID_FILTER_MODES
            else "or"
        ),
        "notify_telegram": bool(
            int(row.get("notify_telegram") if row.get("notify_telegram") is not None else 1)
        ),
        "last_auto_scan_at": row.get("last_auto_scan_at") or None,
        "last_trigger_kind": str(row.get("last_trigger_kind") or ""),
        "last_auto_status": str(row.get("last_auto_status") or "idle"),
        "last_auto_summary": str(row.get("last_auto_summary") or ""),
        "last_new_items": int(row.get("last_new_items") or 0),
        "last_hot_items": int(row.get("last_hot_items") or 0),
        "unseen_hot_count": int(row.get("unseen_hot_count") or 0),
    }


def get_auto_hunter_config(db_file: Path, workspace_id: int = 1) -> dict[str, Any]:
    ws_id = max(1, int(workspace_id or 1))
    row = query_one(
        db_file,
        "SELECT * FROM trend_auto_configs WHERE workspace_id = ?",
        (ws_id,),
    )
    return _hydrate_auto_config(row, ws_id)


def _ensure_config_row(db_file: Path, workspace_id: int) -> None:
    ws_id = max(1, int(workspace_id or 1))
    with get_conn(db_file) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO trend_auto_configs (workspace_id) VALUES (?)",
            (ws_id,),
        )


def upsert_auto_hunter_config_in_tx(
    conn: Any,
    workspace_id: int,
    cur: dict[str, Any],
    *,
    enabled: bool | None = None,
    interval_hours: int | None = None,
    daily_auto_scan_cap: int | None = None,
    quota_reserve_pct: int | None = None,
    min_views: int | None = None,
    min_outlier_mult: float | None = None,
    hot_filter_mode: str | None = None,
    notify_telegram: bool | None = None,
    actor: str = "api",
) -> None:
    """Validates and upserts `trend_auto_configs` inside a caller-owned write transaction."""
    ws_id = max(1, int(workspace_id or 1))

    next_enabled = cur["enabled"] if enabled is None else bool(enabled)
    next_interval = cur["interval_hours"] if interval_hours is None else int(interval_hours)
    if next_interval not in VALID_INTERVAL_HOURS:
        raise ValueError(f"Chu kỳ quét phải thuộc {VALID_INTERVAL_HOURS} giờ.")

    next_cap = cur["daily_auto_scan_cap"] if daily_auto_scan_cap is None else int(daily_auto_scan_cap)
    if next_cap < 1 or next_cap > 6:
        raise ValueError("Trần số lần quét tự động mỗi ngày phải từ 1 đến 6.")

    next_reserve = cur["quota_reserve_pct"] if quota_reserve_pct is None else int(quota_reserve_pct)
    if next_reserve < 0 or next_reserve > 50:
        raise ValueError("Tỷ lệ dự phòng quota phải từ 0% đến 50%.")

    next_views = cur["min_views"] if min_views is None else int(min_views)
    if next_views < 0:
        raise ValueError("Ngưỡng lượt xem tối thiểu không được âm.")

    next_outlier = (
        cur["min_outlier_mult"] if min_outlier_mult is None else round(float(min_outlier_mult), 2)
    )
    if next_outlier < 0.0 or next_outlier > 10.0:
        raise ValueError("Hệ số Outlier tối thiểu phải từ 0 đến 10.")

    next_mode = (
        cur["hot_filter_mode"]
        if hot_filter_mode is None
        else str(hot_filter_mode).strip().lower()
    )
    if next_mode not in VALID_FILTER_MODES:
        raise ValueError("Chế độ kết hợp bộ lọc phải là 'or' hoặc 'and'.")

    next_tg = cur["notify_telegram"] if notify_telegram is None else bool(notify_telegram)
    now_iso = utc_now().strftime(UTC_ISO_FORMAT)

    conn.execute(
        """
        INSERT INTO trend_auto_configs (
            workspace_id, enabled, interval_hours, daily_auto_scan_cap,
            quota_reserve_pct, min_views, min_outlier_mult, hot_filter_mode,
            notify_telegram, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(workspace_id) DO UPDATE SET
            enabled = excluded.enabled,
            interval_hours = excluded.interval_hours,
            daily_auto_scan_cap = excluded.daily_auto_scan_cap,
            quota_reserve_pct = excluded.quota_reserve_pct,
            min_views = excluded.min_views,
            min_outlier_mult = excluded.min_outlier_mult,
            hot_filter_mode = excluded.hot_filter_mode,
            notify_telegram = excluded.notify_telegram,
            updated_at = excluded.updated_at
        """,
        (
            ws_id,
            1 if next_enabled else 0,
            next_interval,
            next_cap,
            next_reserve,
            next_views,
            next_outlier,
            next_mode,
            1 if next_tg else 0,
            now_iso,
        ),
    )
    record_audit(
        conn,
        actor=actor,
        action="trends.auto_hunter_updated",
        object_type="workspace",
        object_id=ws_id,
        detail=(
            f"enabled={next_enabled}, interval={next_interval}h, cap={next_cap}/d, "
            f"min_views={next_views}, min_outlier={next_outlier}, mode={next_mode}"
        ),
    )


def update_auto_hunter_config(
    db_file: Path,
    workspace_id: int,
    *,
    enabled: bool | None = None,
    interval_hours: int | None = None,
    daily_auto_scan_cap: int | None = None,
    quota_reserve_pct: int | None = None,
    min_views: int | None = None,
    min_outlier_mult: float | None = None,
    hot_filter_mode: str | None = None,
    notify_telegram: bool | None = None,
    actor: str = "api",
) -> dict[str, Any]:
    ws_id = max(1, int(workspace_id or 1))
    cur = get_auto_hunter_config(db_file, ws_id)
    with get_conn(db_file) as conn:
        upsert_auto_hunter_config_in_tx(
            conn,
            ws_id,
            cur,
            enabled=enabled,
            interval_hours=interval_hours,
            daily_auto_scan_cap=daily_auto_scan_cap,
            quota_reserve_pct=quota_reserve_pct,
            min_views=min_views,
            min_outlier_mult=min_outlier_mult,
            hot_filter_mode=hot_filter_mode,
            notify_telegram=notify_telegram,
            actor=actor,
        )
    return get_auto_hunter_config(db_file, ws_id)


def acknowledge_hot_trends(db_file: Path, workspace_id: int) -> int:
    ws_id = max(1, int(workspace_id or 1))
    _ensure_config_row(db_file, ws_id)
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE trend_auto_configs SET unseen_hot_count = 0 WHERE workspace_id = ?",
            (ws_id,),
        )
    return 0


def extract_views_and_outlier(source: str, metrics: dict[str, Any] | None) -> tuple[float, float]:
    m = metrics if isinstance(metrics, dict) else {}
    if source == "ad_library":
        reach = float(m.get("eu_reach") or m.get("eu_total_reach") or 0.0)
        days = float(m.get("days_running") or 0.0)
        pseudo_outlier = round(days / 30.0, 2) if days > 0 else 1.0
        return reach, pseudo_outlier
    views = float(m.get("views") or m.get("view_count") or m.get("play_count") or 0.0)
    outlier = float(m.get("outlier_mult") or 1.0)
    return views, outlier


def is_trend_item_hot(
    source: str,
    metrics: dict[str, Any] | str | None,
    *,
    min_views: int = 0,
    min_outlier_mult: float = 0.0,
    hot_filter_mode: str = "or",
) -> bool:
    """Evaluates whether a trend item passes the Hotness filter. Pinned links always pass."""
    m: dict[str, Any] = (
        loads_or(metrics, {}) if isinstance(metrics, str) else dict(metrics or {})
    )
    if bool(m.get("pinned")):
        return True

    views_active = int(min_views) > 0
    outlier_active = float(min_outlier_mult) > 1.0
    if not views_active and not outlier_active:
        return True

    views, outlier = extract_views_and_outlier(source, m)
    if source == "ad_library" and views <= 0.0:
        # Non-EU Ad Library entries without reach counters rely on active longevity (>=30 days)
        views_ok = float(m.get("days_running") or 0.0) >= 30.0
    else:
        views_ok = views >= float(min_views)
    outlier_ok = outlier >= float(min_outlier_mult)

    if views_active and outlier_active:
        if str(hot_filter_mode).lower() == "and":
            return views_ok and outlier_ok
        return views_ok or outlier_ok
    if views_active:
        return views_ok
    return outlier_ok


def evaluate_auto_quota_guard(
    paths: AppPaths,
    secrets: SecretsStore | None = None,
    *,
    quota_reserve_pct: int = 20,
    check_apify_live: bool = False,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Evaluates YouTube daily units and Apify monthly spend against the auto-scan reserve guard."""
    from videocreator.trends.readiness.apify import fetch_apify_usage_cached, get_cached_apify_usage

    sec = secrets or SecretsStore(paths.secrets_file)
    reserve = max(0, min(50, int(quota_reserve_pct)))
    max_frac = (100 - reserve) / 100.0

    yt_used = get_youtube_quota_used(paths.db_file, youtube_quota_day(now_dt))
    yt_auto_ceiling = int(DAILY_YOUTUBE_QUOTA_LIMIT * max_frac)
    yt_guarded = bool(
        reserve > 0
        and (yt_used + SEARCH_COST_UNITS + VIDEOS_COST_UNITS > yt_auto_ceiling)
    )

    apify_used: float | None = None
    apify_ceiling: float | None = None
    apify_auto_ceiling: float | None = None
    apify_guarded = False

    if sec.has(APIFY_TOKEN_KEY):
        usage = fetch_apify_usage_cached(
            paths, sec, force_refresh=False, now_dt=now_dt
        ) if check_apify_live else None
        if usage is None:
            usage = get_cached_apify_usage(paths, sec)
        if usage:
            if usage.get("used_usd") is not None:
                apify_used = float(usage["used_usd"])
            if usage.get("ceiling_usd") is not None:
                apify_ceiling = float(usage["ceiling_usd"])
                apify_auto_ceiling = round(apify_ceiling * max_frac, 2)
            if reserve > 0 and apify_used is not None and apify_auto_ceiling is not None:
                apify_guarded = apify_used >= apify_auto_ceiling or bool(usage.get("over_budget"))

    return {
        "reserve_pct": reserve,
        "max_auto_pct": 100 - reserve,
        "youtube_used": yt_used,
        "youtube_limit": DAILY_YOUTUBE_QUOTA_LIMIT,
        "youtube_auto_ceiling": yt_auto_ceiling,
        "youtube_guarded": yt_guarded,
        "apify_used_usd": apify_used,
        "apify_ceiling_usd": apify_ceiling,
        "apify_auto_ceiling_usd": apify_auto_ceiling,
        "apify_guarded": apify_guarded,
    }


def is_source_auto_quota_guarded(
    source_name: str,
    adapter: Any,
    guard_info: dict[str, Any],
) -> tuple[bool, str | None]:
    reserve = int(guard_info.get("reserve_pct") or 0)
    if reserve <= 0:
        return False, None
    max_pct = int(guard_info.get("max_auto_pct") or 80)
    if source_name == "youtube" and guard_info.get("youtube_guarded"):
        return (
            True,
            f"Tạm ngắt quét ngầm YouTube tại mốc {max_pct}% ({guard_info['youtube_used']:,}/{guard_info['youtube_limit']:,} units) để chừa {reserve}% cho quét tay",
        )
    if isinstance(adapter, APIFY_SOURCE_CLASSES) and guard_info.get("apify_guarded"):
        used = guard_info.get("apify_used_usd")
        ceil = guard_info.get("apify_ceiling_usd")
        detail = f"${used:.2f}/${ceil:.2f}" if used is not None and ceil is not None else f"≥ {max_pct}%"
        return (
            True,
            f"Tạm ngắt quét ngầm Apify tại mốc {max_pct}% ({detail}) để chừa {reserve}% cho quét tay",
        )
    return False, None


def count_auto_scans_today(
    db_file: Path, workspace_id: int, *, now_dt: datetime | None = None
) -> int:
    day_start, _ = local_day_window_utc(db_file, now_dt)
    row = query_one(
        db_file,
        """
        SELECT COUNT(*) AS c FROM trend_auto_runs
        WHERE workspace_id = ?
          AND created_at >= ?
          AND status IN ('queued', 'running', 'completed', 'failed')
        """,
        (int(workspace_id), day_start),
    )
    return int(row["c"]) if row else 0


def _has_active_scan_job(db_file: Path, workspace_id: int) -> bool:
    row = query_one(
        db_file,
        """
        SELECT 1 AS x FROM jobs
        WHERE workspace_id = ?
          AND kind IN ('scan_trends', 'trend_scan', 'auto_scan_trends')
          AND status IN ('queued', 'running', 'waiting_quota')
        LIMIT 1
        """,
        (int(workspace_id),),
    )
    return row is not None


def _parse_utc_iso(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    clean = str(raw).strip()
    try:
        dt = datetime.fromisoformat(clean.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _format_local_dt(dt_utc: datetime, tz_name: str, now_utc: datetime) -> str:
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    local_dt = dt_utc.astimezone(tz)
    now_local = now_utc.astimezone(tz)
    diff_days = (local_dt.date() - now_local.date()).days
    if diff_days == 0:
        day_label = "hôm nay"
    elif diff_days == 1:
        day_label = "ngày mai"
    elif diff_days == -1:
        day_label = "hôm qua"
    else:
        day_label = local_dt.strftime("%d/%m")
    return f"{local_dt.strftime('%H:%M')} {day_label}"


def get_auto_hunter_status(
    paths: AppPaths,
    secrets: SecretsStore,
    workspace_id: int,
    *,
    runnable_items: list[dict[str, Any]] | None = None,
    check_apify_live: bool = False,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Builds the complete UI status & telemetry payload for a workspace's Auto Trend Hunter."""
    from videocreator.trends.scan import build_trend_sources

    ws_id = max(1, int(workspace_id or 1))
    cur_now = utc_now(now_dt)
    tz_name = app_timezone(paths.db_file)
    cfg = get_auto_hunter_config(paths.db_file, ws_id)
    used_today = count_auto_scans_today(paths.db_file, ws_id, now_dt=cur_now)
    cap = int(cfg["daily_auto_scan_cap"])
    remaining_today = max(0, cap - used_today)
    guard = evaluate_auto_quota_guard(
        paths,
        secrets,
        quota_reserve_pct=cfg["quota_reserve_pct"],
        check_apify_live=check_apify_live,
        now_dt=cur_now,
    )

    if runnable_items is None:
        from videocreator.trends.readiness.sources import evaluate_source_statuses

        statuses = evaluate_source_statuses(paths, secrets, check_apify_live=check_apify_live, now_dt=cur_now)
        ready_names = {s["name"] for s in statuses if s["state"] == "ready"}
        w_rows = query_all(
            paths.db_file,
            "SELECT * FROM watch_items WHERE workspace_id = ? AND enabled = 1",
            (ws_id,),
        )
        runnable_items = [w for w in w_rows if str(w["source"]) in ready_names]

    adapters = build_trend_sources(paths, secrets, include_all=True)
    unguarded_items = [
        w
        for w in runnable_items
        if not is_source_auto_quota_guarded(str(w["source"]), adapters.get(str(w["source"])), guard)[0]
    ]

    last_dt = _parse_utc_iso(cfg["last_auto_scan_at"])
    last_local_label = (
        _format_local_dt(last_dt, tz_name, cur_now) if last_dt is not None else "Chưa quét tự động lần nào"
    )
    active_job = _has_active_scan_job(paths.db_file, ws_id)

    next_auto_scan_at: str | None = None
    if not cfg["enabled"]:
        next_state = "disabled"
        next_label = "Đang tắt tự động quét"
    elif active_job:
        next_state = "running"
        next_label = "Đang chạy quét xu hướng..."
    elif len(runnable_items) == 0:
        next_state = "no_sources"
        next_label = "Chờ bật nguồn & mục theo dõi"
    elif used_today >= cap:
        next_state = "daily_cap_reached"
        next_label = f"Đã chạy đủ {used_today}/{cap} lần hôm nay (mở lại 00:00 ngày mai)"
    elif len(unguarded_items) == 0:
        next_state = "quota_guarded"
        next_label = f"Tạm dừng bảo vệ {cfg['quota_reserve_pct']}% quota dự phòng"
    elif last_dt is None:
        next_state = "due_now"
        next_label = "Sẵn sàng tự quét bù ngay trong chu kỳ kế tiếp"
    else:
        next_dt = last_dt + timedelta(hours=int(cfg["interval_hours"]))
        next_auto_scan_at = next_dt.strftime(UTC_ISO_FORMAT)
        if cur_now >= next_dt:
            next_state = "due_now"
            next_label = "Đã quá hạn — sẽ tự quét bù ngay"
        else:
            next_state = "scheduled"
            next_label = _format_local_dt(next_dt, tz_name, cur_now)

    recent_runs = query_all(
        paths.db_file,
        """
        SELECT id, job_id, trigger_kind, status, upserted_count, new_items_count,
               hot_items_count, queued_analysis_count, suggestions_count, summary,
               created_at, finished_at
        FROM trend_auto_runs
        WHERE workspace_id = ?
        ORDER BY id DESC LIMIT 5
        """,
        (ws_id,),
    )

    return {
        "config": cfg,
        "used_scans_today": used_today,
        "remaining_scans_today": remaining_today,
        "last_auto_scan_label": last_local_label,
        "next_auto_scan_at": next_auto_scan_at,
        "next_run_state": next_state,
        "next_run_label": next_label,
        "quota_guard": guard,
        "recent_runs": recent_runs,
    }


def run_auto_trend_hunter_tick(
    paths: AppPaths,
    *,
    trigger_kind: str = "scheduled",
    workspace_id: int | None = None,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Checks all active workspaces (or one `workspace_id`) and enqueues due `auto_scan_trends` jobs."""
    from videocreator.trends.readiness.sources import evaluate_source_statuses
    from videocreator.trends.scan import build_trend_sources

    cur_now = utc_now(now_dt)
    now_iso = cur_now.strftime(UTC_ISO_FORMAT)

    secrets = SecretsStore(paths.secrets_file)
    if workspace_id is not None and int(workspace_id) > 0:
        workspaces = query_all(
            paths.db_file,
            "SELECT id, name FROM workspaces WHERE id = ? AND archived = 0",
            (int(workspace_id),),
        )
    else:
        workspaces = query_all(
            paths.db_file,
            "SELECT id, name FROM workspaces WHERE archived = 0 ORDER BY id ASC",
        )

    if not workspaces:
        return []

    # Source readiness may call the Apify API, so it is only evaluated once some workspace is due.
    ready_sources: set[str] | None = None
    adapters: dict[str, Any] = {}

    results: list[dict[str, Any]] = []
    for ws in workspaces:
        ws_id = int(ws["id"])
        cfg = get_auto_hunter_config(paths.db_file, ws_id)
        if not cfg["enabled"]:
            results.append({"workspace_id": ws_id, "status": "disabled"})
            continue

        if _has_active_scan_job(paths.db_file, ws_id):
            results.append({"workspace_id": ws_id, "status": "already_active"})
            continue

        last_dt = _parse_utc_iso(cfg["last_auto_scan_at"])
        interval_s = int(cfg["interval_hours"]) * 3600
        if last_dt is not None and (cur_now - last_dt).total_seconds() < interval_s:
            results.append({"workspace_id": ws_id, "status": "cooldown"})
            continue

        used_today = count_auto_scans_today(paths.db_file, ws_id, now_dt=cur_now)
        if used_today >= int(cfg["daily_auto_scan_cap"]):
            results.append({"workspace_id": ws_id, "status": "daily_cap_reached"})
            continue

        watch_rows = query_all(
            paths.db_file,
            "SELECT * FROM watch_items WHERE workspace_id = ? AND enabled = 1 ORDER BY id ASC",
            (ws_id,),
        )
        if watch_rows and ready_sources is None:
            statuses = evaluate_source_statuses(paths, secrets, check_apify_live=True, now_dt=cur_now)
            ready_sources = {s["name"] for s in statuses if s["state"] == "ready"}
            adapters = build_trend_sources(paths, secrets, include_all=True)
        runnable = [w for w in watch_rows if str(w["source"]) in (ready_sources or set())]
        if not runnable:
            results.append({"workspace_id": ws_id, "status": "no_runnable_sources"})
            continue

        guard = evaluate_auto_quota_guard(
            paths,
            secrets,
            quota_reserve_pct=cfg["quota_reserve_pct"],
            check_apify_live=True,
            now_dt=cur_now,
        )
        unguarded = [
            w
            for w in runnable
            if not is_source_auto_quota_guarded(str(w["source"]), adapters.get(str(w["source"])), guard)[0]
        ]
        if not unguarded:
            guard_msg = (
                f"Tạm dừng quét ngầm để chừa {cfg['quota_reserve_pct']}% quota dự phòng cho quét tay."
            )
            _ensure_config_row(paths.db_file, ws_id)
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    """
                    UPDATE trend_auto_configs
                    SET last_auto_status = 'quota_guarded', last_auto_summary = ?, updated_at = ?
                    WHERE workspace_id = ?
                    """,
                    (guard_msg, now_iso, ws_id),
                )
            results.append({"workspace_id": ws_id, "status": "quota_guarded"})
            continue

        eff_trigger = (
            "startup_catchup"
            if trigger_kind == "startup_catchup"
            or (last_dt is not None and (cur_now - last_dt).total_seconds() >= interval_s + 1800)
            else "scheduled"
        )
        _ensure_config_row(paths.db_file, ws_id)
        with get_conn(paths.db_file) as conn:
            cur = conn.execute(
                """
                INSERT INTO trend_auto_runs (workspace_id, trigger_kind, status, created_at)
                VALUES (?, ?, 'queued', ?)
                """,
                (ws_id, eff_trigger, now_iso),
            )
            run_id = int(cur.lastrowid or 0)

        job_id = enqueue_job(
            paths.db_file,
            AUTO_SCAN_JOB_KIND,
            ref_id=run_id,
            lane="io",
            workspace_id=ws_id,
        )
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE trend_auto_runs SET job_id = ? WHERE id = ?",
                (job_id, run_id),
            )
            # `last_auto_scan_at` is stamped when the scan completes, so a failed run is retried on the
            # next tick (each failure still uses one of the day's `daily_auto_scan_cap` runs).
            conn.execute(
                """
                UPDATE trend_auto_configs
                SET last_trigger_kind = ?, last_auto_status = 'queued', updated_at = ?
                WHERE workspace_id = ?
                """,
                (eff_trigger, now_iso, ws_id),
            )
        results.append(
            {
                "workspace_id": ws_id,
                "status": "queued",
                "run_id": run_id,
                "job_id": job_id,
                "trigger_kind": eff_trigger,
            }
        )
    return results


def _notify_hot_trends_telegram(
    paths: AppPaths,
    workspace_id: int,
    hot_rows: list[dict[str, Any]],
    new_items_count: int,
) -> None:
    from videocreator.trends.scan import SOURCE_DISPLAY_LABELS

    ws_row = query_one(paths.db_file, "SELECT name FROM workspaces WHERE id = ?", (workspace_id,))
    ws_name = str((ws_row or {}).get("name") or f"Workspace #{workspace_id}")
    lines = [
        f"🔥 SĂN XU HƯỚNG TỰ ĐỘNG ({ws_name})",
        f"Bắt được {len(hot_rows)} video đạt ngưỡng Hot (trong {new_items_count} video mới):",
    ]
    for idx, r in enumerate(hot_rows[:5], start=1):
        src_label = SOURCE_DISPLAY_LABELS.get(str(r.get("source") or ""), str(r.get("source") or ""))
        m = loads_or(r.get("metrics_json"), {})
        views, outlier = extract_views_and_outlier(str(r.get("source") or ""), m)
        author = str(r.get("author") or "").strip()
        author_part = f" @{author}" if author else ""
        stat_parts: list[str] = []
        if views > 0:
            stat_parts.append(f"{int(views):,} views")
        if outlier > 1.02:
            stat_parts.append(f"Outlier {outlier:.2f}x")
        stat_str = f" — {', '.join(stat_parts)}" if stat_parts else ""
        lines.append(f"{idx}. [{src_label}]{author_part}{stat_str}\n   {r.get('url') or ''}")
    lines.append("⏳ Đã tự động đưa vào phân tích công thức Hook & đối chiếu Kho Shot.")
    try:
        send_text(paths, "\n".join(lines), respect_quiet_hours=True, topic="trends")
    except Exception as exc:
        logger.debug("Telegram hot trend notification skipped: %s", exc)


def run_auto_scan_trends_job(
    paths: AppPaths,
    run_id: int,
    *,
    source_overrides: dict[str, Any] | None = None,
    now_dt: datetime | None = None,
    writer_provider: Any = None,
) -> str:
    """Executes one scheduled/catch-up Auto Trend Hunter job (`auto_scan_trends`)."""
    from videocreator.api.v1.routes_system import clear_nav_counts_cache
    from videocreator.trends.analyse_queue import enqueue_top_trends
    from videocreator.trends.readiness.ai import check_ai_readiness
    from videocreator.trends.scan import scan_all
    from videocreator.trends.suggest import make_suggestions

    run_row = query_one(paths.db_file, "SELECT * FROM trend_auto_runs WHERE id = ?", (int(run_id),))
    if run_row is None:
        # `ref_id` is a run id, never a workspace id; without its row there is nothing safe to scan.
        logger.warning("Auto trend scan skipped: trend_auto_runs #%s not found", run_id)
        return f"Bỏ qua: không tìm thấy lượt quét tự động #{run_id}"
    ws_id = int(run_row["workspace_id"] or 1)
    cfg = get_auto_hunter_config(paths.db_file, ws_id)
    cur_now = utc_now(now_dt)
    now_iso = cur_now.strftime(UTC_ISO_FORMAT)
    cleanup_expired_reference_videos(paths, now_dt=cur_now)

    _ensure_config_row(paths.db_file, ws_id)
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_auto_runs SET status = 'running' WHERE id = ?", (int(run_id),))
        conn.execute(
            "UPDATE trend_auto_configs SET last_auto_status = 'running', updated_at = ? WHERE workspace_id = ?",
            (now_iso, ws_id),
        )

    try:
        report_active_job_progress(
            0.05,
            "Nhân viên Săn Xu Hướng đang kiểm tra danh sách kênh & hạn mức bảo vệ...",
            db_file=paths.db_file,
        )
        scan_res = scan_all(
            paths,
            workspace_id=ws_id,
            source_overrides=source_overrides,
            now_dt=cur_now,
            auto_mode=True,
            quota_reserve_pct=int(cfg["quota_reserve_pct"]),
        )
        upserted = int(scan_res.get("upserted") or 0)
        new_items = int(scan_res.get("new_items") or 0)
        upserted_ids: list[int] = list(scan_res.get("upserted_ids") or [])
        new_item_ids: set[int] = set(scan_res.get("new_item_ids") or [])

        hot_rows: list[dict[str, Any]] = []
        new_hot_rows: list[dict[str, Any]] = []
        if upserted_ids:
            placeholders = ",".join("?" for _ in upserted_ids)
            fetched_rows = query_all(
                paths.db_file,
                f"SELECT * FROM trend_items WHERE id IN ({placeholders}) ORDER BY score DESC",
                tuple(upserted_ids),
            )
            for r in fetched_rows:
                if is_trend_item_hot(
                    str(r["source"]),
                    r.get("metrics_json"),
                    min_views=cfg["min_views"],
                    min_outlier_mult=cfg["min_outlier_mult"],
                    hot_filter_mode=cfg["hot_filter_mode"],
                ):
                    hot_rows.append(r)
                    if int(r["id"]) in new_item_ids or not r.get("analysis_json"):
                        new_hot_rows.append(r)

        ai_info = check_ai_readiness(paths, SecretsStore(paths.secrets_file))
        queued: list[int] = []
        created_sugs: list[int] = []
        ai_note = ""

        if ai_info["ready"]:
            if hot_rows or (cfg["min_views"] <= 0 and cfg["min_outlier_mult"] <= 1.0):
                report_active_job_progress(
                    0.86,
                    "Đang lọc video đạt ngưỡng Hot để phân tích công thức AI...",
                    db_file=paths.db_file,
                )
                queued = enqueue_top_trends(
                    paths,
                    workspace_id=ws_id,
                    min_views=cfg["min_views"],
                    min_outlier_mult=cfg["min_outlier_mult"],
                    hot_filter_mode=cfg["hot_filter_mode"],
                    now_dt=cur_now,
                )
                if not queued:
                    from videocreator.campaigns.crud import has_active_campaign

                    if has_active_campaign(paths.db_file, ws_id):
                        ai_note = "kênh đang chạy chiến dịch → Conductor tự tạo đề xuất"
                    else:
                        report_active_job_progress(
                            0.93,
                            "Đang sinh đề xuất kịch bản từ các video Hot...",
                            db_file=paths.db_file,
                        )
                        try:
                            created_sugs = make_suggestions(
                                paths,
                                writer_provider=writer_provider,
                                workspace_id=ws_id,
                                min_views=cfg["min_views"],
                                min_outlier_mult=cfg["min_outlier_mult"],
                                hot_filter_mode=cfg["hot_filter_mode"],
                            )
                        except AIError as exc:
                            logger.warning("Auto trend suggestions skipped: %s", exc)
                            ai_note = "bỏ qua đề xuất do lỗi AI"
            else:
                ai_note = "0 video đạt ngưỡng Hot → tiết kiệm lượt AI"
        else:
            ai_note = "chưa có AI"

        errors = scan_res.get("errors") or {}
        parts = [f"Tự động quét: {new_items} mới / {upserted} cập nhật", f"{len(hot_rows)} Hot"]
        if queued:
            parts.append(f"{len(queued)} phân tích AI")
        elif created_sugs:
            parts.append(f"{len(created_sugs)} đề xuất mới")
        elif ai_note:
            parts.append(ai_note)
        if errors:
            parts.append(f"bỏ qua {len(errors)} nguồn")
        summary_step = ", ".join(parts)[:140]
        report_active_job_progress(1.0, summary_step, db_file=paths.db_file)

        done_iso = utc_now(now_dt).strftime(UTC_ISO_FORMAT)
        with get_conn(paths.db_file) as conn:
            if run_row:
                conn.execute(
                    """
                    UPDATE trend_auto_runs
                    SET status = 'completed',
                        scanned_sources = ?,
                        upserted_count = ?,
                        new_items_count = ?,
                        hot_items_count = ?,
                        queued_analysis_count = ?,
                        suggestions_count = ?,
                        summary = ?,
                        finished_at = ?
                    WHERE id = ?
                    """,
                    (
                        int(scan_res.get("scanned_items") or 0),
                        upserted,
                        new_items,
                        len(hot_rows),
                        len(queued),
                        len(created_sugs),
                        summary_step,
                        done_iso,
                        int(run_id),
                    ),
                )
            conn.execute(
                """
                UPDATE trend_auto_configs
                SET last_auto_scan_at = ?,
                    last_auto_status = 'completed',
                    last_auto_summary = ?,
                    last_new_items = ?,
                    last_hot_items = ?,
                    unseen_hot_count = unseen_hot_count + ?,
                    updated_at = ?
                WHERE workspace_id = ?
                """,
                (done_iso, summary_step, new_items, len(hot_rows), len(new_hot_rows), done_iso, ws_id),
            )

        clear_nav_counts_cache()
        if new_hot_rows and cfg["notify_telegram"]:
            _notify_hot_trends_telegram(paths, ws_id, new_hot_rows, new_items)

        err_detail = (
            " | Nguồn lỗi/bỏ qua: " + "; ".join(f"{k}: {v}" for k, v in errors.items())
            if errors
            else ""
        )
        return f"{summary_step}{err_detail}"
    except Exception as exc:
        fail_iso = utc_now(now_dt).strftime(UTC_ISO_FORMAT)
        err_msg = str(exc)[:200]
        with get_conn(paths.db_file) as conn:
            if run_row:
                conn.execute(
                    "UPDATE trend_auto_runs SET status = 'failed', summary = ?, finished_at = ? WHERE id = ?",
                    (err_msg, fail_iso, int(run_id)),
                )
            conn.execute(
                "UPDATE trend_auto_configs SET last_auto_status = 'failed', last_auto_summary = ?, updated_at = ? WHERE workspace_id = ?",
                (err_msg, fail_iso, ws_id),
            )
        raise
