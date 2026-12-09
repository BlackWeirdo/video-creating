"""Real SQLite + FFmpeg + planner tests for Papercraft P3 fixes: world filtering, paper limits, and required-shot pinning (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, migrate, query_one
from videocreator.papercraft.planning import filter_papercraft_shots
from videocreator.papercraft.store import create_papercraft_render, import_papercraft_clip
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    ScriptBatch,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.pipeline.plan_store import load_source_shots, with_parsed_lists
from videocreator.pipeline.plan_validate import (
    plan_shot_rule_problems,
    validate_and_normalize_plan,
)
from videocreator.pipeline.planner import create_remix_plans
from videocreator.trends.suggest import _workspace_shot_ids, summarize_shot_library
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


def _synthesize_vertical_mp4(dest: Path, *, duration_s: float = 8.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=#cdb693:s=1080x1920:r=30:d={duration_s}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            str(dest),
        ]
    )
    return dest


def _import_real_paper_shot(
    paths: AppPaths,
    mp4_path: Path,
    *,
    workspace_id: int,
    world: str,
    preset: str = "rise",
    mood: str = "day",
) -> int:
    render_row = create_papercraft_render(
        paths.db_file,
        workspace_id=workspace_id,
        world=world,
        preset=preset,
        mood=mood,
        duration_s=8.0,
    )
    _asset_id, shot_id = import_papercraft_clip(
        paths,
        render_row,
        mp4_path,
        gpu_renderer="ANGLE D3D11",
        render_s=40.0,
    )
    return shot_id


def _insert_footage_shot(
    paths: AppPaths,
    *,
    workspace_id: int,
    idx: int,
    description: str,
) -> int:
    rel = f"footage/ws{workspace_id}_f{idx}.mp4"
    _synthesize_vertical_mp4(paths.media_dir / rel, duration_s=5.0)
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, ?, ?, 5.0, 1080, 1920, 'portrait', '[]', 'analysed')
                """,
                (workspace_id, rel, f"sha_p3fix_{workspace_id}_{idx}"),
            ).lastrowid
            or 0
        )
        shot_id = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json, quality)
                VALUES (?, 0, 0.0, 5.0, ?, 0, '[]', 4)
                """,
                (ftg_id, description),
            ).lastrowid
            or 0
        )
    return shot_id


def _sample_captions() -> PlatformCaptions:
    cap = PlatformCaption(
        text="Bí quyết trang sức bạc S925 tinh tế",
        hashtags=["bac925", "trangsuc", "meohay"],
    )
    return PlatformCaptions(
        facebook=cap,
        instagram=cap,
        threads=PlatformCaption(text="Bí quyết trang sức bạc S925", hashtags=["bac925"]),
        tiktok=cap,
    )


class _SequentialTwoStepWriter:
    """Deterministic in-process AIProvider recording `(schema, prompt)` and returning queued step-2 responses."""

    name = "sequential_two_step_writer"
    route_kind = "local"

    def __init__(
        self,
        scripts: list[dict[str, Any]],
        mapping_attempts: list[list[dict[str, Any]]],
    ) -> None:
        self._scripts = scripts
        self._mapping_attempts = list(mapping_attempts)
        self.calls: list[tuple[type, str]] = []
        self.step2_prompts: list[str] = []

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.calls.append((schema, prompt))
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        if schema is ScriptBatch:
            return schema.model_validate({"scripts": self._scripts})
        if schema is ShotMapping:
            self.step2_prompts.append(prompt)
            shots = self._mapping_attempts.pop(0)
            cap = {
                "text": "Bí quyết trang sức bạc S925 tinh tế",
                "hashtags": ["bac925", "trangsuc", "meohay"],
            }
            return schema.model_validate(
                {
                    "shots": shots,
                    "captions": {
                        "facebook": cap,
                        "instagram": cap,
                        "threads": {"text": "Bí quyết bạc S925", "hashtags": ["bac925"]},
                        "tiktok": cap,
                    },
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


def test_filter_papercraft_shots_pure_rules() -> None:
    rows = [
        {"id": 1, "asset_source": None, "papercraft_world": None, "label": "footage"},
        {"id": 2, "asset_source": "muse", "papercraft_world": None, "label": "muse"},
        {
            "id": 3,
            "asset_source": "papercraft",
            "papercraft_world": "countryside",
            "label": "paper_countryside",
        },
        {
            "id": 4,
            "asset_source": "papercraft",
            "papercraft_world": "lantern_street",
            "label": "paper_lantern",
        },
        {
            "id": 5,
            "asset_source": "papercraft",
            "papercraft_world": "gift_shop",
            "label": "paper_gift",
        },
    ]

    # Empty allowed_worlds keeps everything in original order
    kept_all = filter_papercraft_shots(rows, [])
    assert [r["id"] for r in kept_all] == [1, 2, 3, 4, 5]

    # Non-empty allowed_worlds drops unchosen papercraft worlds while keeping non-paper rows
    kept_filtered = filter_papercraft_shots(rows, ["lantern_street"])
    assert [r["id"] for r in kept_filtered] == [1, 2, 4]

    # keep_ids preserves explicitly pinned shots even if their world was unchosen
    kept_with_pin = filter_papercraft_shots(rows, ["lantern_street"], keep_ids={3})
    assert [r["id"] for r in kept_with_pin] == [1, 2, 3, 4]


def test_channel_world_filtering_across_summarize_workspace_ids_and_load_source_shots(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "filter_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Trang Sức Bạc", content_policy="full_ai"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "paper.mp4", duration_s=8.0)
    ftg_shot = _insert_footage_shot(
        paths, workspace_id=ws_id, idx=1, description="Cận cảnh nhẫn bạc S925"
    )
    countryside_shot = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="countryside", preset="rise", mood="day"
    )
    lantern_shot = _import_real_paper_shot(
        paths,
        mp4,
        workspace_id=ws_id,
        world="lantern_street",
        preset="glide",
        mood="night",
    )

    # 1. Select only lantern_street -> countryside is excluded across all 3 functions
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": ["lantern_street"]}, actor="test"
    )

    summary_ids = {int(s["id"]) for s in summarize_shot_library(paths.db_file, ws_id)["shots"]}
    ws_ids = _workspace_shot_ids(paths.db_file, ws_id)
    loaded_ids = {int(s["id"]) for s in load_source_shots(paths, None, workspace_id=ws_id)}

    for id_set in (summary_ids, ws_ids, loaded_ids):
        assert ftg_shot in id_set
        assert lantern_shot in id_set
        assert countryside_shot not in id_set

    # 2. Disable auto papercraft ([]) -> all 3 functions include both paper worlds (D3)
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": []}, actor="test"
    )

    summary_off = {int(s["id"]) for s in summarize_shot_library(paths.db_file, ws_id)["shots"]}
    ws_off = _workspace_shot_ids(paths.db_file, ws_id)
    loaded_off = {int(s["id"]) for s in load_source_shots(paths, None, workspace_id=ws_id)}

    for id_set in (summary_off, ws_off, loaded_off):
        assert ftg_shot in id_set
        assert lantern_shot in id_set
        assert countryside_shot in id_set


def test_plan_shot_rule_problems_and_validator_papercraft_limits(tmp_path: Path) -> None:
    paths = get_paths(tmp_path / "limits_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Giới Hạn Cảnh Giấy", content_policy="full_ai"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "paper_lim.mp4", duration_s=8.0)
    s_open = _insert_footage_shot(paths, workspace_id=ws_id, idx=1, description="Mở đầu bạc 925")
    s_mid = _insert_footage_shot(paths, workspace_id=ws_id, idx=2, description="Giữa video")
    s_end = _insert_footage_shot(paths, workspace_id=ws_id, idx=3, description="Kết video")
    p1 = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="lantern_street", preset="glide", mood="night"
    )
    p2 = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="gift_shop", preset="glide", mood="day"
    )
    p3 = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="vanity_corner", preset="glide", mood="golden"
    )

    loaded = [with_parsed_lists(r) for r in load_source_shots(paths, None, workspace_id=ws_id)]
    shot_map = {int(s["id"]): s for s in loaded}

    # (a) Paper shot at index 0 -> error
    probs_open = plan_shot_rule_problems([p1, s_mid], shot_map, papercraft_limits=True)
    assert probs_open == [f"shot giấy #{p1} không được ở dòng 0"]

    # (b) 3 separate paper segments -> error
    probs_three = plan_shot_rule_problems(
        [s_open, p1, s_mid, p2, s_end, p3], shot_map, papercraft_limits=True
    )
    assert probs_three == ["dùng 3 đoạn cảnh giấy, tối đa 2"]

    # (c) Same paper shot on 2 consecutive lines counts as 1 segment (plus p2 = 2 segments total -> OK)
    probs_consecutive = plan_shot_rule_problems(
        [s_open, p1, p1, s_mid, p2, s_end], shot_map, papercraft_limits=True
    )
    assert probs_consecutive == []

    # Validator enforces papercraft_limits=True even when allow_broll_hook & allow_unlimited_broll are True
    plan_paper_at_zero = VideoPlanItem(
        formula="hook-first",
        title="Thử giấy ở dòng 0",
        shots=[
            PlannedShot(shot_id=p1, start_s=0.0, duration_s=3.0, text="Mở đầu"),
            PlannedShot(shot_id=s_mid, start_s=0.0, duration_s=3.0, text="Thân bài"),
        ],
        captions=_sample_captions(),
    )
    with pytest.raises(ValueError, match=f"shot giấy #{p1} không được ở dòng 0"):
        validate_and_normalize_plan(
            plan_paper_at_zero,
            shot_map=shot_map,
            product_map={},
            voice_lang="vi",
            caption_lang="vi",
            target_duration_s=6.0,
            allow_broll_hook=True,
            allow_unlimited_broll=True,
            papercraft_limits=True,
        )

    # (d) With papercraft_limits=False, existing behavior is preserved (allowed when allow_broll_hook=True)
    norm_legacy = validate_and_normalize_plan(
        plan_paper_at_zero,
        shot_map=shot_map,
        product_map={},
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=6.0,
        allow_broll_hook=True,
        allow_unlimited_broll=True,
        papercraft_limits=False,
    )
    assert norm_legacy["shots"][0]["shot_id"] == p1

    # Consecutive non-overlapping windows of the same paper shot pass validate_and_normalize_plan with papercraft_limits=True
    plan_consecutive_ok = VideoPlanItem(
        formula="hook-first",
        title="Hai dòng nối tiếp cùng shot giấy",
        shots=[
            PlannedShot(shot_id=s_open, start_s=0.0, duration_s=2.5, text="Mở đầu"),
            PlannedShot(shot_id=p1, start_s=0.0, duration_s=2.5, text="Đoạn 1a"),
            PlannedShot(shot_id=p1, start_s=3.0, duration_s=2.5, text="Đoạn 1b"),
            PlannedShot(shot_id=s_mid, start_s=0.0, duration_s=2.5, text="Chuyển ý"),
            PlannedShot(shot_id=p2, start_s=0.0, duration_s=2.5, text="Đoạn giấy thứ 2"),
        ],
        captions=_sample_captions(),
    )
    norm_ok = validate_and_normalize_plan(
        plan_consecutive_ok,
        shot_map=shot_map,
        product_map={},
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=12.5,
        allow_broll_hook=True,
        allow_unlimited_broll=True,
        papercraft_limits=True,
    )
    assert [s["shot_id"] for s in norm_ok["shots"]] == [s_open, p1, p1, s_mid, p2]


def test_create_remix_plans_includes_rule_7_and_retries_once_when_paper_placed_at_opening(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "planner_retry_paper_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Bạc Thử Lại Bước 2", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": ["lantern_street"]}, actor="test"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "paper_retry.mp4", duration_s=8.0)
    s_hook = _insert_footage_shot(paths, workspace_id=ws_id, idx=1, description="Cận cảnh nhẫn bạc")
    s_cta = _insert_footage_shot(paths, workspace_id=ws_id, idx=2, description="Hộp nhung bạc 925")
    s_paper = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="lantern_street", preset="glide", mood="night"
    )

    writer = _SequentialTwoStepWriter(
        scripts=[
            {
                "formula": "hook-atmosphere-cta",
                "title": "Phố đèn lồng và ánh bạc",
                "hook_options": [
                    "Bạc S925 giữ sáng thế nào qua năm tháng?",
                    "Một bí quyết nhỏ giúp bạc luôn lấp lánh",
                    "Đừng bỏ qua mẹo giữ trang sức bạc này",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Bạc S925 giữ sáng thế nào qua năm tháng?",
                    "Khoảnh khắc lắng lại dưới ánh đèn lồng phố cổ",
                    "Theo dõi kênh để xem thêm mẹo bảo quản bạc",
                ],
            }
        ],
        mapping_attempts=[
            # Attempt 1: puts paper shot at line 0 (invalid under papercraft_limits)
            [
                {"shot_id": s_paper, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_hook, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_cta, "start_s": 0.0, "duration_s": 3.0},
            ],
            # Attempt 2 (retry): moves paper shot to line 1
            [
                {"shot_id": s_hook, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_paper, "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": s_cta, "start_s": 0.0, "duration_s": 3.0},
            ],
        ],
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        formula={"content_kind": "growth"},
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    assert len(writer.step2_prompts) == 2
    assert "7. Shot có tag `papercraft` không được đặt ở dòng 0" in writer.step2_prompts[0]
    assert f"LẦN TRƯỚC SAI: shot giấy #{s_paper} không được ở dòng 0." in writer.step2_prompts[1]

    vrow = query_one(paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],))
    assert vrow is not None
    saved_shots = json.loads(str(vrow["plan_json"]))["shots"]
    assert [s["shot_id"] for s in saved_shots] == [s_hook, s_paper, s_cta]
    assert saved_shots[0]["shot_id"] != s_paper
