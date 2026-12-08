"""Background compute job handler for rendering papercraft clips."""
from __future__ import annotations

import shutil

from videocreator.db import get_conn, record_audit
from videocreator.job_store import report_active_job_progress
from videocreator.papercraft.engine import (
    build_capture_command,
    build_render_site,
    probe_papercraft_gpu,
    render_work_dir,
    run_capture,
)
from videocreator.papercraft.store import (
    get_papercraft_render,
    import_papercraft_clip,
    mark_papercraft_render,
)
from videocreator.paths import AppPaths
from videocreator.timeutil import utc_now_iso

PAPERCRAFT_JOB_KIND = "papercraft_render"


def run_papercraft_render_job(paths: AppPaths, render_id: int) -> str:
    """Executes one `papercraft_render` job end-to-end and imports the resulting MP4 into shots."""
    render = get_papercraft_render(paths.db_file, render_id)
    if render is None:
        return f"papercraft render #{render_id} not found"
    if str(render["status"]) == "succeeded":
        return "already done"

    work_dir = render_work_dir(paths, render_id)
    try:
        mark_papercraft_render(paths.db_file, render_id, status="running", error=None)
        report_active_job_progress(
            0.05,
            "Đang kiểm tra GPU cho cảnh giấy…",
            db_file=paths.db_file,
        )

        site = build_render_site(paths, render_id, str(render["world"]))

        gpu = probe_papercraft_gpu()
        if not gpu.get("available"):
            raise RuntimeError(str(gpu.get("reason") or "Không có GPU dùng được cho cảnh giấy."))

        out_dir = work_dir / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = build_capture_command(
            site,
            out_dir,
            world=str(render["world"]),
            preset=str(render["preset"]),
            mood=str(render["mood"]),
            duration_s=float(render["duration_s"]),
        )
        report_active_job_progress(
            0.15,
            "Đang dựng và quay cảnh giấy (khoảng 1 phút)…",
            db_file=paths.db_file,
        )
        render_s = run_capture(cmd, cwd=work_dir)

        mp4 = out_dir / "clip.mp4"
        if not mp4.is_file():
            raise RuntimeError("papercraft capture không tạo ra clip.mp4")

        report_active_job_progress(
            0.9,
            "Đang nhập cảnh giấy vào kho shot…",
            db_file=paths.db_file,
        )
        _asset_id, shot_id = import_papercraft_clip(
            paths,
            render,
            mp4,
            gpu_renderer=gpu.get("renderer"),
            render_s=render_s,
        )
        return f"papercraft #{render_id}: shot #{shot_id}, {render_s:.1f}s"
    except Exception as exc:
        err_msg = str(exc)[:600]
        mark_papercraft_render(
            paths.db_file,
            render_id,
            status="failed",
            error=err_msg,
            finished_at=utc_now_iso(),
        )
        with get_conn(paths.db_file) as conn:
            record_audit(
                conn,
                actor="papercraft",
                action="papercraft.failed",
                object_type="papercraft_render",
                object_id=int(render_id),
                detail=str(exc)[:300],
            )
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
