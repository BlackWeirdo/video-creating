"""`trend_scan` job: scan sources (workspace-scoped or all), queue AI analysis, then suggest."""
from __future__ import annotations

import logging

from videocreator.ai.base import AIError
from videocreator.job_store import report_active_job_progress
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.analyse_queue import enqueue_top_trends
from videocreator.trends.readiness import check_ai_readiness
from videocreator.trends.scan import scan_all
from videocreator.trends.suggest import make_suggestions

logger = logging.getLogger("videocreator.trends.scan_job")


def run_scan_and_suggest_job(paths: AppPaths, ref_id: int = 0) -> str:
    """Runs trend scan -> queues analysis for top items -> suggestions for analysed ones.

    When `ref_id > 0`, scans only that workspace (triggered from `/trends`).
    When `ref_id == 0`, scans all enabled watch items across all workspaces (scheduled daily scan).
    """
    ws_id = int(ref_id) if ref_id and int(ref_id) > 0 else None
    report_active_job_progress(0.05, "Đang kiểm tra danh sách mục theo dõi...", db_file=paths.db_file)
    scan_res = scan_all(paths, workspace_id=ws_id)

    ai_info = check_ai_readiness(paths, SecretsStore(paths.secrets_file))
    queued: list[int] = []
    created_sugs: list[int] = []
    ai_note = ""

    if ai_info["ready"]:
        report_active_job_progress(0.86, "Đang xếp hạng và đưa video nổi bật vào phân tích AI...", db_file=paths.db_file)
        queued = enqueue_top_trends(paths, workspace_id=ws_id)
        if not queued:
            report_active_job_progress(0.93, "Đang tạo đề xuất kịch bản từ các video đã phân tích...", db_file=paths.db_file)
            try:
                created_sugs = make_suggestions(paths, workspace_id=ws_id)
            except AIError as exc:
                logger.warning("Trend suggestions skipped after scan: %s", exc)
                ai_note = "bỏ qua đề xuất AI do lỗi nhà cung cấp"
    else:
        ai_note = "chưa có AI → chưa phân tích/đề xuất"

    upserted = int(scan_res.get("upserted") or 0)
    errors = scan_res.get("errors") or {}
    parts = [f"Hoàn tất: {upserted} xu hướng"]
    if queued:
        parts.append(f"{len(queued)} chờ phân tích AI")
    elif created_sugs:
        parts.append(f"{len(created_sugs)} đề xuất mới")
    elif ai_note:
        parts.append(ai_note)
    if errors:
        parts.append(f"bỏ qua {len(errors)} nguồn")
    summary_step = ", ".join(parts)[:120]
    report_active_job_progress(1.0, summary_step, db_file=paths.db_file)

    err_detail = ""
    if errors:
        err_detail = " | Nguồn lỗi/bỏ qua: " + "; ".join(f"{k}: {v}" for k, v in errors.items())
    return (
        f"{summary_step} (upserted={upserted}, analysis_queued={len(queued)}, "
        f"suggestions={len(created_sugs)}){err_detail}"
    )
