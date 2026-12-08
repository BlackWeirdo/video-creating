"""Real SQLite + FFmpeg + real vendored files (no mocks) tests for P1 papercraft engine."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.jobs import COMPUTE_JOB_KINDS, USER_FACING_KINDS
from videocreator.papercraft.engine import (
    VENDOR_COMMIT,
    VENDOR_DIR,
    build_capture_command,
    build_render_site,
    classify_gpu_renderer,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND, run_papercraft_render_job
from videocreator.papercraft.store import (
    create_papercraft_render,
    get_papercraft_render,
    import_papercraft_clip,
)
from videocreator.paths import find_python_runtime, get_paths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.probe import probe_video
from videocreator.trends.suggest import summarize_shot_library
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

_IRIS_XE_RENDERER = (
    "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) "
    "Direct3D11 vs_5_0 ps_5_0, D3D11)"
)
_SWIFTSHADER_RENDERER = (
    "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), "
    "SwiftShader driver)"
)


def _make_test_mp4(dest: Path, *, width: int, height: int, duration_s: int = 2) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate=30",
            "-t",
            str(duration_s),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(dest),
        ]
    )
    return dest


def test_classify_gpu_renderer() -> None:
    assert classify_gpu_renderer(_IRIS_XE_RENDERER) is None

    swift_reason = classify_gpu_renderer(_SWIFTSHADER_RENDERER)
    assert swift_reason is not None and "GPU" in swift_reason

    none_reason = classify_gpu_renderer(None)
    assert none_reason is not None and len(none_reason) > 0

    empty_reason = classify_gpu_renderer("")
    assert empty_reason is not None and len(empty_reason) > 0

    llvmpipe_reason = classify_gpu_renderer("llvmpipe (LLVM 15.0.7, 256 bits)")
    assert llvmpipe_reason is not None and "GPU" in llvmpipe_reason


def test_vendored_files_and_offline_site(tmp_path: Path) -> None:
    expected_files = [
        "LICENSE",
        "SOURCE.md",
        "assets/lib/paper-life.js",
        "assets/lib/paper-motion.js",
        "assets/lib/paper-music.js",
        "assets/lib/paper-sound.js",
        "assets/lib/paperkit-2d.js",
        "assets/lib/paperkit-3d.js",
        "assets/examples/built-ground.js",
        "assets/examples/countryside.js",
        "assets/templates/popup-3d/harness.js",
        "assets/templates/popup-3d/scene.js",
        "scripts/capture.py",
        "three/three.module.js",
        "three/three.core.js",
        "three/LICENSE",
    ]
    for rel in expected_files:
        assert (VENDOR_DIR / rel).is_file(), f"Missing vendored file: {rel}"

    three_module = (VENDOR_DIR / "three" / "three.module.js").read_text(encoding="utf-8")
    mod_imports = re.findall(
        r"""(?m)^\s*(?:import|export)\b[^;\n]*\bfrom\s+['"]([^'"]+)['"]""",
        three_module,
    )
    assert mod_imports and set(mod_imports) == {"./three.core.js"}

    three_core = (VENDOR_DIR / "three" / "three.core.js").read_text(encoding="utf-8")
    core_imports = re.findall(
        r"""(?m)^\s*(?:import|export)\b[^;\n]*\bfrom\s+['"]([^'"]+)['"]""",
        three_core,
    )
    assert core_imports == []

    paths = get_paths(tmp_path / "data")
    site = build_render_site(paths, 1, "countryside")
    assert site.is_dir()

    from_http_re = re.compile(r"""from\s+['"]https?://""", re.IGNORECASE)
    src_http_re = re.compile(r"""src\s*=\s*["']https?://""", re.IGNORECASE)

    checked_files = list(site.rglob("*.js")) + list(site.rglob("*.html"))
    assert len(checked_files) >= 12
    for asset_file in checked_files:
        text = asset_file.read_text(encoding="utf-8")
        assert not from_http_re.search(text), f"External import URL in {asset_file}"
        assert not src_http_re.search(text), f"External src URL in {asset_file}"

    index_html = (site / "world" / "index.html").read_text(encoding="utf-8")
    im_match = re.search(
        r"""<script\s+type=["']importmap["']\s*>(.*?)</script>""",
        index_html,
        re.DOTALL | re.IGNORECASE,
    )
    assert im_match is not None
    import_map = json.loads(im_match.group(1))
    imports = import_map["imports"]
    assert imports["three"] == "../three/three.module.js"
    assert imports["papercraft/"] == "../papercraft/"
    for value in imports.values():
        assert not str(value).lower().startswith(("http://", "https://"))
    assert 'class="hint"' not in index_html


def test_build_render_site_errors_and_clean_overwrite(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "data")
    with pytest.raises(ValueError, match="Không có thế giới giấy"):
        build_render_site(paths, 1, "nonexistent_world")

    site1 = build_render_site(paths, 42, "countryside")
    stale_marker = site1 / "stale.txt"
    stale_marker.write_text("stale", encoding="utf-8")
    assert stale_marker.is_file()

    site2 = build_render_site(paths, 42, "countryside")
    assert site2 == site1
    assert not stale_marker.exists()
    assert (site2 / "world" / "index.html").is_file()


def test_build_capture_command(tmp_path: Path) -> None:
    site = tmp_path / "site"
    out_dir = tmp_path / "out"

    cmd_rise = build_capture_command(
        site, out_dir, world="countryside", preset="rise", mood="day", duration_s=8
    )
    assert cmd_rise[0] == find_python_runtime()
    assert cmd_rise[1:4] == ["-I", "-X", "utf8"]
    assert "clip:video=8,30" in cmd_rise
    assert cmd_rise[cmd_rise.index("--page") + 1] == "world/index.html"
    assert cmd_rise[cmd_rise.index("--size") + 1] == "reel"
    assert "--audio" not in cmd_rise

    cmd_idle = build_capture_command(
        site, out_dir, world="countryside", preset="idle", mood="dusk", duration_s=12
    )
    assert cmd_idle[0] == find_python_runtime()
    assert cmd_idle[1:4] == ["-I", "-X", "utf8"]
    assert "clip:video=12,30,-,3.2" in cmd_idle
    assert cmd_idle[cmd_idle.index("--page") + 1] == "world/index.html?mood=dusk"
    assert cmd_idle[cmd_idle.index("--size") + 1] == "reel"
    assert "--audio" not in cmd_idle

    assert PAPERCRAFT_JOB_KIND in COMPUTE_JOB_KINDS
    assert PAPERCRAFT_JOB_KIND in USER_FACING_KINDS


def test_migration_check_constraints(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    with pytest.raises(sqlite3.IntegrityError):
        with get_conn(db_file) as conn:
            conn.execute(
                "INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s) "
                "VALUES (1, 'countryside', 'walk', 'day', 8)"
            )

    with pytest.raises(sqlite3.IntegrityError):
        with get_conn(db_file) as conn:
            conn.execute(
                "INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s) "
                "VALUES (1, 'countryside', 'rise', 'noon', 8)"
            )

    with pytest.raises(sqlite3.IntegrityError):
        with get_conn(db_file) as conn:
            conn.execute(
                "INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s) "
                "VALUES (1, 'countryside', 'rise', 'day', 3)"
            )


def test_import_papercraft_clip_native_1080x1920(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "data")
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Paper AI", content_policy="full_ai")

    render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="countryside",
        preset="rise",
        mood="day",
        duration_s=8,
    )
    mp4 = _make_test_mp4(tmp_path / "raw_1080.mp4", width=1080, height=1920, duration_s=2)

    asset_id, shot_id = import_papercraft_clip(
        paths,
        render,
        mp4,
        gpu_renderer=_IRIS_XE_RENDERER,
        render_s=46.4,
    )

    asset = query_one(paths.db_file, "SELECT * FROM assets WHERE id = ?", (asset_id,))
    assert asset is not None
    assert int(asset["workspace_id"]) == ws_id
    assert asset["kind"] == "broll"
    meta = json.loads(str(asset["meta_json"]))
    assert meta["source"] == "papercraft"
    assert meta["papercraft_render_id"] == render["id"]
    assert meta["world"] == "countryside"
    assert meta["preset"] == "rise"
    assert meta["mood"] == "day"
    assert meta["gpu_renderer"] == _IRIS_XE_RENDERER
    assert meta["vendor_commit"] == VENDOR_COMMIT

    stored_mp4 = paths.media_dir / str(asset["path"])
    assert stored_mp4.is_file()
    info = probe_video(stored_mp4)
    assert info.width == 1080 and info.height == 1920

    shot = query_one(paths.db_file, "SELECT * FROM shots WHERE id = ?", (shot_id,))
    assert shot is not None
    assert shot["footage_id"] is None
    assert int(shot["asset_id"]) == asset_id
    assert int(shot["has_product"]) == 0
    assert json.loads(str(shot["tags_json"])) == ["papercraft", "papercraft_world:countryside"]
    assert "Cảnh giấy pop-up:" in str(shot["description"])
    assert "Dựng lên từ mặt giấy" in str(shot["description"])
    assert "ban ngày" in str(shot["description"])

    audits = query_all(
        paths.db_file,
        "SELECT * FROM audit_log WHERE action = 'papercraft.rendered' AND object_id = ?",
        (shot_id,),
    )
    assert len(audits) == 1

    updated = get_papercraft_render(paths.db_file, int(render["id"]))
    assert updated is not None
    assert updated["status"] == "succeeded"
    assert int(updated["asset_id"]) == asset_id
    assert int(updated["shot_id"]) == shot_id
    assert updated["gpu_renderer"] == _IRIS_XE_RENDERER
    assert updated["finished_at"] is not None

    summary = summarize_shot_library(paths.db_file, workspace_id=ws_id)
    shot_ids = [s["id"] for s in summary["shots"]]
    assert shot_id in shot_ids


def test_import_papercraft_clip_normalizes_720x1280(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "data")
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Paper AI 720", content_policy="full_ai")

    render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="countryside",
        preset="idle",
        mood="dusk",
        duration_s=8,
    )
    mp4 = _make_test_mp4(tmp_path / "raw_720.mp4", width=720, height=1280, duration_s=2)

    asset_id, _shot_id = import_papercraft_clip(
        paths,
        render,
        mp4,
        gpu_renderer=_IRIS_XE_RENDERER,
        render_s=50.0,
    )

    asset = query_one(paths.db_file, "SELECT path FROM assets WHERE id = ?", (asset_id,))
    assert asset is not None
    stored_mp4 = paths.media_dir / str(asset["path"])
    assert stored_mp4.is_file()
    info = probe_video(stored_mp4)
    assert info.width == 1080 and info.height == 1920


def test_run_papercraft_render_job_invalid_world_marks_failed_and_cleans_up(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "data")
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Paper AI Fail", content_policy="full_ai")

    with get_conn(paths.db_file) as conn:
        render_id = int(
            conn.execute(
                "INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s) "
                "VALUES (?, 'khong_ton_tai', 'rise', 'day', 8)",
                (ws_id,),
            ).lastrowid
            or 0
        )

    # Pre-create work dir to verify finally block cleans it up even if build_render_site fails early
    leftover = paths.work_dir / "papercraft" / str(render_id)
    leftover.mkdir(parents=True, exist_ok=True)
    (leftover / "dummy.txt").write_text("x", encoding="utf-8")

    with pytest.raises(ValueError, match="Không có thế giới giấy"):
        run_papercraft_render_job(paths, render_id)

    row = get_papercraft_render(paths.db_file, render_id)
    assert row is not None
    assert row["status"] == "failed"
    assert "Không có thế giới giấy" in str(row["error"])
    assert row["finished_at"] is not None

    audits = query_all(
        paths.db_file,
        "SELECT * FROM audit_log WHERE action = 'papercraft.failed' AND object_id = ?",
        (render_id,),
    )
    assert len(audits) == 1
    assert not leftover.exists()


def test_papercraft_api_validation_and_empty_list(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "app_data", start_worker=False)
    paths = app.state.paths
    full_ai_ws = create_workspace(paths.db_file, name="Full AI Channel", content_policy="full_ai")

    with TestClient(app) as client:
        # 1. strict_footage workspace (default workspace #1) -> 400
        resp_strict = client.post(
            "/api/v1/papercraft/renders",
            json={"workspace_id": 1, "world": "countryside", "preset": "rise", "mood": "day", "duration_s": 8},
        )
        assert resp_strict.status_code == 400
        assert "full_ai" in resp_strict.json()["detail"]

        # 2. full_ai workspace with invalid preset -> 400
        resp_preset = client.post(
            "/api/v1/papercraft/renders",
            json={"workspace_id": full_ai_ws, "world": "countryside", "preset": "walk", "mood": "day", "duration_s": 8},
        )
        assert resp_preset.status_code == 400

        # 3. full_ai workspace with invalid duration -> 400
        resp_dur = client.post(
            "/api/v1/papercraft/renders",
            json={"workspace_id": full_ai_ws, "world": "countryside", "preset": "rise", "mood": "day", "duration_s": 20},
        )
        assert resp_dur.status_code == 400

        # None of the failed requests created rows or jobs
        assert query_all(paths.db_file, "SELECT id FROM papercraft_renders") == []
        assert query_all(paths.db_file, "SELECT id FROM jobs WHERE kind = ?", (PAPERCRAFT_JOB_KIND,)) == []

        # 4. Empty renders list
        resp_list = client.get(f"/api/v1/papercraft/renders?workspace_id={full_ai_ws}")
        assert resp_list.status_code == 200
        assert resp_list.json() == {"items": []}
