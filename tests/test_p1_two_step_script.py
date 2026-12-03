"""Real SQLite tests for P1 two-step script planning, hook options, and word budget (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.pipeline.plan_schema import FactCheckResult, ScriptBatch, ShotMapping
from videocreator.pipeline.planner import create_remix_plans
from videocreator.products import create_product
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


def _seed_workspace_with_shots(tmp_path: Path, name: str) -> tuple[Any, int, list[int]]:
    app = create_app(data_dir=tmp_path / name, start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng"))
    pid = create_product(paths.db_file, name="Nồi Chiên Không Dầu", material="Inox 304", facts={})
    shot_ids: list[int] = []
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, 'footage/1.mp4', 'sha_2step_1', 16.0, 1080, 1920, 'portrait', ?, 'analysed')
                """,
                (ws_id, f"[{pid}]"),
            ).lastrowid
            or 0
        )
        descs = [
            "Mở nắp nồi chiên hơi bốc nghi ngút",
            "Đặt khay khoai tây vào giỏ chiên",
            "Khoai tây vàng giòn sau khi lấy ra",
            "Lau sạch lòng nồi chỉ với một khăn giấy",
        ]
        for idx, desc in enumerate(descs):
            sid = int(
                conn.execute(
                    """
                    INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (ftg_id, idx, idx * 4.0, (idx + 1) * 4.0, desc, f"[{pid}]"),
                ).lastrowid
                or 0
            )
            shot_ids.append(sid)
    return paths, ws_id, shot_ids


class _RecordingTwoStepWriter:
    """Handwritten AIProvider recording `(schema, prompt)` and returning caller-defined step-1/step-2 responses."""

    name = "recording_two_step_writer"
    route_kind = "local"

    def __init__(
        self,
        scripts: list[dict[str, Any]],
        mappings_by_title: dict[str, list[dict[str, Any]]],
    ) -> None:
        self._scripts = scripts
        self._mappings_by_title = mappings_by_title
        self.calls: list[tuple[type, str]] = []

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.calls.append((schema, prompt))
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        if schema is ScriptBatch:
            return schema.model_validate({"scripts": self._scripts})
        if schema is ShotMapping:
            cap = {"text": "Nồi chiên gọn sạch mỗi ngày", "hashtags": ["giadung", "bep", "meovat"]}
            chosen_title = ""
            for line in prompt.splitlines():
                if line.startswith("TIÊU ĐỀ KỊCH BẢN:"):
                    chosen_title = line.split(":", 1)[1].strip()
                    break
            shots = self._mappings_by_title[chosen_title]
            return schema.model_validate(
                {
                    "shots": shots,
                    "captions": {p: cap for p in ("facebook", "instagram", "threads", "tiktok")},
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


def test_two_step_script_forces_chosen_hook_saves_options_and_checks_prompts(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "forced_hook")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "demo-result",
                "title": "Khoai chiên giòn không dầu",
                "hook_options": [
                    "Chiên khoai không ngập dầu có giòn không?",
                    "Làm khoai giòn rụm chỉ với một muỗng dầu",
                    "Bỏ ngay chảo dầu bắn tung tóe đi",
                ],
                "chosen_hook": 1,
                "lines": [
                    "Dòng mở đầu khác hẳn do AI viết nhầm",
                    "Xếp đều khay khoai vào giỏ chiên nhanh gọn",
                    "Thành phẩm vàng đều và giòn rụm sau mười phút",
                ],
            }
        ],
        mappings_by_title={
            "Khoai chiên giòn không dầu": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
                {"shot_id": shot_ids[2], "start_s": 8.0, "duration_s": 3.5},
            ]
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    assert [s for s, _p in writer.calls] == [ScriptBatch, ShotMapping, FactCheckResult]

    step1_prompt = writer.calls[0][1]
    step2_prompt = writer.calls[1][1]
    assert "52 từ" in step1_prompt
    assert "shot_id=" not in step1_prompt
    assert "TIÊU ĐỀ KỊCH BẢN: Khoai chiên giòn không dầu" in step2_prompt
    assert "shot_id=" in step2_prompt

    vrow = query_one(paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],))
    assert vrow is not None
    plan = json.loads(vrow["plan_json"])
    assert plan["hook_options"] == [
        "Chiên khoai không ngập dầu có giòn không?",
        "Làm khoai giòn rụm chỉ với một muỗng dầu",
        "Bỏ ngay chảo dầu bắn tung tóe đi",
    ]
    assert plan["chosen_hook"] == 1
    assert plan["shots"][0]["text"] == "Làm khoai giòn rụm chỉ với một muỗng dầu"


def test_word_budget_rejects_overweight_script_without_calling_shot_mapping(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "budget")
    # voice_lang="none", target_duration_s=15 -> budget = 27, max allowed = 27 * 1.15 = 31.05
    overweight_line = " ".join(["từ"] * 35)
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Kịch bản quá dài",
                "hook_options": ["Hook ngắn gọn", "Hook hai", "Hook ba"],
                "chosen_hook": 0,
                "lines": ["Hook ngắn gọn", overweight_line],
            },
            {
                "formula": "problem-solution",
                "title": "Kịch bản vừa ngân sách",
                "hook_options": ["Nồi sạch bóng trong ba giây", "Hook 2", "Hook 3"],
                "chosen_hook": 0,
                "lines": [
                    "Nồi sạch bóng trong ba giây",
                    "Chỉ cần lau nhẹ một lượt khăn giấy",
                ],
            },
        ],
        mappings_by_title={
            "Kịch bản quá dài": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
            ],
            "Kịch bản vừa ngân sách": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[3], "start_s": 12.0, "duration_s": 3.5},
            ],
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=2,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    mapping_prompts = [p for s, p in writer.calls if s is ShotMapping]
    assert len(mapping_prompts) == 1
    assert "TIÊU ĐỀ KỊCH BẢN: Kịch bản vừa ngân sách" in mapping_prompts[0]
    assert "Kịch bản quá dài" not in mapping_prompts[0]

    vrow = query_one(paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],))
    assert vrow is not None
    assert json.loads(vrow["plan_json"])["title"] == "Kịch bản vừa ngân sách"


def test_shot_mapping_length_mismatch_skips_script(tmp_path: Path) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "mismatch")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Kịch bản lệch số shot",
                "hook_options": ["Hook 1", "Hook 2", "Hook 3"],
                "chosen_hook": 0,
                "lines": ["Hook 1", "Thân bài", "Kết bài"],
            }
        ],
        mappings_by_title={
            "Kịch bản lệch số shot": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
            ]
        },
    )

    with pytest.raises(ValueError, match="Không có kịch bản hợp lệ"):
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="vi",
            caption_lang="vi",
            target_duration_s=15.0,
            writer_provider=writer,  # type: ignore[arg-type]
            checker_provider=writer,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )


def test_middle_empty_line_creates_video_with_empty_shot_text(tmp_path: Path) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "empty_line")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "story-emotion",
                "title": "Nhịp chỉ có hình ở giữa",
                "hook_options": ["Mở đầu giữ chân ngay", "Hook B", "Hook C"],
                "chosen_hook": 0,
                "lines": ["Mở đầu giữ chân ngay", "", "Xem ngay thành phẩm giòn tan"],
            }
        ],
        mappings_by_title={
            "Nhịp chỉ có hình ở giữa": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
                {"shot_id": shot_ids[2], "start_s": 8.0, "duration_s": 3.5},
            ]
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    vrow = query_one(paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],))
    assert vrow is not None
    shots = json.loads(vrow["plan_json"])["shots"]
    assert [s["text"] for s in shots] == [
        "Mở đầu giữ chân ngay",
        "",
        "Xem ngay thành phẩm giòn tan",
    ]


def test_word_budget_and_suggested_lines_calculations_in_step1_prompt(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "calc")

    def _run_case(voice_lang: str, trend_analysis: dict[str, Any], sids: list[int]) -> str:
        writer = _RecordingTwoStepWriter(
            scripts=[
                {
                    "formula": "hook-first",
                    "title": "Test thông số",
                    "hook_options": ["Mở đầu ngắn gọn", "Hook 2", "Hook 3"],
                    "chosen_hook": 0,
                    "lines": ["Mở đầu ngắn gọn", "Kết bài ngắn"],
                }
            ],
            mappings_by_title={
                "Test thông số": [
                    {"shot_id": sids[0], "start_s": sids[0] * 0.0, "duration_s": 3.5},
                    {"shot_id": sids[1], "start_s": 0.0, "duration_s": 3.5},
                ]
            },
        )
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang=voice_lang,  # type: ignore[arg-type]
            caption_lang="vi",
            target_duration_s=15.0,
            formula={"formula": "hook-first", "trend_analysis": trend_analysis},
            writer_provider=writer,  # type: ignore[arg-type]
            checker_provider=writer,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )
        return writer.calls[0][1]

    p_none_measured = _run_case("none", {"hook": "h", "cut_pace_s": 3.43}, shot_ids[:2])
    assert "27 từ" in p_none_measured
    assert "khoảng 4 dòng" in p_none_measured

    p_vi_default = _run_case("vi", {"hook": "h"}, shot_ids[2:4])
    assert "52 từ" in p_vi_default
    assert "khoảng 6 dòng" in p_vi_default


def test_batch_shot_mapping_prompts_receive_prior_used_shot_sets(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "batch_shots")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Kịch bản một",
                "hook_options": ["Mở đầu một", "Hook 1b", "Hook 1c"],
                "chosen_hook": 0,
                "lines": ["Mở đầu một", "Thân một"],
            },
            {
                "formula": "demo-result",
                "title": "Kịch bản hai",
                "hook_options": ["Mở đầu hai", "Hook 2b", "Hook 2c"],
                "chosen_hook": 0,
                "lines": ["Mở đầu hai", "Thân hai"],
            },
        ],
        mappings_by_title={
            "Kịch bản một": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
            ],
            "Kịch bản hai": [
                {"shot_id": shot_ids[2], "start_s": 8.0, "duration_s": 3.5},
                {"shot_id": shot_ids[3], "start_s": 12.0, "duration_s": 3.5},
            ],
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=2,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 2
    mapping_prompts = [p for s, p in writer.calls if s is ShotMapping]
    assert len(mapping_prompts) == 2
    assert "Các video đã có và các kịch bản khác trong lô đã dùng những tập shot sau" not in mapping_prompts[0]
    second_prompt = mapping_prompts[1]
    assert "Các video đã có và các kịch bản khác trong lô đã dùng những tập shot sau" in second_prompt
    assert str(sorted(shot_ids[:2])) in second_prompt
    assert "70%" in second_prompt
    assert second_prompt.index("Các video đã có và các kịch bản khác trong lô đã dùng") < second_prompt.index(
        "DANH SÁCH SHOT CÓ THẬT"
    )


def test_rejected_script_does_not_pollute_used_shot_sets_for_next_script(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_shots(tmp_path, "batch_skip")
    overweight = " ".join(["từ"] * 40)
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Bị loại vì quá dài",
                "hook_options": ["Hook ngắn", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Hook ngắn", overweight],
            },
            {
                "formula": "problem-solution",
                "title": "Bị loại vì lệch shot",
                "hook_options": ["Hook nhì", "H2b", "H3b"],
                "chosen_hook": 0,
                "lines": ["Hook nhì", "Dòng 2", "Dòng 3"],
            },
            {
                "formula": "demo-result",
                "title": "Kịch bản hợp lệ",
                "hook_options": ["Hook ba", "H2c", "H3c"],
                "chosen_hook": 0,
                "lines": ["Hook ba", "Kết bài ngắn gọn"],
            },
        ],
        mappings_by_title={
            "Bị loại vì lệch shot": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 4.0, "duration_s": 3.5},
            ],
            "Kịch bản hợp lệ": [
                {"shot_id": shot_ids[2], "start_s": 8.0, "duration_s": 3.5},
                {"shot_id": shot_ids[3], "start_s": 12.0, "duration_s": 3.5},
            ],
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=2,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    mapping_prompts = [p for s, p in writer.calls if s is ShotMapping]
    assert len(mapping_prompts) == 2
    assert "TIÊU ĐỀ KỊCH BẢN: Kịch bản hợp lệ" in mapping_prompts[1]
    assert "Các video đã có và các kịch bản khác trong lô đã dùng" not in mapping_prompts[1]
