"""Transparent within-source trend scoring functions (`FR-TRD-04`, Phase 12)."""
from __future__ import annotations
import math
from datetime import datetime, timezone
from typing import Any

from videocreator.timeutil import utc_now
from videocreator.trends.base import TrendItem

ADS_SCORE_FACTOR = 0.5


def engagement_counts(metrics: dict[str, Any] | None) -> dict[str, float]:
    """Extracts normalized engagement counters (`likes`, `comments`, `shares`, `saves`, `views`)
    from heterogeneous source metric dicts."""
    m = metrics or {}
    return {
        "likes": float(m.get("likes") or m.get("like_count") or 0.0),
        "comments": float(m.get("comments") or m.get("comment_count") or 0.0),
        "shares": float(m.get("shares") or m.get("share_count") or 0.0),
        "saves": float(m.get("saves") or m.get("collect_count") or m.get("save_count") or 0.0),
        "views": float(m.get("views") or m.get("view_count") or 0.0),
    }


def recent_velocity(
    prev: dict[str, Any] | None,
    cur: dict[str, Any] | None,
    hours: float,
) -> float | None:
    """Computes recent growth velocity per hour over `hours` (`>= 1.0`), clamping negative
    metric deltas to zero. Returns `None` when `hours < 1.0`."""
    if hours < 1.0:
        return None
    p = engagement_counts(prev)
    c = engagement_counts(cur)
    d_likes = max(0.0, c["likes"] - p["likes"])
    d_comments = max(0.0, c["comments"] - p["comments"])
    d_shares = max(0.0, c["shares"] - p["shares"])
    d_saves = max(0.0, c["saves"] - p["saves"])
    d_views = max(0.0, c["views"] - p["views"])
    vel = (d_likes + 2.0 * d_comments + 4.0 * d_shares + 3.0 * d_saves + d_views / 100.0) / float(
        hours
    )
    return round(vel, 4)


def compute_outlier_multiplier(
    raw_velocity: float,
    *,
    views: float = 0.0,
    author_followers: float = 0.0,
    author_median_velocity: float | None = None,
) -> float:
    """Computes an outlier breakout multiplier (`1.0 .. 3.0`) when a video outperforms its channel's
    historical median velocity or achieves high view-to-follower breakout."""
    if raw_velocity <= 0.0:
        return 1.0

    history_mult = 1.0
    if author_median_velocity is not None and author_median_velocity > 0.0:
        ratio = raw_velocity / author_median_velocity
        if ratio > 1.5:
            history_mult = min(3.0, 1.0 + math.log2(ratio) * 0.5)

    follower_mult = 1.0
    if author_followers >= 200.0 and views > 0.0:
        vf_ratio = views / author_followers
        if vf_ratio >= 2.0:
            follower_mult = min(2.5, 1.0 + math.log10(vf_ratio) * 0.6)

    return round(min(3.0, max(history_mult, follower_mult)), 3)


def score_trend_item(
    item: TrendItem,
    now_dt: datetime | None = None,
    *,
    author_median_velocity: float | None = None,
    recent_velocity: float | None = None,
) -> float:
    """Computes within-source score for `item`.

    - Social (`youtube`, `tiktok`, `facebook`, `ig_discovery`, `ig_hashtag`):
      `velocity * outlier_mult * (ADS_SCORE_FACTOR if is_ad else 1.0)`, where `velocity`
      is `recent_velocity` when available or lifetime velocity
      `(likes + 2 * comments + 4 * shares + 3 * saves + views / 100) / max(hours_age, 24)`.
      Paid ads (`metrics.is_ad == True`) skip the outlier multiplier (`outlier_mult = 1.0`).
    - Ads (`ad_library`):
      `days_running * (1.5 if is_active else 1.0) + log10(max(eu_reach, 1))`
      (returns 0.0 if `days_running < 30`)
    """
    base_utc = utc_now(now_dt)
    pub_utc = (
        item.published_at.astimezone(timezone.utc)
        if item.published_at.tzinfo is not None
        else item.published_at.replace(tzinfo=timezone.utc)
    )
    metrics = item.metrics or {}

    if item.source == "ad_library":
        days_running = float(
            metrics.get("days_running")
            or max(0.0, (base_utc - pub_utc).total_seconds() / 86400.0)
        )
        if days_running < 30.0:
            return 0.0
        is_active = bool(metrics.get("is_active", True))
        eu_reach = max(1, int(metrics.get("eu_reach") or metrics.get("eu_total_reach") or 1))
        mult = 1.5 if is_active else 1.0
        return round(days_running * mult + math.log10(eu_reach), 4)

    counts = engagement_counts(metrics)
    likes = counts["likes"]
    comments = counts["comments"]
    shares = counts["shares"]
    saves = counts["saves"]
    views = counts["views"]
    followers = float(metrics.get("author_followers") or 0.0)

    hours_age = max(24.0, (base_utc - pub_utc).total_seconds() / 3600.0)
    lifetime_velocity = (
        likes + 2.0 * comments + 4.0 * shares + 3.0 * saves + views / 100.0
    ) / hours_age
    raw_velocity = (
        max(0.0, float(recent_velocity)) if recent_velocity is not None else lifetime_velocity
    )

    if bool(metrics.get("is_ad")):
        return round(raw_velocity * ADS_SCORE_FACTOR, 4)

    outlier_mult = compute_outlier_multiplier(
        raw_velocity,
        views=views,
        author_followers=followers,
        author_median_velocity=author_median_velocity,
    )
    return round(raw_velocity * outlier_mult, 4)
