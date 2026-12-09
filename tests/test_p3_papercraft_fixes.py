"""Real SQLite + FFmpeg + planner tests for Papercraft P3 fixes: world filtering, paper limits, and required-shot pinning (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.channels import channel_brief, update_channel_profile
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.papercraft.planning import filter_papercraft_shots
from videocreator.papercraft.store import create_papercraft_render, import_papercraft_clip
from videocreator.paths import AppPaths, get_paths
from videocreator.pipeline.asset_resolver import (
    list_suggestion_asset_requests,
    run_resolve_assets_job,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.plan_prompts import _shot_line
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    ScriptBatch,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.pipeline.plan_store import (
    LIBRARY_SHOT_LIMIT,
    load_source_shots,
    with_parsed_lists,
)
from videocreator.pipeline.plan_validate import (
    plan_shot_rule_problems,
    validate_and_normalize_plan,
)
from videocreator.pipeline.planner import create_remix_plans
from videocreator.pipeline.replan import replan_video
from videocreator.redo import redo_video
from videocreator.trends.suggest import _workspace_shot_ids, summarize_shot_library
from videocreator.trends.suggestion_formula import load_suggestion_formula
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


def _insert_suggestion_row(
    db_file: Path,
    *,
    workspace_id: int,
    formula_dict: dict[str, Any],
    content_kind: str = "growth",
    status: str = "accepted",
    text: str = "Ý tưởng thử nghiệm ghim cảnh đã dựng",
) -> int:
    with get_conn(db_file) as conn:
        sug_id = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    text,
                    json.dumps(formula_dict, ensure_ascii=False),
                    status,
                    content_kind,
                ),
            ).lastrowid
            or 0
        )
    return sug_id


def test_enqueue_plan_for_suggestion_persists_required_shots_for_paper_and_text_card(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "req_shots_resolver_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Bạc Ghim Shot", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"papercraft_worlds": ["lantern_street", "vanity_corner"]},
        actor="test",
    )

    sample_mp4 = _synthesize_vertical_mp4(tmp_path / "paper_reuse_req.mp4", duration_s=8.0)
    paper_shot_id = _import_real_paper_shot(
        paths,
        sample_mp4,
        workspace_id=ws_id,
        world="vanity_corner",
        preset="glide",
        mood="golden",
    )
    existing_ftg_shot = _insert_footage_shot(
        paths, workspace_id=ws_id, idx=1, description="Cận cảnh nhẫn bạc S925"
    )

    tc_note = "Thẻ chữ mở đầu: Bạc 925 xỉn màu không phải bạc giả"
    paper_note = "Góc bàn trang điểm bằng giấy ánh vàng ấm tạo nhịp nghỉ tinh tế"
    sug_id = _insert_suggestion_row(
        paths.db_file,
        workspace_id=ws_id,
        formula_dict={
            "formula": "myth-bust-atmosphere",
            "content_kind": "growth",
            "beats": [
                {
                    "role": "hook",
                    "duration_s": 2.5,
                    "visual_source": "text_card",
                    "description": tc_note,
                    "shot_id": None,
                    "product_visible": False,
                },
                {
                    "role": "demo",
                    "duration_s": 3.5,
                    "visual_source": "footage",
                    "description": "Cận cảnh nhẫn bạc S925",
                    "shot_id": existing_ftg_shot,
                    "product_visible": False,
                },
                {
                    "role": "payoff",
                    "duration_s": 4.0,
                    "visual_source": "papercraft",
                    "description": paper_note,
                    "shot_id": None,
                    "product_visible": False,
                    "papercraft_world": "vanity_corner",
                    "papercraft_preset": "glide",
                    "papercraft_mood": "golden",
                },
            ],
        },
    )

    summary = run_resolve_assets_job(paths, sug_id)
    assert "đã xếp tác vụ lập kịch bản" in summary

    reqs = list_suggestion_asset_requests(paths.db_file, sug_id)
    assert len(reqs) == 2
    tc_req, paper_req = reqs[0], reqs[1]
    assert tc_req["status"] == "ready"
    assert tc_req["shot_id"] is not None
    assert paper_req["status"] == "ready"
    assert int(paper_req["shot_id"]) == paper_shot_id

    expected_required = [
        {
            "shot_id": int(tc_req["shot_id"]),
            "beat_index": 0,
            "role": "hook",
            "note": tc_note,
        },
        {
            "shot_id": paper_shot_id,
            "beat_index": 2,
            "role": "payoff",
            "note": paper_note,
        },
    ]

    stored_formula = load_suggestion_formula(paths.db_file, sug_id)
    assert stored_formula is not None
    assert stored_formula["required_shots"] == expected_required

    plan_req_path = paths.work_dir / f"plan_req_{-sug_id}.json"
    assert plan_req_path.exists()
    saved_queue = json.loads(plan_req_path.read_text(encoding="utf-8"))
    assert len(saved_queue) == 1
    assert saved_queue[0]["formula"]["required_shots"] == expected_required


def test_load_source_shots_preserves_required_shot_over_40_limit_and_unchosen_world(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "over_40_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Hơn 40 Shot", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": ["lantern_street"]}, actor="test"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "over40.mp4", duration_s=8.0)
    # Seed 45 high-quality footage shots (> LIBRARY_SHOT_LIMIT = 40)
    for idx in range(1, 46):
        sid = _insert_footage_shot(
            paths,
            workspace_id=ws_id,
            idx=idx,
            description=f"Cảnh quay trang sức bạc số {idx}",
        )
        with get_conn(paths.db_file) as conn:
            conn.execute("UPDATE shots SET quality = 9 WHERE id = ?", (sid,))

    # Import a papercraft shot from an unchosen world ('countryside', quality = 4)
    unchosen_paper_sid = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="countryside", preset="rise", mood="day"
    )

    without_pin = load_source_shots(paths, None, workspace_id=ws_id)
    assert len(without_pin) == LIBRARY_SHOT_LIMIT
    assert unchosen_paper_sid not in {int(s["id"]) for s in without_pin}

    with_pin = load_source_shots(
        paths,
        None,
        workspace_id=ws_id,
        required_shot_ids=[unchosen_paper_sid],
    )
    assert len(with_pin) == LIBRARY_SHOT_LIMIT
    assert unchosen_paper_sid in {int(s["id"]) for s in with_pin}


def test_create_remix_plans_enforces_required_shots_with_retry_and_d9_error(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "req_planner_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Planner Bắt Buộc Shot", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": ["vanity_corner"]}, actor="test"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "req_plan.mp4", duration_s=8.0)
    s_open = _insert_footage_shot(paths, workspace_id=ws_id, idx=1, description="Mở đầu nhẫn bạc")
    s_mid = _insert_footage_shot(paths, workspace_id=ws_id, idx=2, description="Lau bạc bằng khăn mềm")
    s_end = _insert_footage_shot(paths, workspace_id=ws_id, idx=3, description="Hộp đựng trang sức bạc")
    _insert_footage_shot(paths, workspace_id=ws_id, idx=4, description="Dây chuyền bạc S925")
    _insert_footage_shot(paths, workspace_id=ws_id, idx=5, description="Bông tai bạc thanh lịch")
    req_paper = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="vanity_corner", preset="glide", mood="golden"
    )

    req_note = "Góc bàn trang điểm bằng giấy ánh vàng hoàng hôn"
    formula_payload = {
        "formula": "hook-demo-atmosphere",
        "content_kind": "growth",
        "required_shots": [
            {
                "shot_id": req_paper,
                "beat_index": 2,
                "role": "payoff",
                "note": req_note,
            }
        ],
    }
    sug_pass = _insert_suggestion_row(
        paths.db_file, workspace_id=ws_id, formula_dict=formula_payload
    )

    script_item = {
        "formula": "hook-demo-atmosphere",
        "title": "Bí quyết giữ bạc luôn sáng",
        "hook_options": [
            "Vì sao bạc S925 đeo lâu lại sẫm màu?",
            "Một thói quen nhỏ giữ bạc sáng lâu",
            "Đừng cất trang sức bạc khi còn ẩm",
        ],
        "chosen_hook": 0,
        "lines": [
            "Vì sao bạc S925 đeo lâu lại sẫm màu?",
            "Chỉ cần lau nhẹ sau mỗi lần đeo mỗi ngày",
            "Góc bàn trang điểm ấm áp nâng niu món trang sức",
        ],
    }

    # Case A: 1st attempt omits req_paper -> retry prompt reports missing shot -> 2nd attempt includes req_paper -> succeeds
    writer_ok = _SequentialTwoStepWriter(
        scripts=[script_item],
        mapping_attempts=[
            [
                {"shot_id": s_open, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_mid, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_end, "start_s": 0.0, "duration_s": 3.0},
            ],
            [
                {"shot_id": s_open, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_mid, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": req_paper, "start_s": 0.0, "duration_s": 3.5},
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
        formula=formula_payload,
        suggestion_id=sug_pass,
        writer_provider=writer_ok,  # type: ignore[arg-type]
        checker_provider=writer_ok,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    assert len(writer_ok.step2_prompts) == 2
    assert (
        "SHOT BẮT BUỘC (cảnh đã dựng riêng cho video này, mỗi shot phải dùng ít nhất 1 lần, ở dòng có nội dung hợp với nhịp của nó):"
        in writer_ok.step2_prompts[0]
    )
    assert (
        f"- shot_id={req_paper} — nhịp 2 (payoff): {req_note}"
        in writer_ok.step2_prompts[0]
    )
    assert (
        "6. Mỗi `shot_id` trong khối SHOT BẮT BUỘC ở trên phải xuất hiện ít nhất một lần trong `shots`."
        in writer_ok.step2_prompts[0]
    )
    assert (
        f"LẦN TRƯỚC SAI: thiếu shot bắt buộc #{req_paper}."
        in writer_ok.step2_prompts[1]
    )

    saved_plan = json.loads(
        str(
            query_one(
                paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],)
            )["plan_json"]  # type: ignore[index]
        )
    )
    assert [s["shot_id"] for s in saved_plan["shots"]] == [s_open, s_mid, req_paper]

    # Case B: both attempts omit req_paper -> 0 videos created, exact D9 ValueError
    sug_fail = _insert_suggestion_row(
        paths.db_file, workspace_id=ws_id, formula_dict=formula_payload
    )
    writer_fail = _SequentialTwoStepWriter(
        scripts=[script_item],
        mapping_attempts=[
            [
                {"shot_id": s_open, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_mid, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_end, "start_s": 0.0, "duration_s": 3.0},
            ],
            [
                {"shot_id": s_open, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_end, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s_mid, "start_s": 0.0, "duration_s": 3.0},
            ],
        ],
    )
    expected_msg = (
        "AI dựng kịch bản không dùng đúng các cảnh đã tạo riêng cho ý tưởng này "
        f"(thiếu shot bắt buộc #{req_paper}). Hãy bấm dựng lại."
    )
    with pytest.raises(ValueError) as exc_info:
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="vi",
            caption_lang="vi",
            target_duration_s=10.0,
            formula=formula_payload,
            suggestion_id=sug_fail,
            writer_provider=writer_fail,  # type: ignore[arg-type]
            checker_provider=writer_fail,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )
    assert str(exc_info.value) == expected_msg
    assert len(writer_fail.step2_prompts) == 2
    fail_vids = query_all(
        paths.db_file, "SELECT id FROM videos WHERE suggestion_id = ?", (sug_fail,)
    )
    assert fail_vids == []


def test_replan_video_preserves_required_shots_block_in_step2_prompt(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "replan_req_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Dựng Lại Ghim Shot", content_policy="full_ai"
    )
    update_channel_profile(
        paths.db_file, ws_id, {"papercraft_worlds": ["vanity_corner"]}, actor="test"
    )

    mp4 = _synthesize_vertical_mp4(tmp_path / "replan_paper.mp4", duration_s=8.0)
    s1 = _insert_footage_shot(paths, workspace_id=ws_id, idx=1, description="Nhẫn bạc mở đầu")
    s2 = _insert_footage_shot(paths, workspace_id=ws_id, idx=2, description="Dây chuyền bạc S925")
    s3 = _insert_footage_shot(paths, workspace_id=ws_id, idx=3, description="Khăn đánh bóng bạc")
    s4 = _insert_footage_shot(paths, workspace_id=ws_id, idx=4, description="Hộp gỗ lót nhung")
    req_paper = _import_real_paper_shot(
        paths, mp4, workspace_id=ws_id, world="vanity_corner", preset="glide", mood="golden"
    )

    req_note = "Cảnh giấy góc bàn trang điểm giữ suốt luồng dựng lại"
    formula_payload = {
        "formula": "hook-story-payoff",
        "content_kind": "growth",
        "required_shots": [
            {
                "shot_id": req_paper,
                "beat_index": 2,
                "role": "payoff",
                "note": req_note,
            }
        ],
    }
    sug_id = _insert_suggestion_row(
        paths.db_file, workspace_id=ws_id, formula_dict=formula_payload
    )

    first_writer = _SequentialTwoStepWriter(
        scripts=[
            {
                "formula": "hook-story-payoff",
                "title": "Bản dựng đầu tiên",
                "hook_options": [
                    "Cách giữ trang sức bạc sáng đẹp tại nhà",
                    "Một mẹo nhỏ giúp bạc S925 bền màu",
                    "Đừng quên bước này khi cất bạc 925",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Cách giữ trang sức bạc sáng đẹp tại nhà",
                    "Lau khô mồ hôi trước khi cất vào hộp kín",
                    "Góc bàn trang điểm ấm áp mỗi buổi tối",
                ],
            }
        ],
        mapping_attempts=[
            [
                {"shot_id": s1, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s2, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": req_paper, "start_s": 0.0, "duration_s": 3.5},
            ]
        ],
    )
    orig_vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        formula=formula_payload,
        suggestion_id=sug_id,
        writer_provider=first_writer,  # type: ignore[arg-type]
        checker_provider=first_writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(orig_vids) == 1

    replacement_vid = redo_video(paths.db_file, orig_vids[0])
    assert replacement_vid is not None

    # Replan uses disjoint non-required shots (s3, s4 + req_paper) so Jaccard <= 0.70 (1/5 = 0.20)
    replan_writer = _SequentialTwoStepWriter(
        scripts=[
            {
                "formula": "problem-solution-atmosphere",
                "title": "Bản dựng lại mới",
                "hook_options": [
                    "Bạc 925 xỉn màu xử lý thế nào cho đúng?",
                    "Mẹo lau sáng bạc S925 chỉ trong một phút",
                    "Bí quyết cất giữ trang sức bạc không ố",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Bạc 925 xỉn màu xử lý thế nào cho đúng?",
                    "Dùng khăn chuyên dụng lau nhẹ theo chiều dọc",
                    "Đặt lại vào góc bàn trang điểm khô thoáng",
                ],
            }
        ],
        mapping_attempts=[
            [
                {"shot_id": s3, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s4, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": req_paper, "start_s": 0.0, "duration_s": 3.5},
            ]
        ],
    )
    msg = replan_video(
        paths,
        replacement_vid,
        writer_provider=replan_writer,  # type: ignore[arg-type]
        checker_provider=replan_writer,  # type: ignore[arg-type]
    )
    assert msg == f"Replanned video #{replacement_vid}"
    assert len(replan_writer.step2_prompts) == 1
    assert (
        "SHOT BẮT BUỘC (cảnh đã dựng riêng cho video này, mỗi shot phải dùng ít nhất 1 lần, ở dòng có nội dung hợp với nhịp của nó):"
        in replan_writer.step2_prompts[0]
    )
    assert (
        f"- shot_id={req_paper} — nhịp 2 (payoff): {req_note}"
        in replan_writer.step2_prompts[0]
    )

    replanned_row = query_one(
        paths.db_file, "SELECT status, plan_json FROM videos WHERE id = ?", (replacement_vid,)
    )
    assert replanned_row is not None
    assert replanned_row["status"] == "planned"
    replanned_shots = json.loads(str(replanned_row["plan_json"]))["shots"]
    assert [s["shot_id"] for s in replanned_shots] == [s3, s4, req_paper]


def test_legacy_suggestion_without_required_shots_keeps_exact_step2_prompt_string(
    tmp_path: Path,
) -> None:
    paths = get_paths(tmp_path / "legacy_prompt_p3_fix")
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file, name="Kênh Dữ Liệu Cũ", content_policy="strict_footage"
    )

    s1 = _insert_footage_shot(paths, workspace_id=ws_id, idx=1, description="Nhẫn bạc trơn S925")
    s2 = _insert_footage_shot(paths, workspace_id=ws_id, idx=2, description="Hộp đựng trang sức")
    legacy_sug_id = _insert_suggestion_row(
        paths.db_file,
        workspace_id=ws_id,
        formula_dict={"formula": "hook-first", "content_kind": "growth"},
    )

    writer = _SequentialTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Mẹo bảo quản bạc trơn",
                "hook_options": [
                    "Giữ nhẫn bạc S925 sáng bóng mỗi ngày",
                    "Vì sao nên lau bạc sau khi đeo?",
                    "Một thói quen tốt cho trang sức bạc",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Giữ nhẫn bạc S925 sáng bóng mỗi ngày",
                    "Cất vào hộp kín khi không sử dụng",
                ],
            }
        ],
        mapping_attempts=[
            [
                {"shot_id": s1, "start_s": 0.0, "duration_s": 3.0},
                {"shot_id": s2, "start_s": 0.0, "duration_s": 3.0},
            ]
        ],
    )
    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=6.0,
        suggestion_id=legacy_sug_id,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    assert len(writer.step2_prompts) == 1

    loaded_shots = [
        with_parsed_lists(r)
        for r in load_source_shots(paths, None, workspace_id=ws_id)
    ]
    ch_brief = channel_brief(paths.db_file, ws_id)
    expected_legacy_prompt = (
        f"Hãy chọn shot phù hợp cho kịch bản dưới đây của {ch_brief} và viết 4 bộ caption.\n"
        "TIÊU ĐỀ KỊCH BẢN: Mẹo bảo quản bạc trơn\n"
        "CÔNG THỨC DỰNG: hook-first\n"
        "- Thời lượng mục tiêu: khoảng 6 giây.\n"
        "- Ngôn ngữ 4 bộ caption (Facebook, Instagram, Threads, TikTok): Tiếng Việt.\n"
        "- Phải trả đúng 2 shot trong `shots` theo đúng thứ tự các dòng lời bên dưới.\n"
        "- Thời lượng mỗi shot (`duration_s`) đủ để đọc dòng tương ứng (khoảng `số từ / 3.5` giây, tối thiểu 0.7s), tổng thời lượng khoảng 6 giây.\n"
        "\nCÁC DÒNG LỜI CỦA KỊCH BẢN:\n"
        "- Dòng 0 (8 từ): Giữ nhẫn bạc S925 sáng bóng mỗi ngày\n"
        "- Dòng 1 (8 từ): Cất vào hộp kín khi không sử dụng"
        "\n\nDANH SÁCH SHOT CÓ THẬT (CHỈ ĐƯỢC CHỌN shot_id TRONG DANH SÁCH NÀY):\n"
        + "\n".join(_shot_line(s) for s in loaded_shots)
        + "\n\nQUY TẮC BẮT BUỘC (BR-PRD-04..05, BR-CAP-01, FR-PLN-02):\n"
        "1. Chỉ dùng `shot_id` có trong danh sách trên; `start_s` và `duration_s` phải nằm trong phạm vi của shot đó (`duration_s >= 0.7`).\n"
        "2. Tuyệt đối KHÔNG tự bịa chất liệu, thành phần, kích thước, trọng lượng, giá tiền hay công dụng cụ thể không kiểm chứng được.\n"
        "3. Trả về đủ 4 caption riêng biệt: `facebook` (3-5 hashtag), `instagram` (3-8 hashtag), `threads` (<=500 ký tự, tối đa 1 hashtag), `tiktok` (3-6 hashtag).\n"
        "4. Kịch bản chỉ dùng shot của MỘT sản phẩm (được thêm shot 'Không gắn sản phẩm'), trừ khi `formula` chứa `collection` hoặc `suu-tap`.\n"
        "5. Không đặt cùng một `shot_id` ở hai dòng liền nhau, trừ khi đoạn sau bắt đầu từ chỗ đoạn trước kết thúc (không chiếu lại cùng một đoạn). Nếu phải dùng lại shot vì kho ít, hãy xen một shot khác vào giữa."
    )
    assert writer.step2_prompts[0] == expected_legacy_prompt

