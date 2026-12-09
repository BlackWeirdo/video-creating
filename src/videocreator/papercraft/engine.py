"""Papercraft engine: world constants, GPU probe, render-site builder, and capture runner."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from videocreator.paths import AppPaths, REPO_ROOT, find_ffmpeg_binary, find_python_runtime
from videocreator.pipeline.ffmpeg import no_window_creationflags

logger = logging.getLogger("videocreator.papercraft.engine")

VENDOR_DIR = REPO_ROOT / "vendor" / "papercraft"
WORLDS_DIR = Path(__file__).resolve().parent / "worlds"
GPU_PROBE_SCRIPT = Path(__file__).resolve().parent / "gpu_probe.py"

WORLDS: dict[str, dict[str, Any]] = {
    "countryside": {
        "label": "Làng quê mùa thu (mẫu của papercraft)",
        "description": "Làng quê mùa thu bằng giấy: nhà mái ngói, cây thu, hàng rào, cánh đồng, con đường đất",
        "presets": ("rise", "idle"),
        "moods": {
            "day": "Ban ngày",
            "golden": "Nắng chiều",
            "dusk": "Hoàng hôn",
            "night": "Ban đêm",
        },
    },
    "silver_night_garden": {
        "label": "Vườn đêm ánh bạc",
        "description": (
            "Vườn đêm dưới vầng trăng bạc lớn: vòm cổng dây leo, hoa giấy trắng, "
            "bụi lá tròn, lối đá nhỏ, hồ nước in bóng trăng, đom đóm bay và cánh hoa rơi"
        ),
        "presets": ("rise", "idle", "glide"),
        "moods": {
            "day": "Trăng sáng",
            "dusk": "Chạng vạng",
            "night": "Đêm khuya, đom đóm",
        },
    },
    "gift_shop": {
        "label": "Tiệm quà giấy",
        "description": (
            "Mặt tiền tiệm quà nhỏ ở góc phố yên tĩnh: tủ kính vòm với giá nhung trống "
            "và chồng hộp quà buộc nơ, mái hiên sọc, chậu cây, biển treo hình trăng sao và dây đèn"
        ),
        "presets": ("rise", "idle", "glide"),
        "moods": {
            "day": "Ban ngày",
            "golden": "Nắng chiều",
            "dusk": "Hoàng hôn, đèn tiệm bật",
            "night": "Ban đêm, tủ kính sáng",
        },
    },
    "vanity_corner": {
        "label": "Góc bàn trang điểm",
        "description": (
            "Góc phòng pop-up hai vách và sàn gỗ: bàn trang điểm với gương tròn, "
            "khay trang sức trống, bình hoa, cửa sổ rèm mỏng có vệt nắng, ghế đôn, chậu cây và khung tranh hình khối"
        ),
        "presets": ("rise", "idle", "glide"),
        "moods": {
            "day": "Nắng sớm qua cửa sổ",
            "golden": "Nắng chiều",
            "night": "Đèn bàn buổi tối",
        },
    },
    "lantern_street": {
        "label": "Phố đèn lồng",
        "description": (
            "Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, "
            "ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ"
        ),
        "presets": ("rise", "idle", "glide"),
        "moods": {
            "day": "Ban ngày",
            "dusk": "Hoàng hôn, đèn lồng bật",
            "night": "Đêm, đèn lồng sáng",
        },
    },
}

PRESETS: dict[str, str] = {
    "rise": "Dựng lên từ mặt giấy",
    "idle": "Thế giới đã dựng, chuyển động nhẹ",
    "glide": "Camera lướt chậm qua cảnh",
}


def world_presets(world: str) -> tuple[str, ...]:
    """Returns the allowed camera preset IDs declared by `world`."""
    meta = WORLDS.get(world)
    if meta is None:
        raise ValueError(f"Không có thế giới giấy '{world}'.")
    return tuple(meta["presets"])


def world_moods(world: str) -> dict[str, str]:
    """Returns the `{mood_id: label}` mapping declared by `world`."""
    meta = WORLDS.get(world)
    if meta is None:
        raise ValueError(f"Không có thế giới giấy '{world}'.")
    return dict(meta["moods"])

MIN_DURATION_S = 4
MAX_DURATION_S = 15
DEFAULT_DURATION_S = 8
FPS = 30
RENDER_TIMEOUT_S = 1200
GPU_PROBE_TIMEOUT_S = 90
VENDOR_COMMIT = "30e9aaf"

SOFTWARE_RENDERER_TOKENS: tuple[str, ...] = (
    "swiftshader",
    "llvmpipe",
    "microsoft basic render",
    "software rasterizer",
)

CHROME_MISSING_REASON = (
    "Không mở được Google Chrome. Cảnh giấy cần Google Chrome bản chính thức đã cài trên máy."
)
WEBGL2_DISABLED_REASON = (
    "Chrome trên máy này không bật được WebGL2 nên không dựng được cảnh giấy."
)

_GPU_PROBE_LOCK = threading.Lock()
_GPU_PROBE_CACHE: dict[str, Any] | None = None


def classify_gpu_renderer(renderer: str | None) -> str | None:
    """Returns a Vietnamese error reason when `renderer` cannot drive GPU WebGL, or `None` when usable."""
    cleaned = (renderer or "").strip()
    if not cleaned:
        return (
            "Không xác định được GPU của Chrome (renderer trống). "
            "Cảnh giấy cần GPU; GPU tích hợp Intel/AMD là đủ."
        )
    lower = cleaned.lower()
    if any(token in lower for token in SOFTWARE_RENDERER_TOKENS):
        return (
            f"Máy không có GPU dùng được (Chrome đang vẽ bằng CPU: {cleaned}). "
            "Cảnh giấy cần GPU; GPU tích hợp Intel/AMD là đủ."
        )
    return None


def _parse_probe_json(stdout: str) -> dict[str, Any] | None:
    for line in reversed((stdout or "").splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def probe_papercraft_gpu(*, refresh: bool = False) -> dict[str, Any]:
    """Probes Chrome headless WebGL2 GPU renderer via an isolated subprocess and caches the result."""
    global _GPU_PROBE_CACHE
    if not refresh:
        with _GPU_PROBE_LOCK:
            if _GPU_PROBE_CACHE is not None:
                return dict(_GPU_PROBE_CACHE)

    cmd = [find_python_runtime(), "-I", "-X", "utf8", str(GPU_PROBE_SCRIPT)]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GPU_PROBE_TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            creationflags=no_window_creationflags(),
        )
    except subprocess.TimeoutExpired:
        result: dict[str, Any] = {
            "available": False,
            "renderer": None,
            "reason": CHROME_MISSING_REASON,
        }
    except OSError as exc:
        logger.warning("Failed to launch GPU probe subprocess: %s", exc)
        result = {
            "available": False,
            "renderer": None,
            "reason": CHROME_MISSING_REASON,
        }
    else:
        payload = _parse_probe_json(proc.stdout)
        if proc.returncode != 0 or payload is None or "error" in payload:
            if payload and payload.get("error"):
                logger.info("Papercraft GPU probe could not open Chrome: %s", payload["error"])
            result = {
                "available": False,
                "renderer": None,
                "reason": CHROME_MISSING_REASON,
            }
        elif not payload.get("webgl2"):
            result = {
                "available": False,
                "renderer": payload.get("renderer"),
                "reason": WEBGL2_DISABLED_REASON,
            }
        else:
            renderer = payload.get("renderer")
            renderer_str = str(renderer).strip() if renderer is not None else None
            reason = classify_gpu_renderer(renderer_str)
            result = {
                "available": reason is None,
                "renderer": renderer_str or None,
                "reason": reason,
            }

    with _GPU_PROBE_LOCK:
        _GPU_PROBE_CACHE = dict(result)
    return dict(result)


def render_work_dir(paths: AppPaths, render_id: int) -> Path:
    """Returns the per-render scratch directory under `paths.work_dir/papercraft/<render_id>`."""
    return paths.work_dir / "papercraft" / str(int(render_id))


def build_render_site(paths: AppPaths, render_id: int, world: str) -> Path:
    """Copies vendored papercraft assets, three.js, and the selected world into an isolated site dir."""
    world_src = WORLDS_DIR / world
    if world not in WORLDS or not world_src.is_dir():
        raise ValueError(f"Không có thế giới giấy '{world}'.")

    work_dir = render_work_dir(paths, render_id)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    site = work_dir / "site"
    site.mkdir(parents=True, exist_ok=True)

    shutil.copytree(VENDOR_DIR / "assets", site / "papercraft")
    shutil.copytree(VENDOR_DIR / "three", site / "three")
    shutil.copytree(world_src, site / "world")
    return site


def build_capture_command(
    site: Path,
    out_dir: Path,
    *,
    world: str,
    preset: str,
    mood: str,
    duration_s: float,
) -> list[str]:
    """Builds the isolated `python -I capture.py` command for a 9:16 silent papercraft clip."""
    allowed_presets = world_presets(world)
    allowed_moods = world_moods(world)
    if preset not in allowed_presets:
        raise ValueError(f"Kiểu quay không hợp lệ: '{preset}'.")
    if mood not in allowed_moods:
        raise ValueError(f"Bầu không khí không hợp lệ: '{mood}'.")

    d = float(duration_s)
    if preset == "rise":
        shot = f"clip:video={d:g},{FPS}"
    elif preset == "idle":
        shot = f"clip:video={d:g},{FPS},-,3.2"
    else:
        shot = f"clip:timeline={d:g},{FPS},3.2"

    query_parts: list[str] = []
    if preset == "glide":
        query_parts.append("cam=glide")
        query_parts.append(f"dur={d:g}")
    if mood != "day":
        query_parts.append(f"mood={mood}")
    page = f"world/index.html?{'&'.join(query_parts)}" if query_parts else "world/index.html"

    return [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        shot,
        "--page",
        page,
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]


def run_capture(cmd: list[str], *, cwd: Path) -> float:
    """Runs vendored `capture.py` with FFmpeg on PATH and returns wall-clock seconds."""
    env = os.environ.copy()
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    ffmpeg_path = Path(ffmpeg_bin)
    if ffmpeg_path.is_absolute() and ffmpeg_path.is_file():
        ffmpeg_dir = str(ffmpeg_path.parent)
        existing_path = env.get("PATH") or ""
        env["PATH"] = f"{ffmpeg_dir}{os.pathsep}{existing_path}" if existing_path else ffmpeg_dir
    elif shutil.which("ffmpeg") is None:
        raise RuntimeError("Không tìm thấy FFmpeg để ghép video cảnh giấy.")

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RENDER_TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            creationflags=no_window_creationflags(),
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Render cảnh giấy quá 20 phút chưa xong.") from exc

    elapsed = time.monotonic() - t0
    if proc.returncode != 0:
        tail = ((proc.stdout or "") + (proc.stderr or ""))[-600:]
        raise RuntimeError(f"papercraft capture lỗi: {tail}")

    if "PNG frames instead" in (proc.stdout or ""):
        logger.warning("papercraft capture fell back to PNG frames: %s", (proc.stdout or "")[-400:])

    return round(elapsed, 2)
