"""Publishes due posts: claim, R2 staging, platform adapters, retry backoff and Telegram alerts (Phase 07)."""
from __future__ import annotations
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one, record_audit
from videocreator.paths import AppPaths
from videocreator.posting.base import PermanentPostError, Poster, TransientPostError
from videocreator.posting.captions import build_publish_caption
from videocreator.posting.facebook import FINISH_SENT_MARK, FacebookPagePoster
from videocreator.posting.instagram import InstagramReelsPoster
from videocreator.posting.oauth_refresh import refresh_token_if_needed
from videocreator.posting.publish_outcomes import (
    fail_post,
    handle_permanent_failure,
    handle_transient_failure,
    mark_missed,
    notify_published,
)
from videocreator.posting.service import is_posting_paused, utc_now_iso
from videocreator.posting.storage_r2 import upload_to_r2
from videocreator.posting.threads import ThreadsPoster
from videocreator.posting.tiktok import TikTokPoster
from videocreator.posting.youtube import YouTubePoster
from videocreator.secrets_store import SecretsStore
from videocreator.state_posts import transition_post
from videocreator.timeutil import parse_iso_utc, utc_now
from videocreator.tracking.bio_page import BioUploader, publish_bio_page
from videocreator.tracking.links import ensure_tracked_link, video_offer_id
from videocreator.tracking.precheck import check_offer_before_publish

logger = logging.getLogger("videocreator.posting.publish")

MISSED_THRESHOLD_HOURS = 6
# Platforms that fetch the video from a public URL (R2); Facebook and TikTok receive the file itself.
PUBLIC_URL_PLATFORMS = frozenset({"instagram", "threads"})

R2Uploader = Callable[[Path], tuple[str, str]]
OfferChecker = Callable[[AppPaths, int], dict[str, Any]]


def build_default_posters(
    paths: AppPaths, secrets_store: SecretsStore | None = None
) -> dict[str, Poster]:
    sec = secrets_store or SecretsStore(paths.secrets_file)
    return {
        "facebook": FacebookPagePoster(paths, sec),
        "instagram": InstagramReelsPoster(paths, sec),
        "threads": ThreadsPoster(paths, sec),
        "tiktok": TikTokPoster(paths, sec),
        "youtube": YouTubePoster(paths, sec),
    }


def _query_due_posts(db_file: Path, now_iso: str) -> list[dict[str, Any]]:
    return query_all(
        db_file,
        """
        SELECT p.*, a.platform, a.external_id, a.name AS account_name,
               a.secret_key, a.token_expires_at, a.enabled
        FROM posts p
        JOIN accounts a ON p.account_id = a.id
        WHERE p.status = 'scheduled'
          AND a.enabled = 1
          AND p.scheduled_at <= ?
          AND (p.next_attempt_at IS NULL OR p.next_attempt_at <= ?)
        ORDER BY p.scheduled_at ASC, p.id ASC
        """,
        (now_iso, now_iso),
    )


def _is_overdue(post_row: dict[str, Any], now_utc: datetime) -> bool:
    scheduled_dt = parse_iso_utc(str(post_row.get("scheduled_at") or ""))
    return scheduled_dt is not None and (now_utc - scheduled_dt) > timedelta(hours=MISSED_THRESHOLD_HOURS)


def _staged_video_url(
    paths: AppPaths,
    video_row: dict[str, Any],
    video_path: Path,
    staged_urls: dict[int, str],
    r2_uploader: R2Uploader | None,
) -> str:
    """`FR-PST-05`: one R2 upload per video, reused by every account and every retry."""
    video_id = int(video_row["id"])
    if video_id in staged_urls:
        return staged_urls[video_id]
    if video_row.get("r2_url"):
        staged_urls[video_id] = str(video_row["r2_url"])
        return staged_urls[video_id]
    obj_key, pub_url = r2_uploader(video_path) if r2_uploader is not None else upload_to_r2(paths, video_path)
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE videos SET r2_key = ?, r2_url = ? WHERE id = ?", (obj_key, pub_url, video_id))
    staged_urls[video_id] = pub_url
    return pub_url


def _publish_one_post(
    paths: AppPaths,
    post_row: dict[str, Any],
    *,
    posters: dict[str, Poster],
    staged_urls: dict[int, str],
    refreshed_account_ids: set[int],
    r2_uploader: R2Uploader | None,
    offer_checker: OfferChecker | None,
    bio_uploader: BioUploader | None,
    now_utc: datetime,
) -> bool:
    """Handles one due post. Returns False only when another worker already took it."""
    post_id = int(post_row["id"])
    video_id = int(post_row["video_id"])
    platform = str(post_row["platform"])

    # A reel whose finish was already sent may be live, so it is checked and finished, never marked
    # missed. Everything else that is overdue is missed (FR-PST-09); a retry then reuses its container.
    finish_sent = str(post_row.get("remote_container_id") or "").endswith(f"#{FINISH_SENT_MARK}")
    if _is_overdue(post_row, now_utc) and not finish_sent:
        return mark_missed(paths, post_row)

    # Atomically claim the post by transitioning scheduled -> publishing
    if not transition_post(paths.db_file, post_id, "publishing", expected_from="scheduled"):
        return False

    video_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if video_row is None or not video_row.get("output_path"):
        fail_post(paths.db_file, post_id, "Missing rendered output video")
        return True
    poster = posters.get(platform)
    if poster is None:
        fail_post(paths.db_file, post_id, f"No poster adapter registered for platform '{platform}'")
        return True

    video_path = paths.media_dir / str(video_row["output_path"])
    try:
        acc_id = int(post_row.get("account_id") or 0)
        if acc_id not in refreshed_account_ids:
            refreshed_account_ids.add(acc_id)
            try:
                refresh_token_if_needed(paths, post_row, now_dt=now_utc)
            except Exception as ref_exc:
                logger.warning("Token refresh check failed for account %s: %s", post_row.get("account_id"), ref_exc)

        has_remote_container = bool(str(post_row.get("remote_container_id") or "").strip())
        offer_id = video_offer_id(paths.db_file, video_id) if not has_remote_container else None
        if offer_id is not None:
            effective_checker = offer_checker or (
                lambda p, oid: check_offer_before_publish(p, oid, now_dt=now_utc)
            )
            check_res = effective_checker(paths, offer_id)
            chk_status = str(check_res.get("status") or "ok")
            chk_reason = str(check_res.get("reason") or "").strip()
            if chk_status == "blocked":
                if bool(check_res.get("dead_link")):
                    with get_conn(paths.db_file) as conn:
                        conn.execute(
                            "UPDATE offers SET status = 'paused' WHERE id = ?",
                            (offer_id,),
                        )
                        record_audit(
                            conn,
                            actor="publish_precheck",
                            action="offer.auto_paused",
                            object_type="offer",
                            object_id=offer_id,
                            detail=chk_reason or "dead_link",
                        )
                err_text = (
                    chk_reason
                    if chk_reason.startswith("Offer thay đổi:")
                    else f"Offer thay đổi: {chk_reason or 'không đạt kiểm tra trước khi đăng'}"
                )
                raise PermanentPostError(err_text)
            if chk_status == "unverified":
                logger.warning(
                    "Offer #%s unverified before publishing post #%s: %s",
                    offer_id,
                    post_id,
                    chk_reason,
                )

        tracked_link = ensure_tracked_link(paths, post_row, video_row)
        ws_id = int(video_row.get("workspace_id") or 1)
        cp_row = query_one(
            paths.db_file,
            "SELECT bio_url FROM channel_profiles WHERE workspace_id = ?",
            (ws_id,),
        )
        bio_url = str(cp_row.get("bio_url") or "") if cp_row is not None else ""
        caption = build_publish_caption(
            paths,
            video_row,
            platform,
            tracked_link=tracked_link,
            bio_url=bio_url,
        )

        if platform in PUBLIC_URL_PLATFORMS:
            _staged_video_url(paths, video_row, video_path, staged_urls, r2_uploader)
        video_url = staged_urls.get(video_id, "")
        result = poster.publish(
            account=post_row,
            video_url=video_url,
            video_path=video_path,
            caption=caption,
            post=post_row,
        )
        transition_post(
            paths.db_file,
            post_id,
            result.status,
            expected_from="publishing",
            external_post_id=result.external_post_id,
            permalink=result.permalink,
            error=None,
            posted_at=utc_now_iso(now_utc) if result.status == "posted" else None,
        )
        if result.status == "posted" and tracked_link is not None:
            clickable_set = {
                str(p).strip().lower()
                for p in load_settings(paths.config_file).tracking.clickable_link_platforms
                if str(p).strip()
            }
            if platform.strip().lower() not in clickable_set:
                try:
                    publish_bio_page(
                        paths,
                        ws_id,
                        uploader=bio_uploader,
                        force=False,
                        now_dt=now_utc,
                    )
                except Exception as bio_exc:
                    logger.warning(
                        "Bio page update skipped after post #%s on %s: %s",
                        post_id,
                        platform,
                        bio_exc,
                    )
        notify_published(paths, post_row, result)
    except TransientPostError as exc:
        handle_transient_failure(paths, post_row, exc, now_utc)
    except Exception as exc:
        handle_permanent_failure(paths, post_row, exc)
    return True


def publish_due_posts(
    paths: AppPaths,
    *,
    poster_overrides: dict[str, Poster] | None = None,
    r2_uploader: R2Uploader | None = None,
    offer_checker: OfferChecker | None = None,
    bio_uploader: BioUploader | None = None,
    now_dt: datetime | None = None,
) -> int:
    """Publishes all due `scheduled` posts (`scheduled_at <= now` and `next_attempt_at <= now`)."""
    if is_posting_paused(paths.db_file):
        return 0

    now_utc = utc_now(now_dt)
    due_rows = _query_due_posts(paths.db_file, utc_now_iso(now_utc))
    if not due_rows:
        return 0

    posters = poster_overrides or build_default_posters(paths)
    staged_urls: dict[int, str] = {}
    refreshed_account_ids: set[int] = set()
    processed_count = 0
    for post_row in due_rows:
        if _publish_one_post(
            paths,
            post_row,
            posters=posters,
            staged_urls=staged_urls,
            refreshed_account_ids=refreshed_account_ids,
            r2_uploader=r2_uploader,
            offer_checker=offer_checker,
            bio_uploader=bio_uploader,
            now_utc=now_utc,
        ):
            processed_count += 1
    return processed_count
