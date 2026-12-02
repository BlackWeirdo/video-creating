"""APScheduler background service running on `role = 'server'` (Phase 07, 10, 12, 13, 14, 15, 16)."""
from __future__ import annotations

import asyncio
import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from videocreator.config import load_settings
from videocreator.maintenance import check_expiring_tokens, run_nightly_backup_and_cleanup
from videocreator.manual.tickets import expire_stale_tickets, scan_inbox_for_tickets
from videocreator.paths import AppPaths
from videocreator.posting.metrics import collect_due_metrics
from videocreator.posting.publish import publish_due_posts
from videocreator.posting.service import cleanup_staged_r2_objects
from videocreator.reports import daily_summary, weekly_summary
from videocreator.tg.notify import flush_deferred_notifications
from videocreator.tg.sender import send_text
from videocreator.timeutil import parse_dow_hhmm, parse_hhmm
from videocreator.trends.download import cleanup_expired_reference_videos, update_bundled_yt_dlp

logger = logging.getLogger("videocreator.scheduler")


class AppScheduler:
    """Manages periodic background tasks on `role='server'`."""

    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths
        self._scheduler: AsyncIOScheduler | None = None

    def start(self) -> None:
        settings = load_settings(self.paths.config_file)
        if settings.role != "server":
            return
        if self._scheduler is not None and self._scheduler.running:
            return

        tz = ZoneInfo(settings.schedule.timezone)
        self._scheduler = AsyncIOScheduler(timezone=tz)

        # 1. Every 60s: publish due posts (with 6h missed-slot protection)
        self._scheduler.add_job(
            self._tick_publish_due,
            "interval",
            seconds=60,
            id="publish_due_posts",
            replace_existing=True,
            max_instances=1,
        )

        # 2. Daily at 08:30 local: check expiring social tokens (< 7 days)
        self._scheduler.add_job(
            self._tick_token_check,
            "cron",
            hour=8,
            minute=30,
            id="check_expiring_tokens",
            replace_existing=True,
        )

        # 3. Nightly at 02:30 local: SQLite backup + disk retention cleanup + low disk alert
        self._scheduler.add_job(
            self._tick_nightly_backup,
            "cron",
            hour=2,
            minute=30,
            id="nightly_backup_and_cleanup",
            replace_existing=True,
        )

        # 4. Daily report at schedule.daily_report_at (default 21:30)
        rep_h, rep_m = parse_hhmm(settings.schedule.daily_report_at, (21, 30))
        self._scheduler.add_job(
            self._tick_daily_report,
            "cron",
            hour=rep_h,
            minute=rep_m,
            id="daily_report",
            replace_existing=True,
        )

        # 5. Weekly report at schedule.weekly_report_at (default "MON 09:00")
        wk_dow, wk_h, wk_m = parse_dow_hhmm(settings.schedule.weekly_report_at, ("mon", 9, 0))
        self._scheduler.add_job(
            self._tick_weekly_report,
            "cron",
            day_of_week=wk_dow,
            hour=wk_h,
            minute=wk_m,
            id="weekly_report",
            replace_existing=True,
        )

        # 6. Hourly: collect due 24h / 72h / 7d post metrics + R2 & ticket maintenance
        self._scheduler.add_job(
            self._tick_collect_metrics,
            "interval",
            hours=1,
            id="collect_due_metrics",
            replace_existing=True,
            max_instances=1,
        )

        # 7. Every 10 minutes: evaluate per-workspace Auto Trend Hunter intervals & quota guards
        self._scheduler.add_job(
            self._tick_trend_scan,
            "interval",
            minutes=10,
            id="daily_trend_scan",
            replace_existing=True,
            max_instances=1,
        )

        # 8. Every 120s: scan inbox/ for manual tickets & flush deferred quiet-hour notifications
        self._scheduler.add_job(
            self._tick_inbox_and_deferred,
            "interval",
            seconds=120,
            id="inbox_and_deferred",
            replace_existing=True,
            max_instances=1,
        )

        # 9. Every 15 minutes: execute due Channel Autopilot rules
        self._scheduler.add_job(
            self._tick_autopilot,
            "interval",
            minutes=15,
            id="autopilot_tick",
            replace_existing=True,
            max_instances=1,
        )

        # 10. Every N seconds (default 5s): non-blocking Muse Gateway multi-lane dispatcher
        self._scheduler.add_job(
            self._tick_muse_dispatcher,
            "interval",
            seconds=max(2, int(settings.muse_gateway.poll_interval_s)),
            id="muse_dispatcher_tick",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

        # 11. Every 10 minutes: advance Campaign Conductor content_items state machine
        self._scheduler.add_job(
            self._tick_conductor,
            "interval",
            minutes=10,
            id="conductor_tick",
            replace_existing=True,
            max_instances=1,
        )

        # 12. Daily campaign digest at schedule.campaign_digest_at (default 20:00)
        dig_h, dig_m = parse_hhmm(settings.schedule.campaign_digest_at, (20, 0))
        self._scheduler.add_job(
            self._tick_campaign_digest,
            "cron",
            hour=dig_h,
            minute=dig_m,
            id="campaign_digest",
            replace_existing=True,
        )

        # 13. Hourly: refresh static R2 link-in-bio pages for workspaces with tracked links
        self._scheduler.add_job(
            self._tick_bio_pages,
            "interval",
            hours=1,
            id="bio_pages_tick",
            replace_existing=True,
            max_instances=1,
        )

        self._scheduler.start()
        logger.info(
            "Started APScheduler (publish_due, token_check, nightly_backup, daily_report, weekly_report, collect_metrics, daily_trend_scan, inbox_and_deferred, autopilot_tick)"
        )

    async def _tick_publish_due(self) -> None:
        try:
            await asyncio.to_thread(publish_due_posts, self.paths)
        except Exception as exc:
            logger.error("Error in scheduled publish_due_posts tick: %s", exc)

    async def _tick_token_check(self) -> None:
        try:
            await asyncio.to_thread(check_expiring_tokens, self.paths)
        except Exception as exc:
            logger.error("Error in check_expiring_tokens tick: %s", exc)

    async def _tick_nightly_backup(self) -> None:
        try:
            await asyncio.to_thread(run_nightly_backup_and_cleanup, self.paths)
            await asyncio.to_thread(cleanup_staged_r2_objects, self.paths)
            await asyncio.to_thread(cleanup_expired_reference_videos, self.paths)
            await asyncio.to_thread(expire_stale_tickets, self.paths)
        except Exception as exc:
            logger.error("Error in nightly_backup_and_cleanup tick: %s", exc)

        try:
            yt_res = await asyncio.to_thread(update_bundled_yt_dlp)
            logger.info("Nightly bundled yt-dlp update: %s", yt_res)
        except Exception as exc:
            logger.error("Error in nightly update_bundled_yt_dlp: %s", exc)

        try:
            from datetime import datetime, timedelta

            from videocreator.ai.budget import app_timezone
            from videocreator.network.health import collect_channel_stats
            from videocreator.timeutil import local_day

            tz_name = app_timezone(self.paths.db_file)
            today_str = local_day(tz_name)
            yesterday_str = (
                datetime.strptime(today_str, "%Y-%m-%d").date() - timedelta(days=1)
            ).isoformat()
            await asyncio.to_thread(collect_channel_stats, self.paths, day=yesterday_str)
        except Exception as exc:
            logger.error("Error in nightly channel network stats: %s", exc)

        try:
            from videocreator.channels import evaluate_all_stage_transitions

            await asyncio.to_thread(evaluate_all_stage_transitions, self.paths)
        except Exception as exc:
            logger.error("Error in nightly evaluate_all_stage_transitions: %s", exc)

        try:
            from videocreator.trends.formats import decay_formats

            await asyncio.to_thread(decay_formats, self.paths.db_file)
        except Exception as exc:
            logger.error("Error in nightly decay_formats: %s", exc)

        try:
            from videocreator.learning.stats import refresh_format_stats

            await asyncio.to_thread(refresh_format_stats, self.paths.db_file)
        except Exception as exc:
            logger.error("Error in nightly refresh_format_stats: %s", exc)

        try:
            from videocreator.offer_scout import score_all_offer_candidates

            await asyncio.to_thread(score_all_offer_candidates, self.paths.db_file)
        except Exception as exc:
            logger.error("Error in nightly score_offer_candidates: %s", exc)

    async def _tick_daily_report(self) -> None:
        try:
            text = await asyncio.to_thread(daily_summary, self.paths)
            await asyncio.to_thread(send_text, self.paths, text, topic="reports")
        except Exception as exc:
            logger.error("Error in daily_report tick: %s", exc)

    async def _tick_weekly_report(self) -> None:
        try:
            text = await asyncio.to_thread(weekly_summary, self.paths)
            await asyncio.to_thread(send_text, self.paths, text, topic="reports")
        except Exception as exc:
            logger.error("Error in weekly_report tick: %s", exc)

    async def _tick_collect_metrics(self) -> None:
        try:
            await asyncio.to_thread(collect_due_metrics, self.paths)
            await asyncio.to_thread(cleanup_staged_r2_objects, self.paths)
            await asyncio.to_thread(expire_stale_tickets, self.paths)
        except Exception as exc:
            logger.error("Error in collect_due_metrics tick: %s", exc)

        try:
            from videocreator.network.health import send_network_alerts

            await asyncio.to_thread(send_network_alerts, self.paths)
        except Exception as exc:
            logger.error("Error in hourly network alerts: %s", exc)

        # WP-4.5 (D11-D12): fetch new comments and draft replies only — NEVER auto-send in any job.
        try:
            from videocreator.ai.base import BudgetExceeded
            from videocreator.db import query_all
            from videocreator.jobs import QuotaWaitRequested
            from videocreator.network.comments import (
                draft_comment_replies,
                fetch_new_comments,
            )

            fetcher = getattr(self, "comment_fetcher", None)
            writer = getattr(self, "comment_writer", None)
            await asyncio.to_thread(fetch_new_comments, self.paths, fetcher=fetcher)
            ws_rows = await asyncio.to_thread(
                query_all,
                self.paths.db_file,
                "SELECT DISTINCT workspace_id FROM comment_replies WHERE status = 'new' ORDER BY workspace_id ASC",
            )
            for ws_row in ws_rows:
                ws_id = int(ws_row["workspace_id"])
                try:
                    await asyncio.to_thread(
                        draft_comment_replies,
                        self.paths,
                        workspace_id=ws_id,
                        writer_provider=writer,
                    )
                except (QuotaWaitRequested, BudgetExceeded) as exc:
                    logger.info("Comment reply drafting paused due to AI quota/budget: %s", exc)
                    break
                except Exception as exc:
                    logger.error(
                        "Error drafting comment replies for workspace #%s: %s", ws_id, exc
                    )
        except Exception as exc:
            logger.error("Error in hourly comment fetch/draft tick: %s", exc)

    async def _tick_trend_scan(self) -> None:
        try:
            from videocreator.trends.auto_hunter import run_auto_trend_hunter_tick

            await asyncio.to_thread(
                run_auto_trend_hunter_tick, self.paths, trigger_kind="scheduled"
            )
        except Exception as exc:
            logger.error("Error in daily_trend_scan tick: %s", exc)

    async def run_startup_trend_catchup(self, delay_s: float = 3.0) -> None:
        """Runs one overdue catch-up evaluation shortly after the server opens."""
        try:
            if delay_s > 0:
                await asyncio.sleep(delay_s)
            try:
                yt_res = await asyncio.to_thread(update_bundled_yt_dlp)
                logger.info("Startup bundled yt-dlp update: %s", yt_res)
            except Exception as exc:
                logger.warning("Startup bundled yt-dlp update failed: %s", exc)
            from videocreator.trends.auto_hunter import run_auto_trend_hunter_tick

            await asyncio.to_thread(
                run_auto_trend_hunter_tick, self.paths, trigger_kind="startup_catchup"
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("Error in startup trend catch-up: %s", exc)

    async def _tick_inbox_and_deferred(self) -> None:
        try:
            await asyncio.to_thread(scan_inbox_for_tickets, self.paths)
            await asyncio.to_thread(flush_deferred_notifications, self.paths)
        except Exception as exc:
            logger.error("Error in inbox_and_deferred tick: %s", exc)

    async def _tick_autopilot(self) -> None:
        try:
            from videocreator.autopilot import run_autopilot_tick

            await asyncio.to_thread(run_autopilot_tick, self.paths)
        except Exception as exc:
            logger.error("Error in autopilot_tick: %s", exc)

    async def _tick_muse_dispatcher(self) -> None:
        try:
            from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick

            await asyncio.to_thread(run_muse_dispatcher_tick, self.paths)
        except Exception as exc:
            logger.error("Error in muse_dispatcher_tick: %s", exc)

    async def _tick_conductor(self) -> None:
        from videocreator.campaigns.conductor import ConductorBusy, run_conductor_tick

        try:
            await asyncio.to_thread(run_conductor_tick, self.paths)
        except ConductorBusy as exc:
            logger.info("Skipped scheduled conductor_tick: %s", exc)
        except Exception as exc:
            logger.error("Error in conductor_tick: %s", exc)

    async def _tick_campaign_digest(self) -> None:
        try:
            from videocreator.campaigns.digest import send_campaign_digest

            await asyncio.to_thread(send_campaign_digest, self.paths)
        except Exception as exc:
            logger.error("Error in campaign_digest tick: %s", exc)

    async def _tick_bio_pages(self) -> None:
        try:
            from videocreator.tracking.bio_page import refresh_all_bio_pages

            await asyncio.to_thread(refresh_all_bio_pages, self.paths)
        except Exception as exc:
            logger.error("Error in bio_pages_tick: %s", exc)

    def stop(self) -> None:
        if self._scheduler is not None and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("Stopped APScheduler")
        self._scheduler = None
