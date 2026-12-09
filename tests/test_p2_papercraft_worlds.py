"""Real SQLite + FFmpeg + real vendored files (no mocks) tests for P2 papercraft channel worlds."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.papercraft.engine import (
    PRESETS,
    VENDOR_DIR,
    WORLDS,
    WORLDS_DIR,
    build_capture_command,
    probe_papercraft_gpu,
    world_moods,
    world_presets,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND, run_papercraft_render_job
from videocreator.papercraft.store import (
    create_papercraft_render,
    get_papercraft_render,
)
from videocreator.paths import find_ffmpeg_binary, find_python_runtime, get_paths
from videocreator.pipeline.ffmpeg import run_subprocess_hidden
from videocreator.pipeline.probe import probe_video
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def test_world_presets_and_moods_countryside_and_unknown() -> None:
    assert PRESETS["glide"] == "Camera lướt chậm qua cảnh"
    assert world_presets("countryside") == ("rise", "idle")
    assert world_moods("countryside") == {
        "day": "Ban ngày",
        "golden": "Nắng chiều",
        "dusk": "Hoàng hôn",
        "night": "Ban đêm",
    }

    with pytest.raises(ValueError, match="Không có thế giới giấy 'khong_ton_tai'"):
        world_presets("khong_ton_tai")

    with pytest.raises(ValueError, match="Không có thế giới giấy 'khong_ton_tai'"):
        world_moods("khong_ton_tai")


def test_build_capture_command_world_scoped_validation_and_countryside_parity(
    tmp_path: Path,
) -> None:
    site = tmp_path / "site"
    out_dir = tmp_path / "out"

    with pytest.raises(ValueError, match="Kiểu quay không hợp lệ: 'glide'"):
        build_capture_command(
            site, out_dir, world="countryside", preset="glide", mood="day", duration_s=8
        )

    with pytest.raises(ValueError, match="Bầu không khí không hợp lệ: 'noon'"):
        build_capture_command(
            site, out_dir, world="countryside", preset="rise", mood="noon", duration_s=8
        )

    with pytest.raises(ValueError, match="Không có thế giới giấy 'missing'"):
        build_capture_command(
            site, out_dir, world="missing", preset="rise", mood="day", duration_s=8
        )

    expected_rise = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:video=8,30",
        "--page",
        "world/index.html",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site, out_dir, world="countryside", preset="rise", mood="day", duration_s=8
        )
        == expected_rise
    )

    expected_idle = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:video=12,30,-,3.2",
        "--page",
        "world/index.html?mood=dusk",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site, out_dir, world="countryside", preset="idle", mood="dusk", duration_s=12
        )
        == expected_idle
    )


def test_papercraft_api_nested_world_options_and_world_scoped_rejection(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "app_data", start_worker=False)
    paths = app.state.paths
    full_ai_ws = create_workspace(
        paths.db_file, name="Full AI P2", content_policy="full_ai"
    )

    with TestClient(app) as client:
        resp_status = client.get("/api/v1/papercraft/status")
        assert resp_status.status_code == 200
        status_data = resp_status.json()
        assert "presets" not in status_data
        assert "moods" not in status_data
        assert [w["id"] for w in status_data["worlds"]] == [
            "countryside",
            "silver_night_garden",
            "gift_shop",
            "vanity_corner",
            "lantern_street",
        ]

        countryside = status_data["worlds"][0]
        assert countryside["id"] == "countryside"
        assert countryside["presets"] == [
            {"id": "rise", "label": "Dựng lên từ mặt giấy"},
            {"id": "idle", "label": "Thế giới đã dựng, chuyển động nhẹ"},
        ]
        assert countryside["moods"] == [
            {"id": "day", "label": "Ban ngày"},
            {"id": "golden", "label": "Nắng chiều"},
            {"id": "dusk", "label": "Hoàng hôn"},
            {"id": "night", "label": "Ban đêm"},
        ]

        vanity_corner = status_data["worlds"][3]
        assert vanity_corner["id"] == "vanity_corner"
        assert vanity_corner["presets"] == [
            {"id": "rise", "label": "Dựng lên từ mặt giấy"},
            {"id": "idle", "label": "Thế giới đã dựng, chuyển động nhẹ"},
            {"id": "glide", "label": "Camera lướt chậm qua cảnh"},
        ]
        assert vanity_corner["moods"] == [
            {"id": "day", "label": "Nắng sớm qua cửa sổ"},
            {"id": "golden", "label": "Nắng chiều"},
            {"id": "night", "label": "Đèn bàn buổi tối"},
        ]

        lantern_street = status_data["worlds"][4]
        assert lantern_street["id"] == "lantern_street"
        assert lantern_street["label"] == "Phố đèn lồng"
        assert lantern_street["presets"] == [
            {"id": "rise", "label": "Dựng lên từ mặt giấy"},
            {"id": "idle", "label": "Thế giới đã dựng, chuyển động nhẹ"},
            {"id": "glide", "label": "Camera lướt chậm qua cảnh"},
        ]
        assert lantern_street["moods"] == [
            {"id": "day", "label": "Ban ngày"},
            {"id": "dusk", "label": "Hoàng hôn, đèn lồng bật"},
            {"id": "night", "label": "Đêm, đèn lồng sáng"},
        ]

        resp_glide = client.post(
            "/api/v1/papercraft/renders",
            json={
                "workspace_id": full_ai_ws,
                "world": "countryside",
                "preset": "glide",
                "mood": "day",
                "duration_s": 8,
            },
        )
        assert resp_glide.status_code == 400
        detail = resp_glide.json()["detail"]
        assert "'glide'" in detail
        assert "rise, idle" in detail

        resp_vanity_dusk = client.post(
            "/api/v1/papercraft/renders",
            json={
                "workspace_id": full_ai_ws,
                "world": "vanity_corner",
                "preset": "glide",
                "mood": "dusk",
                "duration_s": 8,
            },
        )
        assert resp_vanity_dusk.status_code == 400
        vanity_detail = resp_vanity_dusk.json()["detail"]
        assert "'dusk'" in vanity_detail
        assert "day, golden, night" in vanity_detail

        resp_lantern_golden = client.post(
            "/api/v1/papercraft/renders",
            json={
                "workspace_id": full_ai_ws,
                "world": "lantern_street",
                "preset": "glide",
                "mood": "golden",
                "duration_s": 8,
            },
        )
        assert resp_lantern_golden.status_code == 400
        lantern_detail = resp_lantern_golden.json()["detail"]
        assert "'golden'" in lantern_detail
        assert "day, dusk, night" in lantern_detail

        assert query_all(paths.db_file, "SELECT id FROM papercraft_renders") == []
        assert (
            query_all(
                paths.db_file,
                "SELECT id FROM jobs WHERE kind = ?",
                (PAPERCRAFT_JOB_KIND,),
            )
            == []
        )


def test_migration_050_allows_glide_preset_in_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "app.db"
    migrate(db_file)

    row = create_papercraft_render(
        db_file,
        workspace_id=1,
        world="silver_night_garden",
        preset="glide",
        mood="night",
        duration_s=8,
    )
    assert row["preset"] == "glide"
    assert row["mood"] == "night"

    with pytest.raises(sqlite3.IntegrityError):
        with get_conn(db_file) as conn:
            conn.execute(
                "INSERT INTO papercraft_renders (workspace_id, world, preset, mood, duration_s) "
                "VALUES (1, 'countryside', 'orbit', 'day', 8)"
            )


def test_silver_night_garden_metadata_and_glide_capture_command(tmp_path: Path) -> None:
    assert world_presets("silver_night_garden") == ("rise", "idle", "glide")
    assert world_moods("silver_night_garden") == {
        "day": "Trăng sáng",
        "dusk": "Chạng vạng",
        "night": "Đêm khuya, đom đóm",
    }

    site = tmp_path / "site"
    out_dir = tmp_path / "out"

    expected_glide_night = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:timeline=8,30,3.2",
        "--page",
        "world/index.html?cam=glide&dur=8&mood=night",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site,
            out_dir,
            world="silver_night_garden",
            preset="glide",
            mood="night",
            duration_s=8,
        )
        == expected_glide_night
    )

    cmd_glide_day = build_capture_command(
        site,
        out_dir,
        world="silver_night_garden",
        preset="glide",
        mood="day",
        duration_s=8,
    )
    assert cmd_glide_day[6] == "clip:timeline=8,30,3.2"
    assert cmd_glide_day[8] == "world/index.html?cam=glide&dur=8"

    with pytest.raises(ValueError, match="Bầu không khí không hợp lệ: 'golden'"):
        build_capture_command(
            site,
            out_dir,
            world="silver_night_garden",
            preset="glide",
            mood="golden",
            duration_s=8,
        )


def test_gift_shop_metadata_and_glide_capture_command(tmp_path: Path) -> None:
    assert "trống" in str(WORLDS["gift_shop"]["description"]).lower()
    assert world_presets("gift_shop") == ("rise", "idle", "glide")
    assert world_moods("gift_shop") == {
        "day": "Ban ngày",
        "golden": "Nắng chiều",
        "dusk": "Hoàng hôn, đèn tiệm bật",
        "night": "Ban đêm, tủ kính sáng",
    }

    site = tmp_path / "site"
    out_dir = tmp_path / "out"
    expected_glide_dusk = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:timeline=8,30,3.2",
        "--page",
        "world/index.html?cam=glide&dur=8&mood=dusk",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site,
            out_dir,
            world="gift_shop",
            preset="glide",
            mood="dusk",
            duration_s=8,
        )
        == expected_glide_dusk
    )


def test_vanity_corner_metadata_and_capture_commands(tmp_path: Path) -> None:
    assert "trống" in str(WORLDS["vanity_corner"]["description"]).lower()
    assert world_presets("vanity_corner") == ("rise", "idle", "glide")
    assert world_moods("vanity_corner") == {
        "day": "Nắng sớm qua cửa sổ",
        "golden": "Nắng chiều",
        "night": "Đèn bàn buổi tối",
    }

    site = tmp_path / "site"
    out_dir = tmp_path / "out"
    expected_idle_night = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:video=8,30,-,3.2",
        "--page",
        "world/index.html?mood=night",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site,
            out_dir,
            world="vanity_corner",
            preset="idle",
            mood="night",
            duration_s=8,
        )
        == expected_idle_night
    )

    with pytest.raises(ValueError, match="Bầu không khí không hợp lệ: 'dusk'"):
        build_capture_command(
            site,
            out_dir,
            world="vanity_corner",
            preset="rise",
            mood="dusk",
            duration_s=8,
        )


def test_lantern_street_metadata_and_capture_commands(tmp_path: Path) -> None:
    desc_lower = str(WORLDS["lantern_street"]["description"]).lower()
    for forbidden_place in ("hội an", "hoi an", "thu bồn", "chùa cầu"):
        assert forbidden_place not in desc_lower

    assert WORLDS["lantern_street"]["label"] == "Phố đèn lồng"
    assert world_presets("lantern_street") == ("rise", "idle", "glide")
    assert world_moods("lantern_street") == {
        "day": "Ban ngày",
        "dusk": "Hoàng hôn, đèn lồng bật",
        "night": "Đêm, đèn lồng sáng",
    }

    site = tmp_path / "site"
    out_dir = tmp_path / "out"

    expected_glide_night = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:timeline=8,30,3.2",
        "--page",
        "world/index.html?cam=glide&dur=8&mood=night",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site,
            out_dir,
            world="lantern_street",
            preset="glide",
            mood="night",
            duration_s=8,
        )
        == expected_glide_night
    )

    expected_rise_dusk = [
        find_python_runtime(),
        "-I",
        "-X",
        "utf8",
        str(VENDOR_DIR / "scripts" / "capture.py"),
        str(site),
        "clip:video=8,30",
        "--page",
        "world/index.html?mood=dusk",
        "--size",
        "reel",
        "--out",
        str(out_dir),
    ]
    assert (
        build_capture_command(
            site,
            out_dir,
            world="lantern_street",
            preset="rise",
            mood="dusk",
            duration_s=8,
        )
        == expected_rise_dusk
    )

    with pytest.raises(ValueError, match="Bầu không khí không hợp lệ: 'golden'"):
        build_capture_command(
            site,
            out_dir,
            world="lantern_street",
            preset="glide",
            mood="golden",
            duration_s=8,
        )


def _extract_js_import_specifiers(js_source: str) -> list[str]:
    stripped = re.sub(r"//[^\n]*", "", js_source)
    stripped = re.sub(r"/\*.*?\*/", "", stripped, flags=re.DOTALL)
    specs: list[str] = []
    for pat in (
        re.compile(r"\bimport\s+[\s\S]*?\bfrom\s*['\"]([^'\"]+)['\"]"),
        re.compile(r"\bimport\s*['\"]([^'\"]+)['\"]"),
        re.compile(r"\bimport\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
    ):
        specs.extend(m.group(1) for m in pat.finditer(stripped))
    return specs


def _is_allowed_world_import(spec: str, world_dir: Path) -> bool:
    if ".." in spec:
        return False
    if spec == "three":
        return True
    if spec == "papercraft/templates/popup-3d/harness.js":
        return True
    if spec.startswith("papercraft/lib/") and "/" not in spec[len("papercraft/lib/") :]:
        return spec.endswith(".js")
    if spec.startswith("./") and "/" not in spec[2:]:
        return (world_dir / spec[2:]).is_file()
    return False


def test_custom_world_js_files_have_no_forbidden_imports() -> None:
    dir_names = {d.name for d in WORLDS_DIR.iterdir() if d.is_dir()}
    assert dir_names == set(WORLDS.keys())

    countryside_js = list((WORLDS_DIR / "countryside").rglob("*.js"))
    assert countryside_js == []

    custom_world_dirs = sorted(
        d for d in WORLDS_DIR.iterdir() if d.is_dir() and d.name != "countryside"
    )
    assert len(custom_world_dirs) >= 2

    forbidden_patterns = (
        re.compile(r"papercraft/examples/"),
        re.compile(r"templates/popup-3d/scene\.js"),
        re.compile(r"https?://", re.IGNORECASE),
    )

    for world_dir in custom_world_dirs:
        assert (world_dir / "index.html").is_file(), f"Missing index.html in {world_dir}"
        assert (world_dir / "scene.js").is_file(), f"Missing scene.js in {world_dir}"
        assert (world_dir / "pieces.js").is_file(), f"Missing pieces.js in {world_dir}"

        js_files = sorted(world_dir.rglob("*.js"))
        for js_path in js_files:
            text = js_path.read_text(encoding="utf-8")
            assert "\ufffd" not in text, f"Corrupted UTF-8 in {js_path}"
            first_line = text.splitlines()[0] if text.splitlines() else ""
            assert first_line.startswith("//"), f"Missing JS header comment in {js_path}"
            assert "Video Creator V2" in first_line and "30e9aaf" in first_line, (
                f"Missing MIT commit attribution header in {js_path}"
            )
            for pat in forbidden_patterns:
                assert pat.search(text) is None, (
                    f"Forbidden reference matching {pat.pattern!r} found in {js_path}"
                )
            specs = _extract_js_import_specifiers(text)
            assert specs, f"Expected at least one ES module import in {js_path}"
            for spec in specs:
                assert _is_allowed_world_import(spec, world_dir), (
                    f"Disallowed import {spec!r} in {js_path}"
                )


def _ffprobe_nb_frames(mp4: Path) -> int:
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


@pytest.mark.slow
@pytest.mark.parametrize(
    ("world", "mood"),
    [
        ("silver_night_garden", "night"),
        ("gift_shop", "night"),
        ("vanity_corner", "golden"),
        ("lantern_street", "night"),
    ],
)
def test_custom_world_real_gpu_glide_render_4s(
    tmp_path: Path, world: str, mood: str
) -> None:
    gpu = probe_papercraft_gpu(refresh=True)
    if not gpu.get("available"):
        pytest.skip(str(gpu.get("reason") or "GPU unavailable for papercraft"))

    paths = get_paths(tmp_path / f"Dữ liệu {world}")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name=f"Slow {world}", content_policy="full_ai"
    )

    render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world=world,
        preset="glide",
        mood=mood,
        duration_s=4,
    )
    summary = run_papercraft_render_job(paths, int(render["id"]))
    assert "shot #" in summary

    updated = get_papercraft_render(paths.db_file, int(render["id"]))
    assert updated is not None
    assert updated["status"] == "succeeded"
    assert float(updated["render_s"] or 0.0) > 0.0
    assert updated["gpu_renderer"] == gpu["renderer"]
    assert updated["asset_id"] is not None
    assert updated["shot_id"] is not None

    asset = query_one(
        paths.db_file, "SELECT path FROM assets WHERE id = ?", (updated["asset_id"],)
    )
    assert asset is not None
    mp4 = paths.media_dir / str(asset["path"])
    assert mp4.is_file()

    info = probe_video(mp4)
    assert info.width == 1080 and info.height == 1920
    nb_frames = _ffprobe_nb_frames(mp4)
    assert nb_frames == 120, f"Expected 120 frames, got {nb_frames}"

    shot = query_one(
        paths.db_file,
        "SELECT has_product, description FROM shots WHERE id = ?",
        (updated["shot_id"],),
    )
    assert shot is not None
    assert int(shot["has_product"]) == 0
    expected_mood_label = world_moods(world)[mood].lower()
    assert expected_mood_label in str(shot["description"]).lower()
    assert not (paths.work_dir / "papercraft" / str(render["id"])).exists()
