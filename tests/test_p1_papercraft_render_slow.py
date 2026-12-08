"""Slow real-Chrome + GPU tests for P1 papercraft rendering (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import migrate, query_one
from videocreator.papercraft.engine import probe_papercraft_gpu
from videocreator.papercraft.job import run_papercraft_render_job
from videocreator.papercraft.store import create_papercraft_render, get_papercraft_render
from videocreator.paths import find_ffmpeg_binary, get_paths
from videocreator.pipeline.ffmpeg import run_subprocess_hidden
from videocreator.pipeline.probe import probe_video
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.slow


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


def test_papercraft_real_gpu_render_4s(tmp_path: Path) -> None:
    gpu = probe_papercraft_gpu(refresh=True)
    if not gpu.get("available"):
        pytest.skip(str(gpu.get("reason") or "GPU unavailable for papercraft"))

    paths = get_paths(tmp_path / "Dữ liệu Đặng")
    migrate(paths.db_file)
    ws_id = create_workspace(paths.db_file, name="Paper Slow Test", content_policy="full_ai")

    render = create_papercraft_render(
        paths.db_file,
        workspace_id=ws_id,
        world="countryside",
        preset="rise",
        mood="day",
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

    asset = query_one(paths.db_file, "SELECT path FROM assets WHERE id = ?", (updated["asset_id"],))
    assert asset is not None
    mp4 = paths.media_dir / str(asset["path"])
    assert mp4.is_file()

    info = probe_video(mp4)
    assert info.width == 1080 and info.height == 1920
    nb_frames = _ffprobe_nb_frames(mp4)
    assert 119 <= nb_frames <= 121, f"Expected ~120 frames, got {nb_frames}"
    assert not (paths.work_dir / "papercraft" / str(render["id"])).exists()


def test_papercraft_status_endpoint_with_gpu(tmp_path: Path) -> None:
    gpu = probe_papercraft_gpu(refresh=True)
    if not gpu.get("available"):
        pytest.skip(str(gpu.get("reason") or "GPU unavailable for papercraft"))

    app = create_app(data_dir=tmp_path / "app_data", start_worker=False)
    with TestClient(app) as client:
        resp = client.get("/api/v1/papercraft/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["available"] is True
        assert data["renderer"] == gpu["renderer"]
        assert "presets" not in data
        assert "moods" not in data
        assert len(data["worlds"]) >= 1
        countryside = next(w for w in data["worlds"] if w["id"] == "countryside")
        assert len(countryside["presets"]) == 2
        assert len(countryside["moods"]) == 4
        assert data["duration"] == {"min": 4, "max": 15, "default": 8}
