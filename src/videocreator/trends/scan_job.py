"""`trend_scan` job: scan sources (workspace-scoped or all), queue AI analysis, then suggest."""
from __future__ import annotations

import logging
from typing import Any

from videocreator.ai.base import AIError
from videocreator.db import query_all
from videocreator.job_store import report_active_job_progress
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.analyse_queue import enqueue_top_trends
from videocreator.trends.auto_hunter import get_auto_hunter_config, is_trend_item_hot
from videocreator.trends.readiness.ai import check_ai_readiness
from videocreator.trends.scan import scan_all
from videocreator.trends.suggest import make_suggestions

logger = logging.getLogger("videocreator.trends.scan_job")


def _post_scan_for_workspace(
    paths: AppPaths,
    ws_id: int | None,
    cfg: dict[str, Any],
    upserted_ids: list[int],
    upserted: int,
    ai_ready: bool,
    *,
    writer_provider: Any = None,
) -> tuple[int, list[int], list[int], str]:
    """Hot count, analysis queue and suggestions for one workspace using its own Hot thresholds."""
    hot_count = 0
    if upserted_ids:
        placeholders = ",".join("?" for _ in upserted_ids)
        rows = query_all(
            paths.db_file,
            f"SELECT source, metrics_json FROM trend_items WHERE id IN ({placeholders})",
            tuple(upserted_ids),
        )
        hot_count = sum(
            1
            for r in rows
            if is_trend_item_hot(
                str(r["source"]),
                r.get("metrics_json"),
                min_views=cfg["min_views"],
                min_outlier_mult=cfg["min_outlier_mult"],
                hot_filter_mode=cfg["hot_filter_mode"],
            )
        )
    if not ai_ready:
        return hot_count, [], [], "chưa có AI → chưa phân tích/đề xuất"

    queued: list[int] = []
    created_sugs: list[int] = []
    ai_note = ""
    report_active_job_progress(0.86, "Đang lọc video đạt ngưỡng Hot để phân tích AI...", db_file=paths.db_file)
    queued = enqueue_top_trends(
        paths,
        workspace_id=ws_id,
        min_views=cfg["min_views"],
        min_outlier_mult=cfg["min_outlier_mult"],
        hot_filter_mode=cfg["hot_filter_mode"],
    )
    if not queued:
        if hot_count > 0 or (cfg["min_views"] <= 0 and cfg["min_outlier_mult"] <= 1.0):
            from videocreator.campaigns.crud import has_active_campaign

            if has_active_campaign(paths.db_file, ws_id):
                ai_note = "kênh đang chạy chiến dịch → Conductor tự tạo đề xuất"
            else:
                report_active_job_progress(
                    0.93,
                    "Đang tạo đề xuất kịch bản từ các video đạt ngưỡng Hot...",
                    db_file=paths.db_file,
                )
                try:
                    created_sugs = make_suggestions(
                        paths,
                        writer_provider=writer_provider,
                        workspace_id=ws_id,
                        min_views=cfg["min_views"],
                        min_outlier_mult=cfg["min_outlier_mult"],
                        hot_filter_mode=cfg["hot_filter_mode"],
                    )
                except AIError as exc:
                    logger.warning("Trend suggestions skipped after scan: %s", exc)
                    ai_note = "bỏ qua đề xuất AI do lỗi nhà cung cấp"
        elif upserted > 0:
            ai_note = "0 video đạt ngưỡng Hot → tiết kiệm lượt AI"
    return hot_count, queued, created_sugs, ai_note


def run_scan_and_suggest_job(paths: AppPaths, ref_id: int = 0) -> str:
    """Runs trend scan -> queues analysis for hot top items -> suggestions for analysed ones.

    When `ref_id > 0`, scans only that workspace (triggered from `/trends`).
    When `ref_id == 0`, scans all enabled watch items across all workspaces, then applies each
    workspace's own Hot thresholds to its own items.
    """
    ws_id = int(ref_id) if ref_id and int(ref_id) > 0 else None
    report_active_job_progress(0.05, "Đang kiểm tra danh sách mục theo dõi...", db_file=paths.db_file)
    scan_res = scan_all(paths, workspace_id=ws_id)

    upserted = int(scan_res.get("upserted") or 0)
    new_items = int(scan_res.get("new_items") or 0)
    upserted_ids: list[int] = list(scan_res.get("upserted_ids") or [])
    ai_ready = bool(check_ai_readiness(paths, SecretsStore(paths.secrets_file))["ready"])

    if ws_id is not None:
        targets: list[tuple[int, list[int]]] = [(ws_id, upserted_ids)]
    else:
        ws_rows = query_all(paths.db_file, "SELECT id FROM workspaces WHERE archived = 0 ORDER BY id ASC")
        ids_by_ws: dict[int, list[int]] = {int(w["id"]): [] for w in ws_rows}
        if upserted_ids:
            placeholders = ",".join("?" for _ in upserted_ids)
            for r in query_all(
                paths.db_file,
                f"SELECT id, workspace_id FROM trend_items WHERE id IN ({placeholders})",
                tuple(upserted_ids),
            ):
                ids_by_ws.setdefault(int(r["workspace_id"] or 1), []).append(int(r["id"]))
        targets = list(ids_by_ws.items())

    hot_count = 0
    queued: list[int] = []
    created_sugs: list[int] = []
    ai_note = ""
    for target_ws, ws_item_ids in targets:
        cfg = get_auto_hunter_config(paths.db_file, target_ws)
        ws_hot, ws_queued, ws_sugs, ws_note = _post_scan_for_workspace(
            paths, target_ws, cfg, ws_item_ids, len(ws_item_ids) if ws_id is None else upserted, ai_ready
        )
        hot_count += ws_hot
        queued.extend(ws_queued)
        created_sugs.extend(ws_sugs)
        ai_note = ai_note or ws_note

    errors = scan_res.get("errors") or {}
    parts = [
        f"Hoàn tất: {upserted} xu hướng ({new_items} mới)"
        if new_items > 0
        else f"Hoàn tất: {upserted} xu hướng"
    ]
    if hot_count > 0:
        parts.append(f"{hot_count} đạt ngưỡng Hot")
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
        f"{summary_step} (upserted={upserted}, new={new_items}, hot={hot_count}, "
        f"analysis_queued={len(queued)}, suggestions={len(created_sugs)}){err_detail}"
    )
