"""App-configured local-day helpers (`schedule.timezone` midnight bounds and `YYYY-MM-DD` day key)."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from videocreator.config import ScheduleConfig, load_settings
from videocreator.paths import AppPaths
from videocreator.timeutil import UTC_ISO_FORMAT, local_day, utc_now, zone_or_default


def app_timezone(db_file: Path) -> str:
    """`schedule.timezone` of the data directory that holds `db_file` (default when no config yet)."""
    config_file = AppPaths(db_file.parent).config_file
    if config_file.exists():
        return load_settings(config_file).schedule.timezone
    return ScheduleConfig().timezone


def budget_day(db_file: Path, now_dt: datetime | None = None) -> str:
    """The budget day (`YYYY-MM-DD`): it rolls over at local midnight, not at 00:00 UTC."""
    return local_day(app_timezone(db_file), now_dt)


def local_day_window_utc(db_file: Path, now_dt: datetime | None = None) -> tuple[str, str]:
    """UTC bounds `[start, next_start)` of today in the app timezone, comparable with stored `*_at` columns."""
    tz = zone_or_default(app_timezone(db_file))
    local_date = utc_now(now_dt).astimezone(tz).date()
    start_utc = datetime.combine(local_date, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    next_start_utc = datetime.combine(local_date + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(
        timezone.utc
    )
    return (
        start_utc.strftime(UTC_ISO_FORMAT),
        next_start_utc.strftime(UTC_ISO_FORMAT),
    )
