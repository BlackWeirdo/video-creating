"""Trend scanning service: iterates watch_items, fetches from adapters, scores, and upserts (Phase 12)."""
from __future__ import annotations
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from videocreator.db import get_write_conn, query_all
from videocreator.job_store import report_active_job_progress
from videocreator.logging_setup import redact_text
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.timeutil import UTC_ISO_FORMAT, parse_iso_utc, utc_now
from videocreator.trends.ad_library import MetaAdLibrarySource
from videocreator.trends.apify import APIFY_SOURCE_CLASSES, APIFY_TOKEN_KEY, ApifyTikTokSource
from videocreator.trends.base import TrendItem, TrendSource, WatchItem
from statistics import median
from videocreator.trends.facebook import FacebookSource
from videocreator.trends.ig_discovery import IGBusinessDiscoverySource
from videocreator.trends.ig_hashtag import IGHashtagSource
from videocreator.trends.rank import recent_velocity, score_trend_item
from videocreator.trends.timing import (
    expected_item_seconds,
    format_duration_vi,
    load_source_timings,
    record_source_timing,
)
from videocreator.trends.youtube import YouTubeTrendSource

logger = logging.getLogger("videocreator.trends.scan")

SOURCE_DISPLAY_LABELS: dict[str, str] = {
    "youtube": "YouTube Shorts",
    "tiktok": "TikTok",
    "facebook": "Facebook Reels",
    "ig_discovery": "IG Khám phá",
    "ig_hashtag": "IG Hashtag",
    "ad_library": "Quảng cáo Meta",
}


def build_trend_sources(
    paths: AppPaths,
    secrets_store: SecretsStore | None = None,
    *,
    include_all: bool = False,
) -> dict[str, TrendSource]:
    sec = secrets_store or SecretsStore(paths.secrets_file)
    sources: dict[str, TrendSource] = {
        "youtube": YouTubeTrendSource(paths, sec),
        "ig_discovery": IGBusinessDiscoverySource(paths, sec),
        "ad_library": MetaAdLibrarySource(paths, sec),
        "ig_hashtag": IGHashtagSource(paths, sec),
        "facebook": FacebookSource(paths, sec),
    }
    if include_all:
        sources["tiktok"] = ApifyTikTokSource(paths, sec)
    # With an Apify token, the same source names are served by Apify scrapers (owner decision
    # 2026-11-14); TikTok exists only there. Without it, the official adapters above stay.
    if sec.has(APIFY_TOKEN_KEY):
        for cls in APIFY_SOURCE_CLASSES:
            sources[cls.name] = cls(paths, sec)
    return sources


def upsert_trend_item_with_flag(
    db_file: Path,
    item: TrendItem,
    *,
    workspace_id: int | None = None,
    now_dt: datetime | None = None,
) -> tuple[int, bool]:
    """Computes `score` (with channel Outlier boost) for `item`, upserts into `trend_items`,
    and returns `(row_id, is_new)`."""
    base_utc = utc_now(now_dt)
    pub_utc = (
        item.published_at.astimezone(timezone.utc)
        if item.published_at.tzinfo is not None
        else item.published_at.replace(tzinfo=timezone.utc)
    )
    pub_iso = pub_utc.strftime(UTC_ISO_FORMAT)
    fetched_iso = base_utc.strftime(UTC_ISO_FORMAT)
    metrics_dict = dict(item.metrics or {})
    ws_id = int(workspace_id) if workspace_id is not None and int(workspace_id) > 0 else 1

    with get_write_conn(db_file) as conn:
        existing = conn.execute(
            "SELECT id, metrics_json, fetched_at FROM trend_items WHERE workspace_id = ? AND source = ? AND external_id = ?",
            (ws_id, item.source, item.external_id),
        ).fetchone()
        is_new = existing is None
        prev_metrics: dict[str, Any] = {}
        if existing and existing["metrics_json"]:
            try:
                parsed_prev = json.loads(str(existing["metrics_json"]))
                if isinstance(parsed_prev, dict):
                    prev_metrics = parsed_prev
            except Exception:
                prev_metrics = {}
        if prev_metrics.get("pinned") and "pinned" not in metrics_dict:
            metrics_dict["pinned"] = True

        rv: float | None = None
        if existing is not None and item.source != "ad_library":
            prev_fetched = parse_iso_utc(existing["fetched_at"])
            hours_delta = (
                (base_utc - prev_fetched).total_seconds() / 3600.0
                if prev_fetched is not None
                else 0.0
            )
            if hours_delta >= 1.0:
                rv = recent_velocity(prev_metrics, metrics_dict, hours_delta)
                if rv is not None:
                    metrics_dict["recent_velocity"] = rv
                    metrics_dict["velocity_window_h"] = round(hours_delta, 1)
            else:
                try:
                    if prev_metrics.get("recent_velocity") is not None:
                        rv = float(prev_metrics["recent_velocity"])
                        metrics_dict["recent_velocity"] = rv
                    if prev_metrics.get("velocity_window_h") is not None:
                        metrics_dict["velocity_window_h"] = float(
                            prev_metrics["velocity_window_h"]
                        )
                except (TypeError, ValueError):
                    rv = None

        author_median: float | None = None
        if item.source != "ad_library" and item.author.strip():
            peer_rows = conn.execute(
                """
                SELECT score, metrics_json FROM trend_items
                WHERE workspace_id = ? AND source = ? AND author = ? AND external_id != ? AND score > 0
                ORDER BY id DESC LIMIT 20
                """,
                (ws_id, item.source, item.author.strip(), item.external_id),
            ).fetchall()
            if len(peer_rows) >= 2:
                base_velocities: list[float] = []
                for pr in peer_rows:
                    pscore = float(pr["score"] or 0.0)
                    pmult = 1.0
                    try:
                        pm = json.loads(str(pr["metrics_json"] or "{}"))
                        if isinstance(pm, dict) and float(pm.get("outlier_mult") or 1.0) > 0:
                            pmult = float(pm.get("outlier_mult") or 1.0)
                    except Exception:
                        pmult = 1.0
                    base_velocities.append(pscore / max(1.0, pmult))
                author_median = float(median(base_velocities))

        base_score = score_trend_item(
            item, now_dt=base_utc, author_median_velocity=None, recent_velocity=rv
        )
        score = (
            score_trend_item(
                item,
                now_dt=base_utc,
                author_median_velocity=author_median,
                recent_velocity=rv,
            )
            if author_median is not None
            else base_score
        )
        raw_no_boost = score_trend_item(
            TrendItem(
                source=item.source,
                external_id=item.external_id,
                url=item.url,
                author=item.author,
                caption=item.caption,
                published_at=item.published_at,
                metrics={k: v for k, v in metrics_dict.items() if k != "author_followers"},
                video_url=item.video_url,
            ),
            now_dt=base_utc,
            recent_velocity=rv,
        )
        if (
            item.source != "ad_library"
            and not bool(metrics_dict.get("is_ad"))
            and raw_no_boost > 0
            and score > raw_no_boost * 1.02
        ):
            metrics_dict["outlier_mult"] = round(score / raw_no_boost, 2)

        metrics_str = json.dumps(metrics_dict, ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO trend_items (
                workspace_id, source, external_id, url, author, caption,
                published_at, metrics_json, score, fetched_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id, source, external_id) DO UPDATE SET
                url = excluded.url,
                author = excluded.author,
                caption = excluded.caption,
                metrics_json = excluded.metrics_json,
                score = excluded.score,
                fetched_at = excluded.fetched_at
            """,
            (
                ws_id,
                item.source,
                item.external_id,
                item.url,
                item.author,
                item.caption,
                pub_iso,
                metrics_str,
                score,
                fetched_iso,
            ),
        )
        row = conn.execute(
            "SELECT id FROM trend_items WHERE workspace_id = ? AND source = ? AND external_id = ?",
            (ws_id, item.source, item.external_id),
        ).fetchone()
        return (int(row["id"]) if row else 0), is_new


def upsert_trend_item(
    db_file: Path,
    item: TrendItem,
    *,
    workspace_id: int | None = None,
    now_dt: datetime | None = None,
) -> int:
    """Computes `score` (with channel Outlier boost) for `item` and upserts into `trend_items`."""
    row_id, _is_new = upsert_trend_item_with_flag(
        db_file, item, workspace_id=workspace_id, now_dt=now_dt
    )
    return row_id


def _store_fetched_items_detailed(
    paths: AppPaths,
    items: list[TrendItem],
    now_dt: datetime | None,
    *,
    workspace_id: int | None = None,
) -> tuple[list[int], list[int]]:
    """Upserts fetched items; returns `(upserted_ids, new_item_ids)`."""
    upserted_ids: list[int] = []
    new_ids: list[int] = []
    for item in items:
        if item.source == "ad_library" and score_trend_item(item, now_dt=now_dt) <= 0.0:
            continue
        tid, is_new = upsert_trend_item_with_flag(
            paths.db_file, item, workspace_id=workspace_id, now_dt=now_dt
        )
        if tid > 0:
            upserted_ids.append(tid)
            if is_new:
                new_ids.append(tid)
    return upserted_ids, new_ids


def _store_fetched_items(
    paths: AppPaths,
    items: list[TrendItem],
    now_dt: datetime | None,
    *,
    workspace_id: int | None = None,
) -> int:
    """Upserts fetched items; an Ad Library item that scores zero is not kept. Returns how many were stored."""
    upserted_ids, _new_ids = _store_fetched_items_detailed(
        paths, items, now_dt, workspace_id=workspace_id
    )
    return len(upserted_ids)


def _is_rate_limit_error(error_text: str) -> bool:
    """Rate limits (429 / 613) or quota exhaustion stop that source for the rest of the scan."""
    lower = error_text.lower()
    return "429" in error_text or "613" in error_text or "quota" in lower or "giới hạn" in lower


def scan_all(
    paths: AppPaths,
    *,
    workspace_id: int | None = None,
    source_overrides: dict[str, TrendSource] | None = None,
    now_dt: datetime | None = None,
    auto_mode: bool = False,
    quota_reserve_pct: int = 20,
) -> dict[str, Any]:
    """Scans enabled `watch_items` (optionally scoped to one workspace). Errors never block other sources (`FR-TRD-03`)."""
    sec = SecretsStore(paths.secrets_file)
    sources = source_overrides or build_trend_sources(paths, sec)
    if workspace_id is not None and int(workspace_id) > 0:
        watch_rows = query_all(
            paths.db_file,
            "SELECT * FROM watch_items WHERE enabled = 1 AND workspace_id = ? ORDER BY id ASC",
            (int(workspace_id),),
        )
    else:
        watch_rows = query_all(
            paths.db_file,
            "SELECT * FROM watch_items WHERE enabled = 1 ORDER BY id ASC",
        )

    upserted_count = 0
    new_items_count = 0
    upserted_ids_all: list[int] = []
    new_ids_all: list[int] = []
    errors_by_source: dict[str, str] = {}
    stopped_sources: set[str] = set()
    scanned_items = 0
    skipped_items = 0
    total_rows = len(watch_rows)
    timings = load_source_timings(paths.db_file)

    if total_rows == 0:
        report_active_job_progress(0.8, "Không có mục theo dõi nào được bật.", db_file=paths.db_file)

    for idx, wr in enumerate(watch_rows):
        src_name = str(wr["source"])
        if src_name in stopped_sources:
            skipped_items += 1
            continue

        adapter = sources.get(src_name)
        if adapter is None:
            errors_by_source[src_name] = f"Nguồn '{src_name}' không tồn tại"
            stopped_sources.add(src_name)
            skipped_items += 1
            continue

        ok, reason = adapter.status()
        if not ok:
            errors_by_source[src_name] = reason or "chưa bật"
            stopped_sources.add(src_name)
            skipped_items += 1
            continue

        if auto_mode and int(quota_reserve_pct) > 0:
            from videocreator.trends.auto_hunter import (
                evaluate_auto_quota_guard,
                is_source_auto_quota_guarded,
            )

            guard = evaluate_auto_quota_guard(
                paths,
                sec,
                quota_reserve_pct=int(quota_reserve_pct),
                check_apify_live=False,
                now_dt=now_dt,
            )
            guarded, guard_reason = is_source_auto_quota_guarded(src_name, adapter, guard)
            if guarded:
                errors_by_source[src_name] = guard_reason or "tạm dừng bảo vệ quota dự phòng"
                stopped_sources.add(src_name)
                skipped_items += 1
                continue

        remaining_s = sum(
            expected_item_seconds(str(rem["source"]), timings)
            for rem in watch_rows[idx:]
            if str(rem["source"]) not in stopped_sources
        )
        src_label = SOURCE_DISPLAY_LABELS.get(src_name, src_name)
        val_preview = str(wr["value"])[:36]
        pct = 0.08 + 0.72 * (idx / max(1, total_rows))
        eta_note = f" (còn ~{format_duration_vi(remaining_s)})" if remaining_s >= 2 else ""
        report_active_job_progress(
            pct,
            f"Đang quét {idx + 1}/{total_rows}: {src_label} — {val_preview}{eta_note}",
            db_file=paths.db_file,
        )

        watch = WatchItem(
            id=int(wr["id"]),
            source=src_name,
            kind=str(wr["kind"]),
            value=str(wr["value"]),
            enabled=bool(wr["enabled"]),
        )
        row_ws_id = int(wr.get("workspace_id") or workspace_id or 1)
        t0 = time.monotonic()
        try:
            fetched = adapter.fetch(watch)
            elapsed = time.monotonic() - t0
            if source_overrides is None or elapsed >= 0.05:
                avg_now = record_source_timing(paths.db_file, src_name, elapsed)
                timings[src_name] = {"avg_s": avg_now, "samples": timings.get(src_name, {}).get("samples", 0) + 1}
            u_ids, n_ids = _store_fetched_items_detailed(paths, fetched, now_dt, workspace_id=row_ws_id)
            upserted_count += len(u_ids)
            new_items_count += len(n_ids)
            upserted_ids_all.extend(u_ids)
            new_ids_all.extend(n_ids)
            scanned_items += 1
        except Exception as exc:
            err_str = redact_text(str(exc))
            logger.warning("Trend scan error on %s (%s): %s", src_name, watch.value, err_str)
            errors_by_source[src_name] = err_str
            skipped_items += 1
            if _is_rate_limit_error(err_str):
                stopped_sources.add(src_name)

    return {
        "upserted": upserted_count,
        "new_items": new_items_count,
        "upserted_ids": list(dict.fromkeys(upserted_ids_all)),
        "new_item_ids": list(dict.fromkeys(new_ids_all)),
        "errors": errors_by_source,
        "scanned_items": scanned_items,
        "skipped_items": skipped_items,
    }
