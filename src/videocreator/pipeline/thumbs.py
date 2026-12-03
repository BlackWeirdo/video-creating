"""Midpoint thumbnail extraction for shots via FFmpeg."""
from __future__ import annotations

from pathlib import Path

from videocreator.paths import find_ffmpeg_binary
from videocreator.pipeline.ffmpeg import run_subprocess_hidden


class ThumbnailError(RuntimeError):
    """Raised when FFmpeg fails to extract a shot thumbnail."""


def extract_thumbnail(
    video_path: Path,
    timestamp_s: float,
    out_jpg: Path,
    timeout_s: float = 30.0,
    *,
    max_side: int | None = None,
) -> Path:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    seek_s = max(0.0, round(timestamp_s, 3))
    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
    ]
    if seek_s > 0.0:
        cmd.extend(["-ss", f"{seek_s:.3f}"])
    cmd.extend(["-i", str(video_path)])
    if max_side is not None:
        n = int(max_side)
        if n <= 0:
            raise ValueError("max_side must be positive")
        cmd.extend(["-vf", f"scale='min(iw,{n})':'min(ih,{n})':force_original_aspect_ratio=decrease"])
    cmd.extend([
        "-frames:v",
        "1",
        "-q:v",
        "3",
        "-update",
        "1",
        str(out_jpg),
    ])
    proc = run_subprocess_hidden(cmd, timeout=timeout_s)
    if proc.returncode != 0 or not out_jpg.exists():
        stderr_tail = (proc.stderr or "").strip()[-500:]
        raise ThumbnailError(
            f"Failed to extract thumbnail at {seek_s}s (code {proc.returncode}): {stderr_tail}"
        )
    return out_jpg
