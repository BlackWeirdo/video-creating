"""Reference video downloader (`yt-dlp` subprocess, top-N/day limit, 7-day auto-cleanup, `BR-REF-01..03`, Phase 13)."""
from __future__ import annotations
import ipaddress
import logging
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from videocreator.config import load_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.localday import local_day_window_utc
from videocreator.logging_setup import redact_text
from videocreator.paths import AppPaths, REPO_ROOT, find_ffmpeg_binary, find_yt_dlp_command
from videocreator.pipeline.ffmpeg import no_window_creationflags
from videocreator.pipeline.probe import ProbeError, probe_video
from videocreator.timeutil import UTC_ISO_FORMAT, utc_now

logger = logging.getLogger("videocreator.trends.download")


def _is_safe_public_http_url(url: str) -> bool:
    raw = (url or "").strip()
    if not raw or raw.startswith("-"):
        return False
    parsed = urlsplit(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


# `find_yt_dlp_command` is consolidated in `videocreator.paths` and re-exported here.


def _default_yt_dlp_download(url: str, dest_path: Path) -> bool:
    if not _is_safe_public_http_url(url):
        logger.warning("Rejected unsafe reference video URL: %s", url)
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        *find_yt_dlp_command(),
        # A user-level yt-dlp.conf (e.g. --cookies-from-browser) must never apply (BR-REF-04).
        "--ignore-config",
        "--no-playlist",
        "--no-warnings",
        "--max-filesize",
        "80M",
        # Video WITH audio (the analysis reads music and pacing), H.264 up to 1080p preferred, merged to MP4.
        # A bare "mp4" selector returned a video-only AV1 stream when run for real.
        "-f",
        "bv*[height<=1080]+ba/b[height<=1080]/b",
        "-S",
        "vcodec:h264,res:1080,acodec:m4a",
        "--merge-output-format",
        "mp4",
        "--ffmpeg-location",
        str(Path(find_ffmpeg_binary("ffmpeg")).parent),
        "-o",
        str(dest_path),
        "--",
        url.strip(),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
            check=False,
            creationflags=no_window_creationflags(),
        )
        ok = proc.returncode == 0 and dest_path.exists() and dest_path.stat().st_size > 0
        if not ok:
            combined = "\n".join(
                part for part in (proc.stderr or "", proc.stdout or "") if part
            ).strip()
            tail = redact_text(combined)[-400:] if combined else "(no output)"
            logger.warning(
                "yt-dlp download failed for %s (rc=%d, file_exists=%s): %s",
                redact_text(url),
                proc.returncode,
                dest_path.exists(),
                tail,
            )
        return ok
    except Exception as exc:
        logger.warning("yt-dlp failed for %s: %s", redact_text(url), redact_text(str(exc)))
        return False


def update_bundled_yt_dlp() -> str:
    """Update the bundled `runtime/yt-dlp` binary in-place; skips env/venv/PATH overrides."""
    try:
        cmd = find_yt_dlp_command()
        exe_name = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
        bundled = REPO_ROOT / "runtime" / "yt-dlp" / exe_name
        if len(cmd) != 1 or Path(os.path.abspath(cmd[0])) != Path(os.path.abspath(bundled)):
            return "skipped"
        if not bundled.is_file():
            return "skipped"
        proc = subprocess.run(
            [str(bundled), "-U"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
            creationflags=no_window_creationflags(),
        )
        combined = "\n".join(
            part.strip() for part in (proc.stdout or "", proc.stderr or "") if part and part.strip()
        )
        lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
        if proc.returncode != 0:
            tail = redact_text(lines[-1]) if lines else f"rc={proc.returncode}"
            return f"error: {tail}"
        return redact_text(lines[-1]) if lines else "ok"
    except Exception as exc:
        return f"error: {redact_text(str(exc))}"


def count_today_reference_downloads(
    db_file: Path, now_dt: datetime | None = None
) -> int:
    day_start, _ = local_day_window_utc(db_file, now_dt)
    row = query_one(
        db_file,
        "SELECT COUNT(*) AS c FROM reference_videos WHERE downloaded_at >= ?",
        (day_start,),
    )
    return int(row["c"]) if row else 0


def get_live_reference_video_rel(db_file: Path, trend_item_id: int) -> str | None:
    """Relative path (under media_dir) of the trend's downloaded reference clip, or None if missing/cleaned up."""
    row = query_one(
        db_file,
        "SELECT path FROM reference_videos WHERE trend_item_id = ? AND deleted_at IS NULL",
        (int(trend_item_id),),
    )
    rel = str((row or {}).get("path") or "").strip()
    return rel or None


def fetch_reference_video_detailed(
    paths: AppPaths,
    trend_item_id: int,
    *,
    downloader_fn: Callable[[str, Path], bool] | None = None,
    now_dt: datetime | None = None,
    ignore_daily_cap: bool = False,
) -> tuple[Path | None, str]:
    """Downloads a top trend video into `media/reference/` and returns `(path, reason)`.

    Reasons: `ok`, `missing`, `unsafe_url`, `daily_cap`, `download_failed`, `no_video_stream`.
    `ignore_daily_cap` is for videos the owner pasted by hand: they have their own daily cap
    (`trends/links.py`) and must not lose their file to the scan's top-N downloads.
    """
    item_row = query_one(
        paths.db_file,
        "SELECT id, url FROM trend_items WHERE id = ?",
        (trend_item_id,),
    )
    if item_row is None:
        return None, "missing"
    raw_url = str(item_row.get("url") or "")
    if not _is_safe_public_http_url(raw_url):
        logger.warning("Rejected unsafe trend URL on item #%d: %s", trend_item_id, raw_url)
        return None, "unsafe_url"

    existing = query_one(
        paths.db_file,
        "SELECT path, deleted_at FROM reference_videos WHERE trend_item_id = ?",
        (trend_item_id,),
    )
    if existing and existing.get("path") and not existing.get("deleted_at"):
        p = paths.media_dir / str(existing["path"])
        if p.exists():
            return p, "ok"

    cfg = load_settings(paths.config_file)
    base_utc = utc_now(now_dt)
    if not ignore_daily_cap and count_today_reference_downloads(paths.db_file, now_dt=base_utc) >= max(1, cfg.trends.download_top_n):
        logger.info("Reached daily reference video download cap (%d/day)", cfg.trends.download_top_n)
        return None, "daily_cap"

    paths.reference_dir.mkdir(parents=True, exist_ok=True)
    rel_path = f"reference/ref_{trend_item_id}.mp4"
    dest_file = paths.media_dir / rel_path

    dl = downloader_fn or _default_yt_dlp_download
    ok = dl(str(item_row["url"]), dest_file)
    if not ok or not dest_file.exists():
        return None, "download_failed"

    try:
        probe_video(dest_file)
    except ProbeError as exc:
        logger.warning(
            "Rejected reference download for trend #%d without valid video stream (%s)",
            trend_item_id,
            redact_text(str(exc)),
        )
        dest_file.unlink(missing_ok=True)
        return None, "no_video_stream"

    dl_iso = base_utc.strftime(UTC_ISO_FORMAT)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO reference_videos (trend_item_id, path, downloaded_at, deleted_at)
            VALUES (?, ?, ?, NULL)
            ON CONFLICT(trend_item_id) DO UPDATE SET
                path = excluded.path,
                downloaded_at = excluded.downloaded_at,
                deleted_at = NULL
            """,
            (trend_item_id, rel_path, dl_iso),
        )
    return dest_file, "ok"


def fetch_reference_video(
    paths: AppPaths,
    trend_item_id: int,
    *,
    downloader_fn: Callable[[str, Path], bool] | None = None,
    now_dt: datetime | None = None,
    ignore_daily_cap: bool = False,
) -> Path | None:
    """Downloads a top trend video into `media/reference/` (never into `shots` or `footage`, `BR-REF-01..03`)."""
    path, _reason = fetch_reference_video_detailed(
        paths,
        trend_item_id,
        downloader_fn=downloader_fn,
        now_dt=now_dt,
        ignore_daily_cap=ignore_daily_cap,
    )
    return path


def cleanup_expired_reference_videos(
    paths: AppPaths,
    now_dt: datetime | None = None,
) -> int:
    """Deletes reference `.mp4` files older than `trends.reference_keep_days` (default 7 days), while keeping `rea_dir` (`BR-REF-02`)."""
    cfg = load_settings(paths.config_file)
    keep_days = max(1, int(cfg.trends.reference_keep_days))
    base_utc = utc_now(now_dt)
    cutoff_iso = (base_utc - timedelta(days=keep_days)).strftime(UTC_ISO_FORMAT)
    now_iso = base_utc.strftime(UTC_ISO_FORMAT)

    rows = query_all(
        paths.db_file,
        """
        SELECT id, path, rea_dir
        FROM reference_videos
        WHERE deleted_at IS NULL AND downloaded_at < ?
        """,
        (cutoff_iso,),
    )
    cleaned = 0
    for r in rows:
        rel = str(r.get("path") or "")
        if rel and rel.startswith("reference"):
            mp4_file = paths.media_dir / rel
            if mp4_file.exists():
                mp4_file.unlink(missing_ok=True)
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE reference_videos SET deleted_at = ? WHERE id = ?",
                (now_iso, int(r["id"])),
            )
        cleaned += 1

    return cleaned
