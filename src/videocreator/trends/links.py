"""Pasted Facebook / Instagram video links as trend items (web form and Telegram `/link`).

The owner finds a good Reel by hand (Facebook Reels feed, a Page, a Profile) and pastes the
link. The app reads that one public video's metadata with the pinned yt-dlp (no login, no
cookies, `BR-REF-04`), stores it as a trend item flagged `pinned`, and queues `analyse_trend`
so it is downloaded, analysed with rea-video and offered for suggestions ahead of scanned items.
"""
from __future__ import annotations
import json
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.ai.base import BudgetExceeded
from videocreator.localday import budget_day
from videocreator.jobs import QuotaWaitRequested
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.ffmpeg import no_window_creationflags
from videocreator.trends.analyse_queue import (
    enqueue_trend_analysis,
    other_analysis_jobs_pending,
    set_analysis_status,
)
from videocreator.trends.base import TrendItem
from videocreator.trends.download import find_yt_dlp_command
from videocreator.trends.link_parse import classify_video_url, parse_single_video
from videocreator.trends.scan import upsert_trend_item

logger = logging.getLogger("videocreator.trends.links")

MAX_PASTED_LINKS_PER_DAY = 20
YTDLP_TIMEOUT_S = 90


def _pasted_count_key(day: str) -> str:
    return f"pasted_links:{day}"


def _today_key(db_file: Path, now_dt: datetime | None) -> str:
    return _pasted_count_key(budget_day(db_file, now_dt))


def _check_daily_cap(db_file: Path, *, now_dt: datetime | None = None) -> None:
    row = query_one(db_file, "SELECT value FROM settings WHERE key = ?", (_today_key(db_file, now_dt),))
    used = int(row["value"]) if row and str(row["value"]).isdigit() else 0
    if used >= MAX_PASTED_LINKS_PER_DAY:
        raise ValueError(f"Đã đủ {MAX_PASTED_LINKS_PER_DAY} link hôm nay. Hãy thử lại vào ngày mai.")


def _count_link(db_file: Path, *, now_dt: datetime | None = None) -> None:
    """Counts one successfully read link (failed reads and typos do not use the day's slots)."""
    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, '1')
            ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT)
            """,
            (_today_key(db_file, now_dt),),
        )


def read_video_metadata(url: str) -> dict[str, Any]:
    """Runs the pinned yt-dlp for ONE public video, metadata only. Messages never embed stderr."""
    # --ignore-config: a user-level yt-dlp.conf (cookies...) must never apply (BR-REF-04).
    cmd = [*find_yt_dlp_command(), "--ignore-config", "--skip-download", "--no-playlist", "-J", "--no-warnings", "--", url]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=YTDLP_TIMEOUT_S, check=False, creationflags=no_window_creationflags(),
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Nền tảng không trả lời kịp. Hãy thử lại sau.") from exc
    if proc.returncode != 0 or not proc.stdout.strip():
        logger.info("yt-dlp could not read %s: %s", url, proc.stderr[-500:])
        raise ValueError(
            "Không đọc được video này khi không đăng nhập (video riêng tư, đã xoá, hoặc nền tảng chặn). "
            "Hãy tải file về rồi bấm 'Nạp video tham khảo' ở bài tương ứng."
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("yt-dlp trả về dữ liệu không đọc được. Hãy thử lại sau.") from exc
    if not isinstance(data, dict):
        raise ValueError("yt-dlp trả về dữ liệu không đọc được. Hãy thử lại sau.")
    return data


def add_pasted_link(
    paths: AppPaths,
    url: str,
    *,
    workspace_id: int | None = None,
    actor: str = "ui",
    now_dt: datetime | None = None,
) -> tuple[int, TrendItem]:
    """Validates, reads, stores and queues analysis for one pasted video link."""
    platform, clean_url = classify_video_url(url)
    _check_daily_cap(paths.db_file, now_dt=now_dt)
    data = read_video_metadata(clean_url)
    item = parse_single_video(data, platform=platform, url=clean_url, now_dt=now_dt)
    _count_link(paths.db_file, now_dt=now_dt)
    trend_id = upsert_trend_item(
        paths.db_file, item, workspace_id=workspace_id, now_dt=now_dt
    )

    enqueue_trend_analysis(paths, trend_id)
    with get_conn(paths.db_file) as conn:
        record_audit(
            conn, actor=actor, action="trends.link_added", object_type="trend_item",
            object_id=trend_id, detail=clean_url,
        )
    return trend_id, item


def suggest_after_analysis(
    paths: AppPaths, trend_item_id: int, *, pinned: bool, writer_provider: Any = None
) -> list[int]:
    """Suggestions once an analysis ends (`FR-TRD-07`, skipped for workspaces with an active campaign per D10)."""
    from videocreator.campaigns.crud import has_active_campaign
    from videocreator.trends.suggest import make_suggestions

    made: list[int] = []
    if pinned:
        item_ws = query_one(paths.db_file, "SELECT workspace_id FROM trend_items WHERE id = ?", (trend_item_id,))
        pinned_ws_id = int((item_ws or {}).get("workspace_id") or 1)
        if not has_active_campaign(paths.db_file, pinned_ws_id):
            made += make_suggestions(
                paths,
                trend_item_ids=[trend_item_id],
                max_suggestions=1,
                writer_provider=writer_provider,
                workspace_id=pinned_ws_id,
            )
    # Whichever analysis ends last (scanned or pasted) closes the batch, so scanned videos are
    # never left without suggestions because a pasted link happened to finish after them.
    # Each channel is suggested on its own, against its own shot library and daily cap.
    if not other_analysis_jobs_pending(paths, trend_item_id):
        ws_rows = query_all(
            paths.db_file,
            """
            SELECT DISTINCT COALESCE(t.workspace_id, 1) AS ws_id FROM trend_items t
            WHERE t.analysis_json IS NOT NULL AND t.analysis_json != ''
              AND NOT EXISTS (SELECT 1 FROM suggestions s WHERE s.trend_item_id = t.id)
            ORDER BY ws_id ASC
            """,
        )
        for ws_row in ws_rows:
            scan_ws_id = int(ws_row["ws_id"])
            if has_active_campaign(paths.db_file, scan_ws_id):
                continue
            made += make_suggestions(paths, writer_provider=writer_provider, workspace_id=scan_ws_id)
    return made


def run_analyse_trend_job(
    paths: AppPaths,
    trend_item_id: int,
    *,
    now_dt: datetime | None = None,
    writer_provider: Any = None,
) -> str:
    """Job handler for `analyse_trend`: analyse one trend video, then assign format & make suggestions."""
    from videocreator.trends.analyse import analyse_trend_item

    row = query_one(
        paths.db_file,
        "SELECT analysis_json, json_extract(metrics_json, '$.pinned') AS pinned FROM trend_items WHERE id = ?",
        (trend_item_id,),
    )
    if row is None:
        return f"Trend item #{trend_item_id} no longer exists"
    raw_analysis = row.get("analysis_json")
    if raw_analysis:
        parsed_analysis = loads_or(raw_analysis, {})
        mode = parsed_analysis.get("analysis_mode") if isinstance(parsed_analysis, dict) else None
        if mode != "metadata_only":
            set_analysis_status(paths, trend_item_id, "done", now_dt=now_dt)
            return f"Trend item #{trend_item_id} was already analysed; nothing to do"
    pinned = bool(row.get("pinned"))
    set_analysis_status(paths, trend_item_id, "running", now_dt=now_dt)
    try:
        # Hand-picked (pinned) videos have their own daily cap, so they skip the scan's download cap.
        analyse_trend_item(
            paths,
            trend_item_id,
            writer_provider=writer_provider,
            ignore_download_cap=pinned,
        )
    except QuotaWaitRequested:
        # The job stays alive as 'waiting_quota' and resumes itself, so the item is just queued again.
        set_analysis_status(paths, trend_item_id, "queued", now_dt=now_dt)
        raise
    except Exception as exc:
        reason = "Đã vượt ngân sách AI trong ngày." if isinstance(exc, BudgetExceeded) else str(exc)[:160]
        set_analysis_status(paths, trend_item_id, "failed", reason, now_dt=now_dt)
        # The last job of a scan batch makes the suggestions even when its own item failed.
        try:
            suggest_after_analysis(paths, trend_item_id, pinned=pinned, writer_provider=writer_provider)
        except Exception as sug_exc:
            logger.warning("Suggestions after failed analysis of #%d skipped: %s", trend_item_id, sug_exc)
        raise
    set_analysis_status(paths, trend_item_id, "done", now_dt=now_dt)
    try:
        from videocreator.trends.formats import assign_format

        assign_format(paths, trend_item_id, writer_provider=writer_provider, now_dt=now_dt)
    except Exception as fmt_exc:
        logger.warning("Format assignment for trend item #%d skipped: %s", trend_item_id, fmt_exc)
    ref = query_one(
        paths.db_file,
        "SELECT path FROM reference_videos WHERE trend_item_id = ? AND deleted_at IS NULL",
        (trend_item_id,),
    )
    made = suggest_after_analysis(paths, trend_item_id, pinned=pinned, writer_provider=writer_provider)
    how = "with the downloaded video (rea-video)" if ref else "from metrics and caption only (video could not be downloaded)"
    return f"Analysed trend item #{trend_item_id} {how}; suggestions created: {len(made)}"
