"""Channel health stats collection, reach/follower drop alerts, and network overview (WP-3.1)."""
from __future__ import annotations

import logging
import statistics
from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from videocreator.ai.budget import app_timezone
from videocreator.channels import current_mix, get_channel_profile
from videocreator.db import get_setting, get_write_conn, query_all, query_one, set_setting
from videocreator.network.followers import fetch_follower_count
from videocreator.paths import AppPaths
from videocreator.tg.sender import send_text
from videocreator.timeutil import (
    UTC_ISO_FORMAT,
    local_day,
    parse_iso_utc,
    utc_now,
    utc_now_iso,
    zone_or_default,
)
from videocreator.workspaces import list_workspaces

logger = logging.getLogger("videocreator.network.health")

ALERT_COOLDOWN_DAYS = 7


def _window_72h_views(
    db_file: Path,
    account_id: int,
    start_utc: datetime,
    end_utc: datetime,
) -> list[int]:
    """Returns 72h post_metrics views (`NULL` treated as `0`) for `posted` posts in `[start_utc, end_utc)`."""
    start_iso = start_utc.astimezone(timezone.utc).strftime(UTC_ISO_FORMAT)
    end_iso = end_utc.astimezone(timezone.utc).strftime(UTC_ISO_FORMAT)
    rows = query_all(
        db_file,
        """
        SELECT COALESCE(m.views, 0) AS views
        FROM posts p
        JOIN post_metrics m ON m.post_id = p.id AND m.checkpoint = '72h'
        WHERE p.account_id = ?
          AND p.status = 'posted'
          AND p.posted_at IS NOT NULL
          AND p.posted_at >= ?
          AND p.posted_at < ?
        ORDER BY p.posted_at ASC, p.id ASC
        """,
        (int(account_id), start_iso, end_iso),
    )
    return [int(r["views"] or 0) for r in rows]


def collect_channel_stats(
    paths: AppPaths,
    *,
    day: str | None = None,
    now_dt: datetime | None = None,
    follower_reader: Callable[[dict[str, Any]], int | None] | None = None,
) -> int:
    """Collects daily `posts`, 72h median views, and `followers` for enabled accounts of active workspaces (D3, D5)."""
    tz_name = app_timezone(paths.db_file)
    tz = zone_or_default(tz_name)
    day_str = day.strip() if day and day.strip() else local_day(tz_name, now_dt=now_dt)
    d = date.fromisoformat(day_str)

    day_start_utc = datetime.combine(d, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(d + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(
        timezone.utc
    )
    day_start_iso = day_start_utc.strftime(UTC_ISO_FORMAT)
    day_end_iso = day_end_utc.strftime(UTC_ISO_FORMAT)

    recent_start_utc = day_end_utc - timedelta(days=10)
    recent_end_utc = day_end_utc - timedelta(days=3)

    accounts = query_all(
        paths.db_file,
        """
        SELECT a.*
        FROM accounts a
        JOIN workspaces w ON w.id = a.workspace_id
        WHERE a.enabled = 1
          AND COALESCE(w.archived, 0) = 0
        ORDER BY a.id ASC
        """,
    )
    if not accounts:
        return 0

    collected_iso = utc_now_iso(now_dt)
    written = 0

    for acc in accounts:
        acc_id = int(acc["id"])
        cnt_row = query_one(
            paths.db_file,
            """
            SELECT COUNT(*) AS c
            FROM posts
            WHERE account_id = ?
              AND status = 'posted'
              AND posted_at IS NOT NULL
              AND posted_at >= ?
              AND posted_at < ?
            """,
            (acc_id, day_start_iso, day_end_iso),
        )
        posts_cnt = int((cnt_row or {}).get("c") or 0)

        recent_views = _window_72h_views(
            paths.db_file, acc_id, recent_start_utc, recent_end_utc
        )
        median_72h = (
            round(float(statistics.median(recent_views)), 2)
            if len(recent_views) >= 3
            else None
        )

        followers: int | None
        try:
            if follower_reader is not None:
                raw_f = follower_reader(dict(acc))
            else:
                raw_f = fetch_follower_count(paths, dict(acc))
            followers = int(raw_f) if raw_f is not None else None
        except Exception as exc:
            logger.warning(
                "Follower reader failed for account #%s (%s): %s",
                acc_id,
                acc.get("platform"),
                exc,
            )
            followers = None

        with get_write_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO channel_stats (
                    account_id, day, followers, posts, median_views_72h, collected_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, day) DO UPDATE SET
                    followers = excluded.followers,
                    posts = excluded.posts,
                    median_views_72h = excluded.median_views_72h,
                    collected_at = excluded.collected_at
                """,
                (acc_id, day_str, followers, posts_cnt, median_72h, collected_iso),
            )
        written += 1

    return written


def detect_reach_drop(
    db_file: Path,
    account_id: int,
    *,
    now_dt: datetime | None = None,
) -> dict[str, Any] | None:
    """Detects reach drop when recent 72h median `[now-10d, now-3d)` (< 50%) falls below 28-day baseline `[now-31d, now-3d)` (D5)."""
    ref_utc = utc_now(now_dt)
    end_3d = ref_utc - timedelta(days=3)
    recent_vals = _window_72h_views(db_file, account_id, ref_utc - timedelta(days=10), end_3d)
    if len(recent_vals) < 3:
        return None
    baseline_vals = _window_72h_views(db_file, account_id, ref_utc - timedelta(days=31), end_3d)
    if len(baseline_vals) < 10:
        return None

    med_recent = float(statistics.median(recent_vals))
    med_baseline = float(statistics.median(baseline_vals))
    if med_baseline <= 0.0:
        return None
    if med_recent >= 0.5 * med_baseline:
        return None

    pct = int(round((med_recent * 100.0) / med_baseline))
    return {
        "kind": "reach",
        "account_id": int(account_id),
        "median_recent": round(med_recent, 1),
        "median_baseline": round(med_baseline, 1),
        "pct": pct,
        "recent_posts": len(recent_vals),
        "baseline_posts": len(baseline_vals),
    }


def detect_follower_drop(
    db_file: Path,
    account_id: int,
    *,
    day: str,
) -> dict[str, Any] | None:
    """Detects strict 3-day consecutive follower decline ending on `day`: `f[d-3] > f[d-2] > f[d-1] > f[d]` (D6)."""
    target_day = date.fromisoformat(day.strip())
    days_4 = [(target_day - timedelta(days=offset)).isoformat() for offset in (3, 2, 1, 0)]
    rows = query_all(
        db_file,
        """
        SELECT day, followers
        FROM channel_stats
        WHERE account_id = ? AND day IN (?, ?, ?, ?)
        """,
        (int(account_id), *days_4),
    )
    by_day = {str(r["day"]): r.get("followers") for r in rows}
    if len(by_day) < 4:
        return None

    vals: list[int] = []
    for ds in days_4:
        raw_v = by_day.get(ds)
        if raw_v is None:
            return None
        vals.append(int(raw_v))

    if vals[0] > vals[1] > vals[2] > vals[3]:
        return {
            "kind": "followers",
            "account_id": int(account_id),
            "days": days_4,
            "values": vals,
        }
    return None


def _resolve_follower_alert_day(
    db_file: Path,
    account_id: int,
    *,
    now_dt: datetime | None = None,
) -> str:
    today_str = local_day(app_timezone(db_file), now_dt=now_dt)
    yesterday_str = (date.fromisoformat(today_str) - timedelta(days=1)).isoformat()
    has_today = query_one(
        db_file,
        "SELECT 1 AS ok FROM channel_stats WHERE account_id = ? AND day = ?",
        (int(account_id), today_str),
    )
    if has_today is not None:
        return today_str
    has_yesterday = query_one(
        db_file,
        "SELECT 1 AS ok FROM channel_stats WHERE account_id = ? AND day = ?",
        (int(account_id), yesterday_str),
    )
    if has_yesterday is not None:
        return yesterday_str
    return today_str


def _format_reach_alert_message(
    ws_name: str,
    platform: str,
    acc_name: str,
    info: dict[str, Any],
) -> str:
    rec = int(round(float(info["median_recent"])))
    base = int(round(float(info["median_baseline"])))
    pct = int(info["pct"])
    return (
        f"⚠️ {ws_name} · {platform} {acc_name}: view trung vị 72h của bài gần đây {rec} "
        f"chỉ bằng {pct}% mức 28 ngày ({base}). Có thể đang bị giảm tiếp cận."
    )


def _format_follower_alert_message(
    ws_name: str,
    platform: str,
    acc_name: str,
    info: dict[str, Any],
) -> str:
    a, b, c, d = [int(v) for v in info["values"]]
    return (
        f"📉 {ws_name} · {platform} {acc_name}: follower giảm 3 ngày liền "
        f"({a} → {b} → {c} → {d})."
    )


def send_network_alerts(
    paths: AppPaths,
    *,
    now_dt: datetime | None = None,
    sender: Callable[[str], Any] | None = None,
) -> int:
    """Sends reach-drop and follower-drop alerts respecting the 7-day per-account/per-kind cooldown (D7).

    `send_text(..., respect_quiet_hours=True)` drops messages during quiet hours and returns `[]`,
    so cooldown timestamps are recorded only when delivery returns a truthy result; dropped alerts
    are retried on the next hourly tick.
    """
    ref_utc = utc_now(now_dt)
    now_iso = ref_utc.strftime(UTC_ISO_FORMAT)
    cooldown = timedelta(days=ALERT_COOLDOWN_DAYS)

    accounts = query_all(
        paths.db_file,
        """
        SELECT a.id, a.platform, a.name AS account_name, w.name AS workspace_name
        FROM accounts a
        JOIN workspaces w ON w.id = a.workspace_id
        WHERE a.enabled = 1
          AND COALESCE(w.archived, 0) = 0
        ORDER BY a.id ASC
        """,
    )
    sent_count = 0

    for acc in accounts:
        acc_id = int(acc["id"])
        platform = str(acc["platform"] or "")
        acc_name = str(acc["account_name"] or f"#{acc_id}")
        ws_name = str(acc["workspace_name"] or "")

        candidates: list[tuple[str, str]] = []
        reach = detect_reach_drop(paths.db_file, acc_id, now_dt=ref_utc)
        if reach is not None:
            candidates.append(
                ("reach", _format_reach_alert_message(ws_name, platform, acc_name, reach))
            )

        f_day = _resolve_follower_alert_day(paths.db_file, acc_id, now_dt=ref_utc)
        fol = detect_follower_drop(paths.db_file, acc_id, day=f_day)
        if fol is not None:
            candidates.append(
                ("followers", _format_follower_alert_message(ws_name, platform, acc_name, fol))
            )

        for kind, msg in candidates:
            setting_key = f"network_alert:{acc_id}:{kind}"
            last_raw = get_setting(paths.db_file, setting_key)
            last_dt = parse_iso_utc(last_raw) if last_raw else None
            if last_dt is not None and (ref_utc - last_dt) < cooldown:
                continue

            result = (
                sender(msg)
                if sender is not None
                else send_text(paths, msg, respect_quiet_hours=True)
            )
            if bool(result):
                set_setting(paths.db_file, setting_key, now_iso)
                sent_count += 1

    return sent_count


def network_overview(
    db_file: Path,
    *,
    now_dt: datetime | None = None,
) -> list[dict[str, Any]]:
    """Returns per-workspace network health cards for all non-archived workspaces (WP-3.1)."""
    ref_utc = utc_now(now_dt)
    tz_name = app_timezone(db_file)
    today_str = local_day(tz_name, now_dt=ref_utc)
    start_28d = (date.fromisoformat(today_str) - timedelta(days=27)).isoformat()
    end_3d = ref_utc - timedelta(days=3)

    workspaces = list_workspaces(db_file, include_archived=False)
    out: list[dict[str, Any]] = []

    for ws in workspaces:
        ws_id = int(ws["id"])
        ws_name = str(ws.get("name") or "")
        prof = get_channel_profile(db_file, ws_id)
        mix = current_mix(db_file, ws_id)

        acc_rows = query_all(
            db_file,
            """
            SELECT id, platform, name
            FROM accounts
            WHERE workspace_id = ? AND enabled = 1
            ORDER BY id ASC
            """,
            (ws_id,),
        )
        accounts_out: list[dict[str, Any]] = []
        for acc in acc_rows:
            acc_id = int(acc["id"])
            platform = str(acc["platform"] or "")
            acc_name = str(acc["name"] or f"#{acc_id}")

            stat_rows = query_all(
                db_file,
                """
                SELECT day, followers, posts, median_views_72h
                FROM channel_stats
                WHERE account_id = ? AND day >= ? AND day <= ?
                ORDER BY day ASC
                """,
                (acc_id, start_28d, today_str),
            )
            series_28d = [
                {
                    "day": str(sr["day"]),
                    "followers": int(sr["followers"]) if sr.get("followers") is not None else None,
                    "posts": int(sr.get("posts") or 0),
                    "median_views_72h": (
                        round(float(sr["median_views_72h"]), 1)
                        if sr.get("median_views_72h") is not None
                        else None
                    ),
                }
                for sr in stat_rows
            ]

            latest_fol_row = query_one(
                db_file,
                """
                SELECT followers
                FROM channel_stats
                WHERE account_id = ? AND followers IS NOT NULL
                ORDER BY day DESC
                LIMIT 1
                """,
                (acc_id,),
            )
            followers = (
                int(latest_fol_row["followers"])
                if latest_fol_row is not None and latest_fol_row.get("followers") is not None
                else None
            )
            non_null_28d = [pt["followers"] for pt in series_28d if pt["followers"] is not None]
            followers_delta_28d = (
                int(followers - int(non_null_28d[0]))
                if followers is not None and non_null_28d
                else None
            )

            recent_views = _window_72h_views(
                db_file, acc_id, ref_utc - timedelta(days=10), end_3d
            )
            baseline_views = _window_72h_views(
                db_file, acc_id, ref_utc - timedelta(days=31), end_3d
            )
            median_recent = (
                round(float(statistics.median(recent_views)), 1)
                if len(recent_views) >= 3
                else None
            )
            median_baseline = (
                round(float(statistics.median(baseline_views)), 1)
                if baseline_views
                else None
            )

            alerts: list[dict[str, Any]] = []
            reach = detect_reach_drop(db_file, acc_id, now_dt=ref_utc)
            if reach is not None:
                alerts.append(
                    {
                        **reach,
                        "message": _format_reach_alert_message(ws_name, platform, acc_name, reach),
                    }
                )
            f_day = _resolve_follower_alert_day(db_file, acc_id, now_dt=ref_utc)
            fol = detect_follower_drop(db_file, acc_id, day=f_day)
            if fol is not None:
                alerts.append(
                    {
                        **fol,
                        "message": _format_follower_alert_message(
                            ws_name, platform, acc_name, fol
                        ),
                    }
                )

            accounts_out.append(
                {
                    "account_id": acc_id,
                    "platform": platform,
                    "name": acc_name,
                    "followers": followers,
                    "followers_delta_28d": followers_delta_28d,
                    "median_recent": median_recent,
                    "median_baseline": median_baseline,
                    "series_28d": series_28d,
                    "alerts": alerts,
                }
            )

        out.append(
            {
                "workspace_id": ws_id,
                "name": ws_name,
                "niche": str(ws.get("niche") or ""),
                "stage": str(prof["stage"]),
                "stage_suggestion": str(prof["stage_suggestion"] or ""),
                "mix": mix,
                "accounts": accounts_out,
            }
        )

    return out
