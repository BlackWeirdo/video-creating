"""rea-video decomposition of a downloaded reference video, with its on-disk cache."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from videocreator.logging_setup import redact_text
from videocreator.paths import find_ffmpeg_binary, find_rea_video_binary
from videocreator.pipeline.ffmpeg import no_window_creationflags

logger = logging.getLogger("videocreator.trends.analyse")

REA_DECOMPOSE_TIMEOUT_S = 1800

_REA_REPORT_FILES: tuple[tuple[str, int, str | None], ...] = (
    ("VIDEO.md", 2500, None),
    ("video/timeline.md", 5000, None),
    ("video/sound.md", 1500, None),
    ("video/look.md", 2000, None),
    ("video/content.md", 1000, None),
    (
        "video/packaging.md",
        1500,
        "Chữ OCR trong phần này không đáng tin với tiếng Việt; chỉ dùng thời điểm và kiểu chữ, đọc chữ từ các khung hình.",
    ),
)


class ReaVideoError(RuntimeError):
    """Raised when `rea-video` is missing, fails, times out, or produces incomplete output."""


def _has_full_rea_cache(out_dir: Path) -> bool:
    """True if `out_dir` contains `VIDEO.md`, `breakdown.json`, and full-pass markers (`stems/` or `packaging`)."""
    if not (out_dir / "VIDEO.md").is_file():
        return False
    bd = out_dir / "breakdown.json"
    if not bd.is_file():
        return False
    if (out_dir / "stems").exists():
        return True
    try:
        data = json.loads(bd.read_text(encoding="utf-8", errors="replace"))
        return isinstance(data, dict) and "packaging" in data
    except Exception:
        return False


def _read_rea_outputs(out_dir: Path) -> dict[str, Any]:
    """Reads structured report text, `storyboard.jpg`, `stems/vocals.wav`, and `breakdown.json` from fixed paths."""
    sections: list[str] = []
    for rel_path, max_chars, note in _REA_REPORT_FILES:
        file_path = out_dir / rel_path
        if not file_path.is_file():
            continue
        text = file_path.read_text(encoding="utf-8", errors="replace").strip()[:max_chars]
        if not text:
            continue
        if note:
            sections.append(f"### {rel_path}\n{note}\n{text}")
        else:
            sections.append(f"### {rel_path}\n{text}")

    sb = out_dir / "storyboard.jpg"
    storyboard = sb if sb.is_file() else None

    voc = out_dir / "stems" / "vocals.wav"
    vocals = voc if voc.is_file() else None

    breakdown: dict[str, Any] = {}
    bd_file = out_dir / "breakdown.json"
    if bd_file.is_file():
        try:
            parsed = json.loads(bd_file.read_text(encoding="utf-8", errors="replace"))
            if isinstance(parsed, dict):
                breakdown = parsed
        except Exception:
            breakdown = {}

    return {
        "report": "\n\n".join(sections),
        "storyboard": storyboard,
        "vocals": vocals,
        "breakdown": breakdown,
    }


def measured_facts(breakdown: dict[str, Any]) -> dict[str, Any]:
    """Extracts measured facts from `breakdown.json` without inferring missing keys."""
    if not isinstance(breakdown, dict):
        return {}
    out: dict[str, Any] = {}

    summary = breakdown.get("summary")
    if isinstance(summary, dict):
        dur = summary.get("duration")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool) and dur > 0:
            out["reference_duration_s"] = round(min(90.0, max(3.0, float(dur))), 2)
        shots_n = summary.get("shots")
        if isinstance(shots_n, (int, float)) and not isinstance(shots_n, bool) and int(shots_n) >= 1:
            out["shot_count"] = int(shots_n)

    shots = breakdown.get("shots")
    if isinstance(shots, list):
        durs = [
            float(s["duration"])
            for s in shots
            if isinstance(s, dict)
            and isinstance(s.get("duration"), (int, float))
            and not isinstance(s.get("duration"), bool)
            and float(s["duration"]) > 0
        ]
        if durs:
            out["cut_pace_s"] = round(min(15.0, max(0.3, sum(durs) / len(durs))), 2)

    audio = breakdown.get("audio")
    if isinstance(audio, dict):
        voice = audio.get("voice") if isinstance(audio.get("voice"), dict) else {}
        music = audio.get("music") if isinstance(audio.get("music"), dict) else {}
        voice_present = bool(voice.get("present"))
        raw_ratio = voice.get("ratio")
        voice_ratio = float(raw_ratio) if isinstance(raw_ratio, (int, float)) and not isinstance(raw_ratio, bool) else 0.0
        voice_sung = bool(voice.get("sung"))
        if voice_present and voice_ratio >= 0.3 and not voice_sung:
            out["audio_mode"] = "voiceover"
        elif bool(music.get("present")):
            out["audio_mode"] = "music_only"
        else:
            out["audio_mode"] = "asmr_original"

    return out


def _prepare_rea_dir(out_dir: Path) -> bool:
    """Returns True when `out_dir` has a complete rea cache; otherwise removes partial files and creates an empty dir."""
    if _has_full_rea_cache(out_dir):
        return True
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    return False


def run_rea_decompose_reference(video_path: Path, out_dir: Path) -> dict[str, Any]:
    """Runs mandatory `rea-video decompose` (without `--vlm`, `--lang en`) on a reference video."""
    if _prepare_rea_dir(out_dir):
        return _read_rea_outputs(out_dir)

    try:
        rea_bin = find_rea_video_binary()
    except FileNotFoundError as exc:
        raise ReaVideoError(
            "Chưa cài rea-video (tools\\rea). Chạy installer\\install_rea.cmd rồi phân tích lại."
        ) from exc

    ffmpeg_dir = str(Path(find_ffmpeg_binary("ffmpeg")).parent)
    env = dict(os.environ)
    env["PATH"] = f"{ffmpeg_dir}{os.pathsep}{env.get('PATH', '')}"
    env["PYTHONIOENCODING"] = "utf-8"

    try:
        proc = subprocess.run(
            [rea_bin, "decompose", str(video_path), "-o", str(out_dir), "--no-vlm", "--lang", "en"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=REA_DECOMPOSE_TIMEOUT_S,
            check=False,
            creationflags=no_window_creationflags(),
        )
    except subprocess.TimeoutExpired as exc:
        raise ReaVideoError("rea-video chạy quá 30 phút nên đã dừng.") from exc

    if proc.returncode != 0:
        combined = "\n".join(
            part for part in (proc.stderr or "", proc.stdout or "") if part
        ).strip()
        tail = redact_text(combined)[-300:] if combined else f"mã thoát {proc.returncode}"
        raise ReaVideoError(f"rea-video lỗi (mã {proc.returncode}): {tail}")

    if not (out_dir / "VIDEO.md").is_file() or not (out_dir / "breakdown.json").is_file():
        raise ReaVideoError("rea-video chạy xong nhưng thiếu VIDEO.md hoặc breakdown.json.")

    return _read_rea_outputs(out_dir)
