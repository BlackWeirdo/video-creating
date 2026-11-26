"""Per-source trend scan duration learning (EMA) and Vietnamese ETA formatting."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from videocreator.db import get_setting, set_setting

TIMING_SETTING_KEY = "trend_source_timing_s"

DEFAULT_SOURCE_SECONDS: dict[str, float] = {
    "youtube": 4.0,
    "tiktok": 25.0,
    "facebook": 25.0,
    "ig_discovery": 15.0,
    "ig_hashtag": 15.0,
    "ad_library": 18.0,
}


def load_source_timings(db_file: Path) -> dict[str, dict[str, float]]:
    """Loads learned per-source fetch timing statistics `{source: {avg_s, samples}}`."""
    raw = get_setting(db_file, TIMING_SETTING_KEY, "")
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, dict[str, float]] = {}
    for k, v in parsed.items():
        if isinstance(v, dict) and isinstance(v.get("avg_s"), (int, float)):
            avg_s = max(0.5, min(600.0, float(v["avg_s"])))
            samples = max(1, int(v.get("samples") or 1))
            out[str(k)] = {"avg_s": avg_s, "samples": float(samples)}
    return out


def record_source_timing(db_file: Path, source: str, elapsed_s: float) -> float:
    """Updates exponential moving average duration (seconds) for one trend source fetch."""
    clamped = max(0.5, min(600.0, float(elapsed_s)))
    stats = load_source_timings(db_file)
    prev = stats.get(source)
    if prev is None:
        new_avg = clamped
        samples = 1
    else:
        samples = min(50, int(prev["samples"]) + 1)
        alpha = 0.35 if samples >= 3 else 0.5
        new_avg = (1.0 - alpha) * float(prev["avg_s"]) + alpha * clamped
    stats[source] = {"avg_s": round(new_avg, 2), "samples": float(samples)}
    set_setting(db_file, TIMING_SETTING_KEY, json.dumps(stats, ensure_ascii=False))
    return round(new_avg, 2)


def expected_item_seconds(source: str, timings: dict[str, dict[str, float]]) -> float:
    entry = timings.get(source)
    if entry and entry.get("avg_s"):
        return float(entry["avg_s"])
    return DEFAULT_SOURCE_SECONDS.get(source, 12.0)


def format_duration_vi(seconds: float) -> str:
    """Formats a single duration in concise Vietnamese (e.g. '45 giây', '2 phút')."""
    sec = max(1, int(round(seconds)))
    if sec < 60:
        return f"{sec} giây"
    mins = math.ceil(sec / 60.0)
    return f"{mins} phút"


def estimate_scan_duration(
    db_file: Path, items: list[dict[str, Any]]
) -> dict[str, Any]:
    """Estimates total scan duration range from learned per-source averages."""
    if not items:
        return {
            "estimated_s": 0,
            "min_s": 0,
            "max_s": 0,
            "label": "",
            "learned": False,
        }
    timings = load_source_timings(db_file)
    total = 0.0
    learned_any = False
    for it in items:
        src = str(it.get("source") or "")
        if src in timings:
            learned_any = True
        total += expected_item_seconds(src, timings)

    min_s = max(5, int(round(total * 0.7)))
    max_s = max(min_s + 5, int(round(total * 1.4)))
    if max_s < 60:
        range_str = f"{min_s}–{max_s} giây"
    else:
        min_m = max(1, int(round(min_s / 60.0)))
        max_m = max(min_m, int(math.ceil(max_s / 60.0)))
        range_str = f"~{min_m} phút" if min_m == max_m else f"{min_m}–{max_m} phút"
    label = f"{len(items)} mục ≈ {range_str}"
    return {
        "estimated_s": int(round(total)),
        "min_s": min_s,
        "max_s": max_s,
        "label": label,
        "learned": learned_any,
    }
