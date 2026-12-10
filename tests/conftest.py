"""Pytest session configuration and environment runtime wiring."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))


@pytest.fixture
def free_port() -> int:
    """Allocates an available ephemeral localhost TCP port for test servers."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _ensure_sample_video(dest: Path, *, size: str, duration_s: int, freq_hz: int) -> None:
    if dest.is_file() and dest.stat().st_size > 0:
        return
    from videocreator.pipeline.ffmpeg import no_window_creationflags
    from videocreator.paths import find_ffmpeg_binary

    dest.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    subprocess.run(
        [
            ffmpeg_bin,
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
            str(dest),
        ],
        check=True,
        creationflags=no_window_creationflags(),
    )


@pytest.fixture(scope="session", autouse=True)
def ensure_test_sample_clips(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Generates missing synthetic MP4 fixtures and pre-migrated SQLite template DB once per session."""
    from support.db import build_checkpointed_template_db, set_template_db_path
    from support.media import set_media_cache_dir

    samples_dir = TESTS_DIR / "samples"
    _ensure_sample_video(samples_dir / "clip1_6s.mp4", size="720x1280", duration_s=6, freq_hz=440)
    _ensure_sample_video(samples_dir / "clip2_6s.mp4", size="720x1280", duration_s=6, freq_hz=554)
    _ensure_sample_video(
        samples_dir / "clip_landscape_5s.mp4", size="1280x720", duration_s=5, freq_hz=330
    )

    tpl_dir = tmp_path_factory.mktemp("vc_session_support")
    set_template_db_path(build_checkpointed_template_db(tpl_dir / "template.db"))
    set_media_cache_dir(tpl_dir / "media_cache")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "models: tests that download or execute heavy local AI model weights",
    )

    node_exe = "node.exe" if os.name == "nt" else "node"
    bundled_node = REPO_ROOT / "runtime" / "node" / node_exe
    if not os.environ.get("VIDEOCREATOR_NODE_BIN") and bundled_node.is_file():
        os.environ["VIDEOCREATOR_NODE_BIN"] = str(bundled_node)

    bundled_ffmpeg_dir = REPO_ROOT / "runtime" / "ffmpeg"
    if not os.environ.get("VIDEOCREATOR_FFMPEG_DIR") and bundled_ffmpeg_dir.is_dir():
        os.environ["VIDEOCREATOR_FFMPEG_DIR"] = str(bundled_ffmpeg_dir)

    extra_dirs = [
        str(d)
        for d in (REPO_ROOT / "runtime" / "node", REPO_ROOT / "runtime" / "ffmpeg")
        if d.is_dir()
    ]
    if extra_dirs:
        cur_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.pathsep.join([*extra_dirs, cur_path])
