"""App-configured local-day helpers (`schedule.timezone` midnight bounds and `YYYY-MM-DD` day key)."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from videocreator.config import ScheduleConfig, load_settings
from videocreator.paths import AppPaths
from videocreator.timeutil import local_day, local_day_start_utc_iso, utc_now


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
    tz_name = app_timezone(db_file)
    now_utc = utc_now(now_dt)
    return (
        local_day_start_utc_iso(tz_name, now_utc),
        local_day_start_utc_iso(tz_name, now_utc + timedelta(days=1)),
    )
