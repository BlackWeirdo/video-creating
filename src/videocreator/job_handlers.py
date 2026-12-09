"""Registers the handler of every job kind with the job registry."""
from __future__ import annotations

import logging

from videocreator.autopilot import run_autopilot_tick
from videocreator.jobs import JobRegistry
from videocreator.models_manager import run_download_model_job
from videocreator.muse_gateway.storyboard import (
    STORYBOARD_ASSEMBLE_JOB_KIND,
    run_storyboard_assemble_job,
)
from videocreator.papercraft.job import PAPERCRAFT_JOB_KIND, run_papercraft_render_job
from videocreator.paths import AppPaths
from videocreator.pipeline.asset_resolver import (
    RESOLVE_ASSETS_JOB_KIND,
    on_papercraft_render_finished,
    run_resolve_assets_job,
)
from videocreator.pipeline.broll_suggest import BROLL_SUGGEST_JOB_KIND, run_broll_suggest_job
from videocreator.pipeline.batch_studio import run_batch_run_job
from videocreator.pipeline.describe import run_describe_footage
from videocreator.pipeline.editor import run_editor_render_job
from videocreator.pipeline.footage_analyse import run_analyse_footage
from videocreator.pipeline.lipsync_studio import run_lipsync_render_job
from videocreator.pipeline.localize import run_localize_extract_job, run_localize_render_job
from videocreator.pipeline.news_studio import run_news_render_job
from videocreator.pipeline.novel_studio import run_novel_render_job
from videocreator.pipeline.podcast_studio import run_podcast_render_job
from videocreator.pipeline.workflow_engine import run_workflow_job
from videocreator.pipeline.plan_request import run_plan_footage
from videocreator.pipeline.render import render_video
from videocreator.pipeline.replan import replan_video
from videocreator.pipeline.restyle import run_restyle_job
from videocreator.pipeline.revoice import REVOICE_JOB_KIND, run_revoice_job
from videocreator.studio.agent import run_studio_job
from videocreator.studio.session import STUDIO_JOB_KIND
from videocreator.trends.analyse_queue import ANALYSE_TREND_JOB_KIND
from videocreator.trends.auto_hunter import AUTO_SCAN_JOB_KIND, run_auto_scan_trends_job
from videocreator.trends.links import run_analyse_trend_job
from videocreator.trends.scan_job import run_scan_and_suggest_job


logger = logging.getLogger("videocreator.job_handlers")


def _run_papercraft_render_with_hook(paths: AppPaths, render_id: int) -> str:
    try:
        return run_papercraft_render_job(paths, render_id)
    finally:
        try:
            on_papercraft_render_finished(paths, render_id)
        except Exception:
            logger.exception(
                "Failed to run on_papercraft_render_finished hook for render #%d",
                render_id,
            )


def register_job_handlers(job_registry: JobRegistry, paths: AppPaths) -> None:
    job_registry.register(
        "analyse",
        lambda ref_id: run_analyse_footage(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "describe",
        lambda ref_id: run_describe_footage(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "plan",
        lambda ref_id: run_plan_footage(paths, int(ref_id or 0)),
    )
    job_registry.register(
        RESOLVE_ASSETS_JOB_KIND,
        lambda ref_id: run_resolve_assets_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "replan",
        lambda ref_id: replan_video(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "render",
        lambda ref_id: render_video(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "restyle_video",
        lambda ref_id: run_restyle_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        REVOICE_JOB_KIND,
        lambda ref_id: run_revoice_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "scan_trends",
        lambda ref_id: run_scan_and_suggest_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "trend_scan",
        lambda ref_id: run_scan_and_suggest_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        AUTO_SCAN_JOB_KIND,
        lambda ref_id: run_auto_scan_trends_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        STUDIO_JOB_KIND,
        lambda ref_id: str(run_studio_job(paths, int(ref_id or 0)).get("status")),
    )
    job_registry.register(
        BROLL_SUGGEST_JOB_KIND,
        lambda _ref_id: run_broll_suggest_job(paths),
    )
    job_registry.register(
        ANALYSE_TREND_JOB_KIND,
        lambda ref_id: run_analyse_trend_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "download_model",
        lambda ref_id: run_download_model_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "localize_extract",
        lambda ref_id: run_localize_extract_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "localize_render",
        lambda ref_id: run_localize_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "news_render",
        lambda ref_id: run_news_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "novel_render",
        lambda ref_id: run_novel_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "podcast_render",
        lambda ref_id: run_podcast_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "lipsync_render",
        lambda ref_id: run_lipsync_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "editor_render",
        lambda ref_id: run_editor_render_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "workflow_run",
        lambda ref_id: run_workflow_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        STORYBOARD_ASSEMBLE_JOB_KIND,
        lambda ref_id: run_storyboard_assemble_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "batch_run",
        lambda ref_id: run_batch_run_job(paths, int(ref_id or 0)),
    )
    job_registry.register(
        PAPERCRAFT_JOB_KIND,
        lambda ref_id: _run_papercraft_render_with_hook(paths, int(ref_id or 0)),
    )
    job_registry.register(
        "autopilot_tick",
        lambda ref_id: str(
            len(
                run_autopilot_tick(
                    paths,
                    rule_id=int(ref_id) if ref_id and int(ref_id) > 0 else None,
                    force=bool(ref_id and int(ref_id) > 0),
                )
            )
        ),
    )
