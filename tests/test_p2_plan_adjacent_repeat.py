"""Real SQLite tests for L7: rejecting back-to-back overlapping shot repeats (`FR-PLN-02`, no mocks)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.app import create_app
from videocreator.db import get_conn, migrate, query_one
from videocreator.paths import get_paths
from videocreator.pipeline.plan_prompts import build_shot_mapping_prompt
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    ScriptBatch,
    ScriptDraft,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.pipeline.plan_store import with_parsed_lists
from videocreator.pipeline.plan_validate import validate_and_normalize_plan
from videocreator.pipeline.planner import create_remix_plans
from videocreator.products import create_product
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLE_CLIP_1 = Path(__file__).parent / "samples" / "clip1_6s.mp4"
SAMPLE_CLIP_2 = Path(__file__).parent / "samples" / "clip2_6s.mp4"

T = TypeVar("T", bound=BaseModel)


def _dummy_captions() -> PlatformCaptions:
    c = PlatformCaption(text="Trang sức bạc S925 tinh tế mỗi ngày", hashtags=["#bac925"])
    return PlatformCaptions(facebook=c, instagram=c, threads=c, tiktok=c)


def _seed_shots_for_repeat_tests(
    tmp_path: Path,
) -> tuple[Any, int, dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    rel_ftg = "footage/real_clip.mp4"
    abs_ftg = paths.media_dir / rel_ftg
    abs_ftg.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP_1, abs_ftg)

    rel_asset = "assets/muse_4s.mp4"
    abs_asset = paths.media_dir / rel_asset
    abs_asset.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP_2, abs_asset)

    with get_conn(paths.db_file) as conn:
        p_cur = conn.execute(
            "INSERT INTO products (workspace_id, name) VALUES (1, 'Nhẫn bạc S925')"
        )
        pid = int(p_cur.lastrowid or 0)
        conn.execute(
            """
            INSERT INTO footage (id, workspace_id, path, sha256, duration_s, width, height, orientation, status)
            VALUES (1, 1, ?, 'sha_repeat_1', 6.0, 1080, 1920, 'portrait', 'analysed')
            """,
            (rel_ftg,),
        )
        conn.execute(
            """
            INSERT INTO shots (id, footage_id, idx, start_s, end_s, description, tags_json, has_product, product_ids_json, quality)
            VALUES
              (1, 1, 1, 0.0, 6.0, 'Cảnh dài sản phẩm 6s', '["product","closeup"]', 1, ?, 5),
              (2, 1, 2, 0.0, 4.0, 'Cảnh phụ khác trong kho', '["setup"]', 0, '[]', 5)
            """,
            (json.dumps([pid]),),
        )
        a_cur = conn.execute(
            """
            INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)
            VALUES (1, 'broll', ?, 4.0, '{"source":"muse","muse_task_id":99,"partial":false}')
            """,
            (rel_asset,),
        )
        aid = int(a_cur.lastrowid or 0)
        conn.execute(
            """
            INSERT INTO shots (id, footage_id, asset_id, idx, start_s, end_s, description, tags_json, has_product, product_ids_json, quality)
            VALUES (3, NULL, ?, 0, 0.0, 4.0, 'Cận nhẫn Muse 4s', '["muse_video"]', 1, ?, 4)
            """,
            (aid, json.dumps([pid])),
        )

    shot_map: dict[int, dict[str, Any]] = {}
    for sid in (1, 2, 3):
        row = query_one(paths.db_file, "SELECT * FROM shots WHERE id = ?", (sid,))
        assert row is not None
        shot_map[sid] = with_parsed_lists(row)

    product_map = {pid: {"id": pid, "name": "Nhẫn bạc S925", "material": "Bạc 925", "facts": {}}}
    return paths, pid, shot_map, product_map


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
            cap = {"text": "Nhẫn bạc S925 sáng đẹp", "hashtags": ["bac925", "trangsuc"]}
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


def test_adjacent_same_shot_same_window_rejected(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    item = VideoPlanItem(
        title="Lặp liền nhau cùng khung",
        formula="hook-first",
        shots=[
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.0, text="Đoạn một"),
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.0, text="Đoạn hai"),
            PlannedShot(shot_id=2, start_s=0.0, duration_s=3.0, text="Đoạn ba"),
        ],
        captions=_dummy_captions(),
    )
    with pytest.raises(ValueError, match="FR-PLN-02"):
        validate_and_normalize_plan(
            item,
            shot_map=shot_map,
            product_map=product_map,
            voice_lang="none",
            caption_lang="vi",
            target_duration_s=9.0,
        )


def test_adjacent_same_shot_sequential_windows_allowed(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    item = VideoPlanItem(
        title="Cắt nối tiếp 0-3s rồi 3-6s",
        formula="hook-first",
        shots=[
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.0, text="Nửa đầu"),
            PlannedShot(shot_id=1, start_s=3.0, duration_s=3.0, text="Nửa sau"),
            PlannedShot(shot_id=2, start_s=0.0, duration_s=3.0, text="Cảnh chốt"),
        ],
        captions=_dummy_captions(),
    )
    norm = validate_and_normalize_plan(
        item,
        shot_map=shot_map,
        product_map=product_map,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=9.0,
    )
    assert [(s["shot_id"], s["start_s"]) for s in norm["shots"]] == [(1, 0.0), (1, 3.0), (2, 0.0)]


def test_adjacent_same_shot_tiny_overlap_within_tolerance_allowed(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    item = VideoPlanItem(
        title="Chồng nhẹ 0.2s",
        formula="hook-first",
        shots=[
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.2, text="Đoạn một"),
            PlannedShot(shot_id=1, start_s=3.0, duration_s=3.0, text="Đoạn hai"),
            PlannedShot(shot_id=2, start_s=0.0, duration_s=2.8, text="Cảnh chốt"),
        ],
        captions=_dummy_captions(),
    )
    norm = validate_and_normalize_plan(
        item,
        shot_map=shot_map,
        product_map=product_map,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=9.0,
    )
    assert len(norm["shots"]) == 3


def test_non_adjacent_same_shot_same_window_allowed(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    item = VideoPlanItem(
        title="Dùng lại xen kẽ A-B-A",
        formula="hook-first",
        shots=[
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.0, text="Mở đầu"),
            PlannedShot(shot_id=2, start_s=0.0, duration_s=3.0, text="Ở giữa"),
            PlannedShot(shot_id=1, start_s=0.0, duration_s=3.0, text="Quay lại A"),
        ],
        captions=_dummy_captions(),
    )
    norm = validate_and_normalize_plan(
        item,
        shot_map=shot_map,
        product_map=product_map,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=9.0,
    )
    assert [s["shot_id"] for s in norm["shots"]] == [1, 2, 1]


def test_adjacent_muse_4s_asset_shot_rejected(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    item = VideoPlanItem(
        title="Asset Muse 4s lặp liền nhau",
        formula="hook-first",
        shots=[
            PlannedShot(shot_id=3, start_s=0.0, duration_s=3.5, text="Nhịp 1"),
            PlannedShot(shot_id=3, start_s=0.0, duration_s=3.5, text="Nhịp 2"),
            PlannedShot(shot_id=2, start_s=0.0, duration_s=3.0, text="Nhịp 3"),
        ],
        captions=_dummy_captions(),
    )
    with pytest.raises(ValueError, match="FR-PLN-02"):
        validate_and_normalize_plan(
            item,
            shot_map=shot_map,
            product_map=product_map,
            voice_lang="none",
            caption_lang="vi",
            target_duration_s=10.0,
        )


def test_build_shot_mapping_prompt_mentions_fr_pln_02_rule(tmp_path: Path) -> None:
    _paths, _pid, shot_map, product_map = _seed_shots_for_repeat_tests(tmp_path)
    prompt = build_shot_mapping_prompt(
        script=ScriptDraft(
            formula="hook-first",
            title="Thử prompt chọn shot",
            hook_options=["Hook 1", "Hook 2", "Hook 3"],
            chosen_hook=0,
            lines=["Hook 1", "Thân bài", "Kết bài"],
        ),
        shots=list(shot_map.values()),
        products=list(product_map.values()),
        caption_lang="vi",
        target_duration_s=9.0,
    )
    assert "hai dòng liền nhau" in prompt
    assert "FR-PLN-02" in prompt


def test_create_remix_plans_skips_script_with_adjacent_repeat(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "planner_repeat", start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Trang Sức", niche="Trang sức"))
    pid = create_product(paths.db_file, name="Nhẫn Bạc S925", material="Bạc 925", facts={})
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, 'footage/jewelry.mp4', 'sha_jewelry_repeat', 8.0, 1080, 1920, 'portrait', ?, 'analysed')
                """,
                (ws_id, f"[{pid}]"),
            ).lastrowid
            or 0
        )
        s1 = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                VALUES (?, 0, 0.0, 4.0, 'Cận cảnh nhẫn bạc', 1, ?)
                """,
                (ftg_id, f"[{pid}]"),
            ).lastrowid
            or 0
        )
        s2 = int(
            conn.execute(
                """
                INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                VALUES (?, 1, 4.0, 8.0, 'Đeo thử trên tay', 1, ?)
                """,
                (ftg_id, f"[{pid}]"),
            ).lastrowid
            or 0
        )

    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Kịch bản lặp shot",
                "hook_options": ["Nhẫn bạc 925 sáng bóng", "Hook 2", "Hook 3"],
                "chosen_hook": 0,
                "lines": ["Nhẫn bạc 925 sáng bóng", "Thiết kế tinh tế dễ phối", "Chọn mẫu ngay hôm nay"],
            }
        ],
        mappings_by_title={
            "Kịch bản lặp shot": [
                {"shot_id": s1, "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": s1, "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": s2, "start_s": 4.0, "duration_s": 3.5},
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
            target_duration_s=12.0,
            writer_provider=writer,  # type: ignore[arg-type]
            checker_provider=writer,  # type: ignore[arg-type]
            workspace_id=ws_id,
        )
