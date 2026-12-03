"""Real SQLite tests for L9: passing recent existing shot sets to `build_shot_mapping_prompt` and surfacing FR-PLN-03 duplicate rejections (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.app import create_app
from videocreator.db import get_conn
from videocreator.pipeline.plan_schema import FactCheckResult, ScriptBatch, ShotMapping
from videocreator.pipeline.planner import create_remix_plans
from videocreator.products import create_product
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class _RecordingTwoStepWriter:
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
            cap = {"text": "Trang sức bạc S925 tinh tế", "hashtags": ["bac925", "trangsuc"]}
            chosen_title = ""
            for line in prompt.splitlines():
                if line.startswith("TIÊU ĐỀ KỊCH BẢN:"):
                    chosen_title = line.split(":", 1)[1].strip()
                    break
            return schema.model_validate(
                {
                    "shots": self._mappings_by_title[chosen_title],
                    "captions": {p: cap for p in ("facebook", "instagram", "threads", "tiktok")},
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


def _seed_library(tmp_path: Path, name: str, *, num_shots: int) -> tuple[Any, int, list[int]]:
    app = create_app(data_dir=tmp_path / name, start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Phụ Kiện", niche="Trang sức"))
    pid = create_product(paths.db_file, name="Nhẫn Bạc S925", material="Bạc 925", facts={})
    shot_ids: list[int] = []
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, 'footage/lib.mp4', ?, ?, 1080, 1920, 'portrait', ?, 'analysed')
                """,
                (ws_id, f"sha_{name}", float(num_shots * 4), f"[{pid}]"),
            ).lastrowid
            or 0
        )
        for idx in range(num_shots):
            sid = int(
                conn.execute(
                    """
                    INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                    VALUES (?, ?, 0.0, 4.0, ?, 1, ?)
                    """,
                    (ftg_id, idx, f"Cảnh #{idx + 1} kho bạc S925", f"[{pid}]"),
                ).lastrowid
                or 0
            )
            shot_ids.append(sid)
    return paths, ws_id, shot_ids


def _insert_video_with_shots(paths: Any, ws_id: int, status: str, shot_pair: list[int], idx: int) -> int:
    plan_json = json.dumps(
        {
            "formula": f"fmt-{idx}",
            "shots": [
                {"shot_id": sid, "start_s": 0.0, "duration_s": 3.0, "text": f"Line {k}"}
                for k, sid in enumerate(shot_pair)
            ],
        }
    )
    with get_conn(paths.db_file) as conn:
        return int(
            conn.execute(
                "INSERT INTO videos (workspace_id, status, plan_json, captions_json) VALUES (?, ?, ?, '{}')",
                (ws_id, status, plan_json),
            ).lastrowid
            or 0
        )


def test_prompt_includes_only_live_video_shot_sets_and_ignores_rejected_or_superseded(
    tmp_path: Path,
) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "live_only", num_shots=8)
    _insert_video_with_shots(paths, ws_id, "planned", [sids[0], sids[1]], 1)
    _insert_video_with_shots(paths, ws_id, "pending_approval", [sids[2], sids[3]], 2)
    _insert_video_with_shots(paths, ws_id, "rejected", [sids[4], sids[5]], 3)
    _insert_video_with_shots(paths, ws_id, "superseded", [sids[6], sids[7]], 4)

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Video mới sạch",
                "hook_options": ["Nhẫn bạc S925 nổi bật", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Nhẫn bạc S925 nổi bật", "Thiết kế tối giản hằng ngày"],
            }
        ],
        mappings_by_title={
            "Video mới sạch": [
                {"shot_id": sids[4], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": sids[6], "start_s": 0.0, "duration_s": 3.5},
            ]
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    mapping_prompt = next(p for s, p in writer.calls if s is ShotMapping)
    assert "Các video đã có và các kịch bản khác trong lô đã dùng những tập shot sau:" in mapping_prompt
    assert str(sorted([sids[0], sids[1]])) in mapping_prompt
    assert str(sorted([sids[2], sids[3]])) in mapping_prompt
    assert str(sorted([sids[4], sids[5]])) not in mapping_prompt
    assert str(sorted([sids[6], sids[7]])) not in mapping_prompt


def test_prompt_caps_prior_shot_sets_to_five_highest_id_live_videos(tmp_path: Path) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "cap_5", num_shots=16)
    sets_by_idx = [[sids[2 * k], sids[2 * k + 1]] for k in range(7)]
    for k, sp in enumerate(sets_by_idx):
        _insert_video_with_shots(paths, ws_id, "planned", sp, k + 1)

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "demo-result",
                "title": "Chọn 2 shot mới",
                "hook_options": ["Hook cap 5", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Hook cap 5", "Kết ngắn"],
            }
        ],
        mappings_by_title={
            "Chọn 2 shot mới": [
                {"shot_id": sids[14], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": sids[15], "start_s": 0.0, "duration_s": 3.5},
            ]
        },
    )

    create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    mapping_prompt = next(p for s, p in writer.calls if s is ShotMapping)
    for older in sets_by_idx[:2]:
        assert str(sorted(older)) not in mapping_prompt
    for newest in sets_by_idx[2:]:
        assert str(sorted(newest)) in mapping_prompt


def test_empty_db_single_plan_omits_prior_sets_block(tmp_path: Path) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "empty_db", num_shots=6)
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Chưa có video nào",
                "hook_options": ["Hook đầu tiên", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Hook đầu tiên", "Nội dung hai"],
            }
        ],
        mappings_by_title={
            "Chưa có video nào": [
                {"shot_id": sids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": sids[1], "start_s": 0.0, "duration_s": 3.5},
            ]
        },
    )

    create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    mapping_prompt = next(p for s, p in writer.calls if s is ShotMapping)
    assert "Các video đã có và các kịch bản khác trong lô đã dùng" not in mapping_prompt


def test_batch_count_2_second_prompt_combines_live_video_and_first_script_sets(
    tmp_path: Path,
) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "batch_2", num_shots=6)
    live_pair = [sids[0], sids[1]]
    batch1_pair = [sids[2], sids[3]]
    batch2_pair = [sids[4], sids[5]]
    _insert_video_with_shots(paths, ws_id, "planned", live_pair, 1)

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "f1",
                "title": "Lô một",
                "hook_options": ["Mở một", "H1b", "H1c"],
                "chosen_hook": 0,
                "lines": ["Mở một", "Thân một"],
            },
            {
                "formula": "f2",
                "title": "Lô hai",
                "hook_options": ["Mở hai", "H2b", "H2c"],
                "chosen_hook": 0,
                "lines": ["Mở hai", "Thân hai"],
            },
        ],
        mappings_by_title={
            "Lô một": [
                {"shot_id": batch1_pair[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": batch1_pair[1], "start_s": 0.0, "duration_s": 3.5},
            ],
            "Lô hai": [
                {"shot_id": batch2_pair[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": batch2_pair[1], "start_s": 0.0, "duration_s": 3.5},
            ],
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=2,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=10.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 2
    mapping_prompts = [p for s, p in writer.calls if s is ShotMapping]
    assert len(mapping_prompts) == 2
    assert str(sorted(live_pair)) in mapping_prompts[0]
    assert str(sorted(batch1_pair)) not in mapping_prompts[0]
    assert str(sorted(live_pair)) in mapping_prompts[1]
    assert str(sorted(batch1_pair)) in mapping_prompts[1]


def test_all_candidates_rejected_for_jaccard_raises_fr_pln_03_message(tmp_path: Path) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "jaccard_fail", num_shots=6)
    dup_pair = [sids[0], sids[1], sids[2]]
    _insert_video_with_shots(paths, ws_id, "planned", dup_pair, 1)

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Trùng hoàn toàn",
                "hook_options": ["Hook trùng", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Hook trùng", "Thân hai", "Kết ba"],
            }
        ],
        mappings_by_title={
            "Trùng hoàn toàn": [
                {"shot_id": sid, "start_s": 0.0, "duration_s": 3.0} for sid in dup_pair
            ]
        },
    )

    with pytest.raises(ValueError) as exc_info:
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="vi",
            caption_lang="vi",
            target_duration_s=10.0,
            writer_provider=writer,  # type: ignore[arg-type]
            checker_provider=writer,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )
    msg = str(exc_info.value)
    assert "FR-PLN-03" in msg
    assert "trùng hơn 70%" in msg


def test_under_6_shots_with_duplicate_keeps_br_div_03_priority(tmp_path: Path) -> None:
    paths, ws_id, sids = _seed_library(tmp_path, "under_6", num_shots=5)
    dup_pair = [sids[0], sids[1], sids[2]]
    _insert_video_with_shots(paths, ws_id, "planned", dup_pair, 1)

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Kho dưới 6 shot",
                "hook_options": ["Hook nhỏ", "H2", "H3"],
                "chosen_hook": 0,
                "lines": ["Hook nhỏ", "Thân hai", "Kết ba"],
            }
        ],
        mappings_by_title={
            "Kho dưới 6 shot": [
                {"shot_id": sid, "start_s": 0.0, "duration_s": 3.0} for sid in dup_pair
            ]
        },
    )

    with pytest.raises(ValueError, match="BR-DIV-03"):
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="vi",
            caption_lang="vi",
            target_duration_s=10.0,
            writer_provider=writer,  # type: ignore[arg-type]
            checker_provider=writer,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )
