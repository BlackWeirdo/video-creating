"""Real SQLite + planner tests for L10: word-budget line sizing and sentence splitting on slow-cut references (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from videocreator.app import create_app
from videocreator.db import get_conn, query_one
from videocreator.pipeline.plan_prompts import (
    MAX_LINE_SPEECH_S,
    max_words_per_line,
    script_word_target,
)
from videocreator.pipeline.plan_schema import FactCheckResult, ScriptBatch, ShotMapping
from videocreator.pipeline.planner import (
    create_remix_plans,
    split_long_lines,
    suggested_line_count,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)

VIDEO_63_LINE_1 = (
    "Bí mật nằm ở ba dấu hiệu. "
    "Một, tìm dấu khắc 925 trên thân nhẫn, soi dưới kính lúp sẽ thấy rõ. "
    "Hai, quan sát độ sáng: bạc thật có ánh trắng sáng như gương, kim loại giả thường xỉn đục. "
    "Ba, bạc thật bị xỉn vẫn lau sáng lại được bằng khăn mềm."
)


class _RecordingTwoStepWriter:
    """In-process AIProvider recording `(schema, prompt)` and returning caller-defined step-1/step-2 responses."""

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
            cap = {
                "text": "Mẹo nhận biết bạc 925 thật tại nhà",
                "hashtags": ["bac925", "trangsuc", "meohay"],
            }
            chosen_title = ""
            for line in prompt.splitlines():
                if line.startswith("TIÊU ĐỀ KỊCH BẢN:"):
                    chosen_title = line.split(":", 1)[1].strip()
                    break
            shots = self._mappings_by_title[chosen_title]
            return schema.model_validate(
                {
                    "shots": shots,
                    "captions": {
                        "facebook": cap,
                        "instagram": cap,
                        "threads": {"text": "Mẹo nhận biết bạc 925 thật", "hashtags": ["bac925"]},
                        "tiktok": cap,
                    },
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


def _seed_workspace_with_six_shots(tmp_path: Path, name: str) -> tuple[Any, int, list[int]]:
    app = create_app(data_dir=tmp_path / name, start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Trang Sức Bạc", niche="Trang sức bạc"))
    shot_ids: list[int] = []
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, 'footage/l10.mp4', 'sha_l10_1', 30.0, 1080, 1920, 'portrait', '[]', 'analysed')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        descs = [
            "Mở hộp nhung đen lộ nhẫn bạc S925",
            "Soi kính lúp dấu khắc 925 trên thân nhẫn",
            "Đặt hai mẫu kim loại dưới ánh đèn trắng",
            "Nghiêng nhẫn bạc thật phản chiếu sáng như gương",
            "Lau nhẹ nhẫn bạc bằng khăn mềm chuyên dụng",
            "Đặt trang sức bạc lên bàn trang điểm ấm áp",
        ]
        for idx, desc in enumerate(descs):
            sid = int(
                conn.execute(
                    """
                    INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                    VALUES (?, ?, ?, ?, ?, 0, '[]')
                    """,
                    (ftg_id, idx, idx * 5.0, (idx + 1) * 5.0, desc),
                ).lastrowid
                or 0
            )
            shot_ids.append(sid)
    return paths, ws_id, shot_ids


def test_max_words_per_line_by_voice_lang() -> None:
    assert MAX_LINE_SPEECH_S == 4.0
    assert max_words_per_line("vi") == 14
    assert max_words_per_line("en") == 10
    assert max_words_per_line("none") == 8
    assert script_word_target(126) == 100
    assert script_word_target(5) == 6


def test_suggested_line_count_matches_table_legacy_cases_and_bounds() -> None:
    # 6 real trend cases from Section 2 table (voice_lang='vi')
    table_cases = [
        # (cut_pace_s, target_duration_s, expected_lines)
        (15.0, 35.9, 8),   # #655
        (6.76, 40.6, 9),   # #353
        (14.83, 14.8, 3),  # #354
        (6.8, 60.0, 12),   # #76
        (1.55, 34.0, 12),  # #651
        (2.06, 55.7, 12),  # #653
    ]
    for cut_pace_s, target_s, expected in table_cases:
        wb = max(1, round(target_s * 3.5))
        got = suggested_line_count(
            target_duration_s=target_s,
            cut_pace_s=cut_pace_s,
            word_budget=wb,
            voice_lang="vi",
        )
        assert got == expected, f"target={target_s}, pace={cut_pace_s} -> {got} != {expected}"

    # 2 existing cases from tests/test_p1_two_step_script.py
    assert (
        suggested_line_count(
            target_duration_s=15.0,
            cut_pace_s=3.43,
            word_budget=max(1, round(15.0 * 1.8)),
            voice_lang="none",
        )
        == 4
    )
    assert (
        suggested_line_count(
            target_duration_s=15.0,
            cut_pace_s=None,
            word_budget=max(1, round(15.0 * 3.5)),
            voice_lang="vi",
        )
        == 6
    )

    # required_count = 7 raises 15s target from 6 (or 3) up to 7
    assert (
        suggested_line_count(
            target_duration_s=15.0,
            cut_pace_s=15.0,
            word_budget=max(1, round(15.0 * 3.5)),
            voice_lang="vi",
            required_count=7,
        )
        == 7
    )

    # Never exceeds 12
    assert (
        suggested_line_count(
            target_duration_s=60.0,
            cut_pace_s=0.8,
            word_budget=350,
            voice_lang="vi",
            required_count=16,
        )
        == 12
    )


def test_split_long_lines_sentence_boundaries_and_greedy_merge() -> None:
    assert len(VIDEO_63_LINE_1.split()) == 54

    # (a) Real 54-word line 1 of video #63 splits into 4 lines of 7 / 15 / 19 / 13 words
    split_v63 = split_long_lines(["Bạc của chị có thật là 925 không?", VIDEO_63_LINE_1], 14)
    assert len(split_v63) == 5
    assert [len(ln.split()) for ln in split_v63[1:]] == [7, 15, 19, 13]

    # (b) Long hook at line 0 stays untouched
    long_hook = (
        "Bạn có biết ba dấu hiệu nhận biết bạc chín hai lăm thật tại nhà? "
        "Xem hết video này ngay nhé!"
    )
    assert len(long_hook.split()) > 14
    assert split_long_lines([long_hook, "Dòng ngắn kết bài"], 14) == [
        long_hook,
        "Dòng ngắn kết bài",
    ]

    # (c) Empty line and short lines stay untouched
    assert split_long_lines(["Hook mở đầu", "", "Lau nhẹ bằng khăn mềm."], 14) == [
        "Hook mở đầu",
        "",
        "Lau nhẹ bằng khăn mềm.",
    ]

    # (d) Two adjacent short sentences (5 + 6 = 11 words <= 14) merge into one line
    s_five = "Lau bạc thật nhẹ tay."
    s_six = "Cất ngay vào hộp kín gió."
    s_eight = "Tránh để trang sức tiếp xúc hóa chất."
    assert (len(s_five.split()), len(s_six.split()), len(s_eight.split())) == (5, 6, 8)

    merged = split_long_lines(["Hook ngắn", f"{s_five} {s_six} {s_eight}"], 14)
    assert merged == [
        "Hook ngắn",
        f"{s_five} {s_six}",
        s_eight,
    ]
    assert [len(ln.split()) for ln in merged[1:]] == [11, 8]


def test_create_remix_plans_slow_cut_reference_sizes_prompt_and_splits_long_line(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_six_shots(tmp_path, "slow_cut_l10")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "3 dấu hiệu nhận biết bạc 925 thật",
                "hook_options": [
                    "Bạc của chị có thật là 925 không?",
                    "Ba dấu hiệu phân biệt bạc thật tại nhà",
                    "Đừng mua bạc 925 trước khi biết điều này",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Bạc của chị có thật là 925 không?",
                    VIDEO_63_LINE_1,
                    "Theo dõi kênh để xem thêm mẹo bảo quản bạc mỗi ngày.",
                ],
            }
        ],
        mappings_by_title={
            "3 dấu hiệu nhận biết bạc 925 thật": [
                {"shot_id": shot_ids[i], "start_s": i * 5.0, "duration_s": 4.0}
                for i in range(6)
            ]
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=35.9,
        formula={
            "formula": "hook-first",
            "content_kind": "growth",
            "trend_analysis": {"cut_pace_s": 15.0},
        },
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    assert [s for s, _p in writer.calls] == [ScriptBatch, ShotMapping, FactCheckResult]

    step1_prompt = writer.calls[0][1]
    step2_prompt = writer.calls[1][1]
    assert "khoảng 8 dòng" in step1_prompt
    assert "tối đa 14 từ" in step1_prompt

    assert "Phải trả đúng 6 shot" in step2_prompt
    for idx in range(6):
        assert f"- Dòng {idx} (" in step2_prompt
    assert "- Dòng 6 (" not in step2_prompt

    vrow = query_one(paths.db_file, "SELECT plan_json FROM videos WHERE id = ?", (vids[0],))
    assert vrow is not None
    saved_shots = json.loads(str(vrow["plan_json"]))["shots"]
    assert len(saved_shots) == 6
    assert [len(s["text"].split()) for s in saved_shots] == [8, 7, 15, 19, 13, 12]


def test_silent_voice_lang_none_keeps_exact_8_word_rule_without_d4_sentence(
    tmp_path: Path,
) -> None:
    paths, ws_id, shot_ids = _seed_workspace_with_six_shots(tmp_path, "silent_l10")
    writer = _RecordingTwoStepWriter(
        scripts=[
            {
                "formula": "hook-first",
                "title": "Mẹo giữ bạc sáng không thoại",
                "hook_options": [
                    "Giữ bạc 925 luôn sáng bóng",
                    "Mẹo bảo quản bạc tại nhà",
                    "Ba bước giữ bạc không xỉn",
                ],
                "chosen_hook": 0,
                "lines": [
                    "Giữ bạc 925 luôn sáng bóng",
                    "Lau khô ngay sau khi đeo",
                ],
            }
        ],
        mappings_by_title={
            "Mẹo giữ bạc sáng không thoại": [
                {"shot_id": shot_ids[0], "start_s": 0.0, "duration_s": 3.5},
                {"shot_id": shot_ids[1], "start_s": 5.0, "duration_s": 3.5},
            ]
        },
    )

    vids = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=15.0,
        writer_provider=writer,  # type: ignore[arg-type]
        checker_provider=writer,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids) == 1
    step1_prompt = writer.calls[0][1]
    assert (
        "- Vì `voice_lang='none'` (chỉ hiển thị chữ trên màn hình, không đọc lời), mỗi dòng tối đa 8 từ.\n"
        in step1_prompt
    )
    assert "khoảng 4 giây đọc" not in step1_prompt
    assert "vì mỗi dòng đi với một cảnh; ý dài thì tách thành nhiều dòng." not in step1_prompt
