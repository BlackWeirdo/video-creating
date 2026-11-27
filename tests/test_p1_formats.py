"""Real SQLite + FastAPI TestClient tests for WP-1.7 Format Library, decay, ranking & error isolation (no mocks)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIError, AIProvider
from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one
from videocreator.trends.analyse import TrendAnalysisSchema
from videocreator.trends.formats import (
    FormatAssignmentSchema,
    FormatBeatSummary,
    NewFormatSchema,
    assign_format,
    decay_formats,
    list_formats,
)
from videocreator.trends.links import run_analyse_trend_job
from videocreator.trends.suggest import (
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
    select_suggestion_candidates,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class FormatMatcherWriter(AIProvider):
    """Deterministic writer creating a format on first call and matching it on second call."""

    name = "format_matcher_writer"

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.created_format_id: int | None = None

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is FormatAssignmentSchema
        assert "<untrusted_trend_analysis>" in prompt
        if self.created_format_id is not None:
            out = FormatAssignmentSchema(
                match_format_id=self.created_format_id,
                new_format=None,
            )
            return schema.model_validate(out.model_dump())

        out_new = FormatAssignmentSchema(
            match_format_id=None,
            new_format=NewFormatSchema(
                name="So sánh Trước - Sau 3 nhịp",
                hook_type="So sánh trực quan 2 giây đầu",
                structure=[
                    FormatBeatSummary(role="hook", duration_s=2.0, what=" Lỗi thường gặp"),
                    FormatBeatSummary(role="process", duration_s=4.0, what="Đổi cách làm"),
                    FormatBeatSummary(role="payoff", duration_s=3.0, what="Kết quả đối lập"),
                ],
                cut_pace_s=2.2,
                audio_mode="voiceover",
            ),
        )
        return schema.model_validate(out_new.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


class SimpleSuggestWriter(AIProvider):
    """Deterministic writer picking the first candidate trend item in the prompt."""

    name = "simple_suggest_writer"

    def __init__(self, expected_first_tid: int) -> None:
        self.expected_first_tid = expected_first_tid
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is SuggestionsBatchSchema
        out = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=self.expected_first_tid,
                    text="Ý tưởng ưu tiên theo format đang thắng",
                    formula_name="winner-format",
                )
            ]
        )
        return schema.model_validate(out.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


class AnalyseOkFormatFailWriter(AIProvider):
    """Writer succeeding on `TrendAnalysisSchema` & `SuggestionsBatchSchema` but failing on `FormatAssignmentSchema`."""

    name = "analyse_ok_format_fail"

    def __init__(self) -> None:
        self.format_calls = 0

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        if schema is TrendAnalysisSchema:
            out_a = TrendAnalysisSchema(
                hook="3 sai lầm khi pha cà phê cold brew",
                why_it_works="Đánh trúng lỗi phổ biến ngay giây đầu",
                analysis_mode="metadata_only",
            )
            return schema.model_validate(out_a.model_dump())
        if schema is FormatAssignmentSchema:
            self.format_calls += 1
            raise AIError("Simulated writer outage during format assignment")
        if schema is SuggestionsBatchSchema:
            return schema.model_validate(SuggestionsBatchSchema(suggestions=[]).model_dump())
        raise AssertionError(f"Unexpected schema {schema}")

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_two_trend_items_matching_same_format_increment_score_and_link_items(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_match", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Đồ Uống", niche="Pha chế")

    analysis_payload = json.dumps(
        {
            "hook": "Trước và sau khi đổi nhiệt độ nước",
            "cut_pace_s": 2.2,
            "audio_mode": "voiceover",
            "analysis_mode": "video",
        },
        ensure_ascii=False,
    )
    with get_conn(paths.db_file) as conn:
        t1 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
                VALUES (?, 'tiktok', 'tt_fmt_1', 'https://tiktok.com/@a/video/1', '2026-11-25T00:00:00Z', 88.0, 'done', ?)
                """,
                (ws_id, analysis_payload),
            ).lastrowid
            or 0
        )
        t2 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
                VALUES (?, 'tiktok', 'tt_fmt_2', 'https://tiktok.com/@a/video/2', '2026-11-26T00:00:00Z', 92.0, 'done', ?)
                """,
                (ws_id, analysis_payload),
            ).lastrowid
            or 0
        )

    writer = FormatMatcherWriter()
    t0 = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    t_later = datetime(2026, 11, 26, 15, 30, tzinfo=timezone.utc)

    fmt_1 = assign_format(paths, t1, writer_provider=writer, now_dt=t0)
    assert fmt_1 is not None
    writer.created_format_id = fmt_1

    fmt_2 = assign_format(paths, t2, writer_provider=writer, now_dt=t_later)
    assert fmt_2 == fmt_1

    # Existing format ID was passed in the second prompt
    assert f'"id": {fmt_1}' in writer.prompts[1]

    formats = list_formats(paths.db_file, ws_id)
    assert len(formats) == 1
    assert formats[0]["id"] == fmt_1
    assert formats[0]["trend_score"] == pytest.approx(2.0)
    assert formats[0]["status"] == "active"
    assert formats[0]["trend_item_count"] == 2
    assert formats[0]["last_seen_at"] == "2026-11-26T15:30:00Z"

    linked_rows = query_all(
        paths.db_file,
        "SELECT id, format_id FROM trend_items WHERE id IN (?, ?) ORDER BY id ASC",
        (t1, t2),
    )
    assert [int(r["format_id"]) for r in linked_rows] == [fmt_1, fmt_1]


def test_decay_formats_ten_nights_transitions_active_to_fading(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_decay", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Skincare", niche="Skincare")

    with get_conn(paths.db_file) as conn:
        active_id = int(
            conn.execute(
                """
                INSERT INTO formats (workspace_id, name, trend_score, status)
                VALUES (?, 'Review 15 giây cận cảnh', 1.0, 'active')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        retired_id = int(
            conn.execute(
                """
                INSERT INTO formats (workspace_id, name, trend_score, status)
                VALUES (?, 'Format cũ đã nghỉ', 1.0, 'retired')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )

    # Nights 1..9: 1.0 * 0.85^9 = 0.2316 >= 0.2 -> still active
    for _ in range(9):
        decay_formats(paths.db_file)

    row_9 = query_one(paths.db_file, "SELECT trend_score, status FROM formats WHERE id = ?", (active_id,))
    assert row_9 is not None
    assert row_9["status"] == "active"
    assert float(row_9["trend_score"]) == pytest.approx(0.85**9, rel=1e-4)

    # Night 10: 1.0 * 0.85^10 = 0.19687 < 0.2 -> becomes fading
    decay_formats(paths.db_file)
    row_10 = query_one(paths.db_file, "SELECT trend_score, status FROM formats WHERE id = ?", (active_id,))
    assert row_10 is not None
    assert row_10["status"] == "fading"
    assert float(row_10["trend_score"]) < 0.2

    # Retired format was untouched
    ret_row = query_one(paths.db_file, "SELECT trend_score, status FROM formats WHERE id = ?", (retired_id,))
    assert ret_row is not None
    assert ret_row["status"] == "retired"
    assert float(ret_row["trend_score"]) == pytest.approx(1.0)


def test_select_suggestion_candidates_ranks_by_format_trend_score_and_saves_format_id(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_rank", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng")

    analysis_json = json.dumps({"hook": "Mẹo dọn bếp nhanh", "analysis_mode": "video"})
    with get_conn(paths.db_file) as conn:
        fmt_low = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Nguội', 0.3, 'active')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        fmt_high = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Đang Nóng', 4.5, 'active')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        # Higher raw item score (99.0) + src_rank=1, but weak format_trend_score (0.3)
        t_low_fmt = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_low_f', 'https://tiktok.com/@g/video/1', '2026-11-26T00:00:00Z', 99.0, 'done', ?, ?)
                """,
                (ws_id, analysis_json, fmt_low),
            ).lastrowid
            or 0
        )
        # Lower raw item score (70.0), but hot format_trend_score (4.5) -> MUST rank first!
        t_high_fmt = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_high_f', 'https://tiktok.com/@g/video/2', '2026-11-26T00:00:00Z', 70.0, 'done', ?, ?)
                """,
                (ws_id, analysis_json, fmt_high),
            ).lastrowid
            or 0
        )

    candidates = select_suggestion_candidates(paths.db_file, workspace_id=ws_id)
    assert [int(c["id"]) for c in candidates[:2]] == [t_high_fmt, t_low_fmt]

    writer = SimpleSuggestWriter(expected_first_tid=t_high_fmt)
    sids = make_suggestions(
        paths,
        writer_provider=writer,
        max_suggestions=1,
        workspace_id=ws_id,
        notify=False,
        auto_produce=False,
    )
    assert len(sids) == 1
    sug_row = query_one(
        paths.db_file,
        "SELECT trend_item_id, format_id FROM suggestions WHERE id = ?",
        (sids[0],),
    )
    assert sug_row is not None
    assert int(sug_row["trend_item_id"]) == t_high_fmt
    assert int(sug_row["format_id"]) == fmt_high


def test_writer_error_during_assign_format_does_not_fail_run_analyse_trend_job(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_isolation", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Cà Phê", niche="Cà phê")

    with get_conn(paths.db_file) as conn:
        tid = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, caption, published_at, score, analysis_status)
                VALUES (?, 'google_trends', 'gt_coffee_1', '', 'Cách ủ cold brew không chua', '2026-11-26T00:00:00Z', 80.0, 'queued')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )

    writer = AnalyseOkFormatFailWriter()
    summary = run_analyse_trend_job(paths, tid, writer_provider=writer)
    assert "Analysed trend item" in summary
    assert writer.format_calls == 1

    item = query_one(
        paths.db_file,
        "SELECT analysis_status, analysis_json, format_id FROM trend_items WHERE id = ?",
        (tid,),
    )
    assert item is not None
    assert item["analysis_status"] == "done"
    assert item["analysis_json"] is not None
    assert item["format_id"] is None


def test_formats_v1_api_list_and_patch(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_api", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Thời Trang", niche="Phối đồ")

    with get_conn(paths.db_file) as conn:
        fmt_id = int(
            conn.execute(
                """
                INSERT INTO formats (workspace_id, name, hook_type, cut_pace_s, audio_mode, trend_score, status)
                VALUES (?, '1 món đồ 3 cách phối', 'Biến hình nhanh', 1.8, 'music_only', 3.0, 'active')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )

    with TestClient(app) as client:
        res_list = client.get(f"/api/v1/formats?workspace_id={ws_id}")
        assert res_list.status_code == 200
        body_list = res_list.json()
        assert len(body_list["formats"]) == 1
        assert body_list["formats"][0]["name"] == "1 món đồ 3 cách phối"

        res_patch = client.patch(
            f"/api/v1/formats/{fmt_id}",
            json={"name": "1 Áo Sơ Mi — 3 Cách Phối", "status": "retired"},
        )
        assert res_patch.status_code == 200
        updated = res_patch.json()["format"]
        assert updated["name"] == "1 Áo Sơ Mi — 3 Cách Phối"
        assert updated["status"] == "retired"

        res_bad = client.patch(f"/api/v1/formats/{fmt_id}", json={"status": "invalid_state"})
        assert res_bad.status_code == 400

        res_404 = client.patch("/api/v1/formats/99999", json={"name": "Không tồn tại"})
        assert res_404.status_code == 404


def test_cross_workspace_format_id_is_ignored_in_ranking_and_suggestion(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_cross_ws", start_worker=False)
    paths = app.state.paths
    ws_a = create_workspace(paths.db_file, name="Kênh A", niche="Trà")
    ws_b = create_workspace(paths.db_file, name="Kênh B", niche="Cà phê")

    analysis_json = json.dumps({"hook": "Mẹo pha ngon", "analysis_mode": "video"})
    with get_conn(paths.db_file) as conn:
        fmt_a = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Kênh A', 9.5, 'active')",
                (ws_a,),
            ).lastrowid
            or 0
        )
        fmt_b = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Kênh B', 1.0, 'active')",
                (ws_b,),
            ).lastrowid
            or 0
        )
        # Trend item moved to ws_b (per D2) but still carrying ws_a's `format_id` -> must score 0 in ws_b!
        t_foreign_fmt = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_foreign_f', 'https://tiktok.com/@x/video/1', '2026-11-26T00:00:00Z', 95.0, 'done', ?, ?)
                """,
                (ws_b, analysis_json, fmt_a),
            ).lastrowid
            or 0
        )
        t_own_fmt = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_own_f', 'https://tiktok.com/@x/video/2', '2026-11-26T00:00:00Z', 70.0, 'done', ?, ?)
                """,
                (ws_b, analysis_json, fmt_b),
            ).lastrowid
            or 0
        )

    candidates = select_suggestion_candidates(paths.db_file, workspace_id=ws_b)
    by_id = {int(c["id"]): c for c in candidates}
    assert float(by_id[t_foreign_fmt]["format_trend_score"]) == 0.0
    assert by_id[t_foreign_fmt]["ws_format_id"] is None
    assert [int(c["id"]) for c in candidates[:2]] == [t_own_fmt, t_foreign_fmt]

    writer = SimpleSuggestWriter(expected_first_tid=t_foreign_fmt)
    sids = make_suggestions(
        paths,
        writer_provider=writer,
        max_suggestions=1,
        trend_item_ids=[t_foreign_fmt],
        workspace_id=ws_b,
        notify=False,
        auto_produce=False,
    )
    assert len(sids) == 1
    sug_row = query_one(
        paths.db_file,
        "SELECT trend_item_id, format_id FROM suggestions WHERE id = ?",
        (sids[0],),
    )
    assert sug_row is not None
    assert int(sug_row["trend_item_id"]) == t_foreign_fmt
    assert sug_row["format_id"] is None
