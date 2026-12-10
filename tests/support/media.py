"""Shared real-FFmpeg sample clips, session-cached master/solid media, ONNX fixtures, and probes."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from videocreator.paths import find_ffmpeg_binary
from videocreator.pipeline.export import normalize_to_master
from videocreator.pipeline.ffmpeg import run_ffmpeg, run_subprocess_hidden
from videocreator.trends.rea_reference import _read_rea_outputs

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
REA_CLIP1_DIR = SAMPLES_DIR / "rea_clip1"

_CLIP_FILES: dict[str, str] = {
    "clip1": "clip1_6s.mp4",
    "portrait": "clip1_6s.mp4",
    "clip2": "clip2_6s.mp4",
    "landscape": "clip_landscape_5s.mp4",
}

_MEDIA_CACHE_DIR: Path | None = None
_FALLBACK_MEDIA_TMP: tempfile.TemporaryDirectory[str] | None = None


def set_media_cache_dir(path: Path) -> None:
    """Registers the session-scoped directory for cached real-FFmpeg test media."""
    global _MEDIA_CACHE_DIR
    path.mkdir(parents=True, exist_ok=True)
    _MEDIA_CACHE_DIR = path


def _get_media_cache_dir() -> Path:
    global _MEDIA_CACHE_DIR, _FALLBACK_MEDIA_TMP
    if _MEDIA_CACHE_DIR is not None and _MEDIA_CACHE_DIR.is_dir():
        return _MEDIA_CACHE_DIR
    _FALLBACK_MEDIA_TMP = tempfile.TemporaryDirectory(prefix="vc-media-cache-")
    _MEDIA_CACHE_DIR = Path(_FALLBACK_MEDIA_TMP.name)
    return _MEDIA_CACHE_DIR


def sample_clip(kind: str = "clip1") -> Path:
    """Returns path to a real FFmpeg-generated MP4 fixture in `tests/samples/`."""
    fname = _CLIP_FILES.get(kind)
    if fname is None:
        raise ValueError(f"Unknown sample clip kind {kind!r}; expected one of {sorted(_CLIP_FILES)}")
    return SAMPLES_DIR / fname


def master_video(dest: Path) -> Path:
    """Produces a real `normalize_to_master` 1080x1920 MP4 at `dest` (rendered once per session)."""
    cached = _get_media_cache_dir() / "master_clip1_1080x1920.mp4"
    if not cached.is_file():
        normalize_to_master(sample_clip("clip1"), cached)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached, dest)
    return dest


def solid_video(
    dest: Path,
    *,
    width: int = 360,
    height: int = 640,
    duration_s: float = 4.0,
    color: str = "0x0ea5e9",
) -> Path:
    """Produces a real silent H.264 MP4 clip at `dest` (cached once per spec in session temp dir)."""
    safe_color = color.lstrip("#")
    cached = _get_media_cache_dir() / f"solid_{width}x{height}_{duration_s:g}s_{safe_color}.mp4"
    if not cached.is_file():
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={width}x{height}:r=30:d={duration_s}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(cached.resolve()),
            ]
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached, dest)
    return dest


def sample_png(dest: Path, *, color: str = "0x38bdf8", size: str = "240x240") -> Path:
    """Produces a real single-frame PNG image via FFmpeg (cached once per spec in session temp dir)."""
    safe_color = color.lstrip("#")
    cached = _get_media_cache_dir() / f"img_{size}_{safe_color}.png"
    if not cached.is_file():
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={size}:d=0.1",
                "-frames:v",
                "1",
                str(cached.resolve()),
            ]
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached, dest)
    return dest


def copy_rea_clip1(out_dir: Path) -> dict[str, Any]:
    """Copies the real `tests/samples/rea_clip1` decomposition bundle into `out_dir` and parses it."""
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REA_CLIP1_DIR / "VIDEO.md", out_dir / "VIDEO.md")
    shutil.copy2(REA_CLIP1_DIR / "breakdown.json", out_dir / "breakdown.json")
    shutil.copy2(REA_CLIP1_DIR / "storyboard.jpg", out_dir / "storyboard.jpg")
    (out_dir / "video").mkdir(parents=True, exist_ok=True)
    for md_file in (REA_CLIP1_DIR / "video").glob("*.md"):
        shutil.copy2(md_file, out_dir / "video" / md_file.name)
    return _read_rea_outputs(out_dir)


def minimal_identity_onnx(
    input_name: str = "input",
    output_name: str = "output",
    dims: tuple[int, ...] = (1, 4, 16, 16),
) -> bytes:
    """Builds a valid minimal Identity-op ONNX protobuf binary executable by `onnxruntime` on CPU."""

    def _varint(v: int) -> bytes:
        out = bytearray()
        while True:
            b = v & 0x7F
            v >>= 7
            if v:
                out.append(b | 0x80)
            else:
                out.append(b)
                break
        return bytes(out)

    def _f_varint(fnum: int, val: int) -> bytes:
        return _varint((fnum << 3) | 0) + _varint(val)

    def _f_bytes(fnum: int, data: bytes) -> bytes:
        return _varint((fnum << 3) | 2) + _varint(len(data)) + data

    def _f_str(fnum: int, s: str) -> bytes:
        return _f_bytes(fnum, s.encode("utf-8"))

    shape_bytes = b"".join(_f_bytes(1, _f_varint(1, d)) for d in dims)
    tensor_type = _f_varint(1, 1) + _f_bytes(2, shape_bytes)
    type_proto = _f_bytes(1, tensor_type)
    vi_in = _f_str(1, input_name) + _f_bytes(2, type_proto)
    vi_out = _f_str(1, output_name) + _f_bytes(2, type_proto)
    node = _f_str(1, input_name) + _f_str(2, output_name) + _f_str(3, "id0") + _f_str(4, "Identity")
    graph = _f_bytes(1, node) + _f_str(2, "g") + _f_bytes(11, vi_in) + _f_bytes(12, vi_out)
    opset = _f_str(1, "") + _f_varint(2, 13)
    return _f_varint(1, 7) + _f_bytes(7, graph) + _f_bytes(8, opset)


def ffprobe_nb_frames(mp4: Path) -> int:
    """Counts decoded video frames in `mp4` via `ffprobe -count_frames`."""
    proc = run_subprocess_hidden(
        [
            find_ffmpeg_binary("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_frames,nb_read_frames",
            "-of",
            "json",
            str(mp4),
        ],
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    raw = stream.get("nb_frames") or stream.get("nb_read_frames") or 0
    return int(raw)


def sine_testsrc_video(
    dest: Path,
    *,
    size: str = "320x568",
    duration_s: int = 100,
    freq_hz: int = 440,
) -> Path:
    """Produces a real `testsrc2` + `sine` H.264/AAC MP4 (rendered once per spec in session cache)."""
    cached = _get_media_cache_dir() / f"testsrc_{size}_{duration_s}s_{freq_hz}hz.mp4"
    if not cached.is_file():
        from videocreator.pipeline.ffmpeg import no_window_creationflags

        subprocess.run(
            [
                find_ffmpeg_binary("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size={size}:rate=30:duration={duration_s}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={freq_hz}:sample_rate=48000:duration={duration_s}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-shortest",
                str(cached),
            ],
            check=True,
            creationflags=no_window_creationflags(),
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached, dest)
    return dest


def mean_volume_db(media: Path) -> float:
    """Measures integrated `mean_volume` (dB) of `media`'s audio stream via FFmpeg `volumedetect`."""
    proc = subprocess.run(
        [
            find_ffmpeg_binary("ffmpeg"),
            "-hide_banner",
            "-i",
            str(media),
            "-af",
            "volumedetect",
            "-vn",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    match = re.search(r"mean_volume:\s*(-?[\d.]+|-inf)\s*dB", proc.stderr)
    assert match is not None, f"volumedetect missing mean_volume for {media}: {proc.stderr}"
    return float("-inf") if match.group(1) == "-inf" else float(match.group(1))
