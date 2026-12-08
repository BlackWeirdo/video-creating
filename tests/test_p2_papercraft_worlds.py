"""Real SQLite + FFmpeg + real vendored files (no mocks) tests for P2 papercraft channel worlds."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, migrate, query_all
from videocreator.papercraft.engine import (
    PRESETS,
    VENDOR_DIR,
    build_capture_command,
    world_moods,
    world_presets,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND
from videocreator.papercraft.store import create_papercraft_render
from videocreator.paths import find_python_runtime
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
        assert len(status_data["worlds"]) >= 1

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
