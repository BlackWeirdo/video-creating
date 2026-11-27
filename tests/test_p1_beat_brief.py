"""Real SQLite + FakeMuseGatewayServer + FFmpeg tests for WP-1.6 Beat-level Briefs & `text_card` shots (no mocks)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Type, TypeVar

import pytest
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.pipeline.asset_resolver import (
    BeatPromptBatch,
    BeatPromptItem,
    plan_missing_beats,
    run_resolve_assets_job,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.products import add_product_image, create_product
from videocreator.trends.suggest import (
    BeatPlan,
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


def _make_sample_video(dest: Path, duration_s: float = 4.5) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x0284c7:s=360x640:d={duration_s}",
            "-vf",
            "drawbox=x=40:y=80:w=280:h=420:color=0xfacc15@0.8:t=fill,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-an",
            str(dest.resolve()),
        ],
        allow_creative_filters=True,
    )
    return dest


def _make_sample_png(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x10b981:s=320x320:d=0.1",
            "-frames:v",
            "1",
            "-c:v",
            "png",
            str(dest.resolve()),
        ]
    )
    return dest


class BeatBriefSuggestWriter(AIProvider):
    """Deterministic writer returning a 5-beat brief + foreign shot_id sanitizing check."""

    name = "beat_brief_suggest_writer"

    def __init__(self, *, trend_item_id: int, shot_1: int, shot_2: int, foreign_shot: int) -> None:
        self._tid = trend_item_id
        self._s1 = shot_1
        self._s2 = shot_2
        self._foreign = foreign_shot

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        if schema is SuggestionsBatchSchema:
            out = SuggestionsBatchSchema(
                suggestions=[
                    SuggestionCandidateSchema(
                        trend_item_id=self._tid,
                        text="5 nhịp pha matcha latte tại nhà",
                        formula_name="five-beat-brief",
                        beats=[
                            BeatPlan(
                                role="hook",
                                duration_s=3.0,
                                visual_source="footage",
                                description="Cảnh đánh tan bột matcha có sẵn",
                                shot_id=self._s1,
                                product_visible=True,
                            ),
                            BeatPlan(
                                role="problem",
                                duration_s=4.0,
                                visual_source="ai_broll",
                                description="Cảnh bột matcha vón cục khi pha sai nhiệt độ",
                                shot_id=self._foreign,  # Foreign shot -> must become None!
                                product_visible=False,
                            ),
                            BeatPlan(
                                role="process",
                                duration_s=3.5,
                                visual_source="footage",
                                description="Cảnh rót sữa tươi lạnh vào ly đá",
                                shot_id=self._s2,
                                product_visible=True,
                            ),
                            BeatPlan(
                                role="payoff",
                                duration_s=4.0,
                                visual_source="ai_broll",
                                description="Cận cảnh lớp bọt xanh mướt hòa quyện",
                                shot_id=None,
                                product_visible=True,
                            ),
                            BeatPlan(
                                role="cta",
                                duration_s=3.0,
                                visual_source="text_card",
                                description="Thẻ chữ tóm tắt công thức chuẩn 3 bước",
                                shot_id=None,
                                product_visible=False,
                            ),
                        ],
                    )
                ]
            )
            return schema.model_validate(out.model_dump())
        if schema is BeatPromptBatch:
            out_b = BeatPromptBatch(
                prompts=[
                    BeatPromptItem(
                        beat_idx=1,
                        role="problem",
                        prompt="Close-up clumpy green tea powder in ceramic bowl, natural morning light",
                    ),
                    BeatPromptItem(
                        beat_idx=3,
                        role="payoff",
                        prompt="Creamy emerald matcha foam swirling over iced milk in glass cup, macro shot",
                    ),
                ]
            )
            return schema.model_validate(out_b.model_dump())
        raise AssertionError(f"Unexpected schema {schema}")

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_five_beat_brief_creates_two_muse_tasks_one_text_card_and_passes_backdrop_gate(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.mode = "local_sidecar"
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Kênh Matcha Uji",
            niche="Matcha",
            content_policy="hybrid_remix",
        )
        other_ws_id = create_workspace(paths.db_file, name="Kênh Khác", niche="Khác")

        prod_id = create_product(paths.db_file, name="Bột Matcha Uji Vụ Xuân", workspace_id=ws_id)
        png_path = _make_sample_png(tmp_path / "matcha.png")
        add_product_image(paths, prod_id, temp_file=png_path, original_filename="matcha.png")

        # Seed 2 real footage shots in ws_id + 1 foreign shot in other_ws_id
        rel_1 = "footage/matcha_1.mp4"
        rel_2 = "footage/matcha_2.mp4"
        rel_other = "footage/other_ws.mp4"
        _make_sample_video(paths.media_dir / rel_1)
        _make_sample_video(paths.media_dir / rel_2)
        _make_sample_video(paths.media_dir / rel_other)

        with get_conn(paths.db_file) as conn:
            f1 = int(
                conn.execute(
                    "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_m1', ?, 4.5, 360, 640, 'ready')",
                    (ws_id, rel_1),
                ).lastrowid
                or 0
            )
            f2 = int(
                conn.execute(
                    "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_m2', ?, 4.5, 360, 640, 'ready')",
                    (ws_id, rel_2),
                ).lastrowid
                or 0
            )
            f_other = int(
                conn.execute(
                    "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_mo', ?, 4.5, 360, 640, 'ready')",
                    (other_ws_id, rel_other),
                ).lastrowid
                or 0
            )
            shot_1 = int(
                conn.execute(
                    "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Đánh tan matcha', 1, 9)",
                    (f1,),
                ).lastrowid
                or 0
            )
            shot_2 = int(
                conn.execute(
                    "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Rót sữa tươi', 1, 9)",
                    (f2,),
                ).lastrowid
                or 0
            )
            foreign_shot = int(
                conn.execute(
                    "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Shot kênh khác', 0, 8)",
                    (f_other,),
                ).lastrowid
                or 0
            )
            tid = int(
                conn.execute(
                    """
                    INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
                    VALUES (?, 'tiktok', 'tt_matcha_5', 'https://tiktok.com/@m/video/5', '2026-11-26T00:00:00Z', 95.0, 'done', ?)
                    """,
                    (
                        ws_id,
                        json.dumps({"hook": "Pha matcha không vón cục", "analysis_mode": "video"}),
                    ),
                ).lastrowid
                or 0
            )

        writer = BeatBriefSuggestWriter(
            trend_item_id=tid,
            shot_1=shot_1,
            shot_2=shot_2,
            foreign_shot=foreign_shot,
        )
        sug_ids = make_suggestions(
            paths,
            writer_provider=writer,
            max_suggestions=1,
            trend_item_ids=[tid],
            workspace_id=ws_id,
            notify=False,
            auto_produce=False,
        )
        assert len(sug_ids) == 1
        sid = sug_ids[0]

        sug_row = query_one(paths.db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (sid,))
        assert sug_row is not None
        saved_formula = json.loads(sug_row["formula_json"])
        assert len(saved_formula["beats"]) == 5
        # Foreign shot_id on beat 1 was sanitized to None
        assert saved_formula["beats"][1]["shot_id"] is None
        assert saved_formula["beats"][0]["shot_id"] == shot_1
        assert saved_formula["beats"][2]["shot_id"] == shot_2

        # `plan_missing_beats` returns beats 1, 3 (ai_broll) + beat 4 (text_card), skipping footage beats 0 & 2
        missing = plan_missing_beats(paths, sid)
        assert [m["beat_idx"] for m in missing] == [1, 3, 4]
        assert [m["visual_source"] for m in missing] == ["ai_broll", "ai_broll", "text_card"]

        # Resolve assets -> EXACTLY 2 Muse tasks + 1 ready `text_card` asset_request with `muse_task_id IS NULL`
        run_resolve_assets_job(paths, sid, writer_provider=writer)

        muse_tasks = query_all(
            paths.db_file,
            "SELECT * FROM muse_tasks WHERE purpose = 'asset_resolver' AND ref_id = ? ORDER BY id ASC",
            (sid,),
        )
        assert len(muse_tasks) == 2

        reqs = query_all(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = ? ORDER BY beat_idx ASC",
            (sid,),
        )
        assert len(reqs) == 3
        by_beat = {int(r["beat_idx"]): r for r in reqs}

        # Beat 1 (`product_visible=False`) -> no product_id; Beat 3 (`product_visible=True`) -> prod_id
        assert by_beat[1]["status"] == "generating"
        assert by_beat[1]["product_id"] is None
        assert by_beat[1]["muse_task_id"] is not None

        assert by_beat[3]["status"] == "generating"
        assert int(by_beat[3]["product_id"]) == prod_id
        assert by_beat[3]["muse_task_id"] is not None

        # Beat 4 (`text_card`) -> immediately `ready`, `shot_id` populated, `muse_task_id` NULL, `meta_json.text_card = true`
        tc_req = by_beat[4]
        assert tc_req["status"] == "ready"
        assert tc_req["muse_task_id"] is None
        assert tc_req["shot_id"] is not None
        tc_shot_id = int(tc_req["shot_id"])

        tc_asset = query_one(
            paths.db_file,
            """
            SELECT a.meta_json, a.path
            FROM shots s
            JOIN assets a ON a.id = s.asset_id
            WHERE s.id = ?
            """,
            (tc_shot_id,),
        )
        assert tc_asset is not None
        tc_meta = json.loads(tc_asset["meta_json"])
        assert tc_meta.get("text_card") is True
        assert "studio_backdrop" not in tc_meta
        assert (paths.media_dir / str(tc_asset["path"])).is_file()

        # Poll Muse tasks to completion -> `_finalize_suggestion_assets_into_plan` enqueues `plan` cleanly
        # even though beat 4 has `muse_task_id IS NULL`!
        run_muse_dispatcher_tick(paths)
        plan_jobs = query_all(
            paths.db_file,
            "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = ?",
            (-sid,),
        )
        assert len(plan_jobs) == 1

        # Video built from ONLY footage + text_card does NOT trip `backdrop_only`
        with get_conn(paths.db_file) as conn:
            vid_id = int(
                conn.execute(
                    """
                    INSERT INTO videos (workspace_id, status, plan_json, captions_json)
                    VALUES (?, 'rendered', ?, '{}')
                    """,
                    (
                        ws_id,
                        json.dumps(
                            {
                                "formula": "footage-and-card",
                                "shots": [
                                    {"shot_id": shot_1, "start_s": 0.0, "duration_s": 2.5, "text": "Bước 1"},
                                    {"shot_id": tc_shot_id, "start_s": 0.0, "duration_s": 3.0, "text": "Tóm tắt 3 bước"},
                                ],
                            }
                        ),
                    ),
                ).lastrowid
                or 0
            )
        gates = evaluate_hard_gates(paths, vid_id)
        assert "backdrop_only" not in gates


def test_text_card_not_capped_by_muse_limit_and_works_without_muse_for_pure_text_card(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_cap", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Kiến Thức",
        niche="Mẹo vặt",
        content_policy="hybrid_remix",
    )

    rel_1 = "footage/tip_1.mp4"
    _make_sample_video(paths.media_dir / rel_1)
    with get_conn(paths.db_file) as conn:
        f1 = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_t1', ?, 4.5, 360, 640, 'ready')",
                (ws_id, rel_1),
            ).lastrowid
            or 0
        )
        shot_1 = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Mẹo mở đầu', 0, 8)",
                (f1,),
            ).lastrowid
            or 0
        )
        # Suggestion A: 5 ai_broll + 2 text_card -> capped at 4 Muse beats + both text_card beats kept (total 6)
        sid_cap = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, '5 cảnh AI + 2 thẻ chữ', ?, 'new', 'growth')
                """,
                (
                    ws_id,
                    json.dumps(
                        {
                            "formula": "cap-check",
                            "content_kind": "growth",
                            "beats": [
                                {"role": "hook", "duration_s": 3.0, "visual_source": "ai_broll", "description": "AI 1", "shot_id": None, "product_visible": False},
                                {"role": "b1", "duration_s": 3.0, "visual_source": "product_motion", "description": "AI 2", "shot_id": None, "product_visible": False},
                                {"role": "card1", "duration_s": 2.5, "visual_source": "text_card", "description": "Card 1", "shot_id": None, "product_visible": False},
                                {"role": "b2", "duration_s": 3.0, "visual_source": "presenter", "description": "AI 3", "shot_id": None, "product_visible": False},
                                {"role": "b3", "duration_s": 3.0, "visual_source": "ai_broll", "description": "AI 4", "shot_id": None, "product_visible": False},
                                {"role": "b4", "duration_s": 3.0, "visual_source": "ai_broll", "description": "AI 5 (vượt trần 4)", "shot_id": None, "product_visible": False},
                                {"role": "card2", "duration_s": 2.5, "visual_source": "text_card", "description": "Card 2", "shot_id": None, "product_visible": False},
                            ],
                        }
                    ),
                ),
            ).lastrowid
            or 0
        )
        # Suggestion B: 1 footage + 1 text_card -> works with Muse Gateway disabled & enqueues `plan` immediately!
        sid_pure = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, '1 cảnh thật + 1 thẻ chữ', ?, 'accepted', 'growth')
                """,
                (
                    ws_id,
                    json.dumps(
                        {
                            "formula": "footage-plus-card",
                            "content_kind": "growth",
                            "beats": [
                                {"role": "hook", "duration_s": 3.0, "visual_source": "footage", "description": "Mở đầu", "shot_id": shot_1, "product_visible": False},
                                {"role": "cta", "duration_s": 3.0, "visual_source": "text_card", "description": "Lưu lại ngay", "shot_id": None, "product_visible": False},
                            ],
                        }
                    ),
                ),
            ).lastrowid
            or 0
        )

    missing_cap = plan_missing_beats(paths, sid_cap)
    muse_in_cap = [m for m in missing_cap if m["visual_source"] != "text_card"]
    cards_in_cap = [m for m in missing_cap if m["visual_source"] == "text_card"]
    assert len(muse_in_cap) == 4
    assert [m["beat_idx"] for m in muse_in_cap] == [0, 1, 3, 4]
    assert [m["beat_idx"] for m in cards_in_cap] == [2, 6]

    # Muse Gateway is NOT enabled in `app`, yet pure footage + text_card resolves locally and enqueues `plan`!
    run_resolve_assets_job(paths, sid_pure)
    pure_reqs = query_all(
        paths.db_file,
        "SELECT * FROM asset_requests WHERE suggestion_id = ?",
        (sid_pure,),
    )
    assert len(pure_reqs) == 1
    assert pure_reqs[0]["status"] == "ready"
    assert pure_reqs[0]["muse_task_id"] is None
    assert pure_reqs[0]["shot_id"] is not None

    pure_plan_jobs = query_all(
        paths.db_file,
        "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sid_pure,),
    )
    assert len(pure_plan_jobs) == 1


class _PromptRecordingSuggestWriter(AIProvider):
    """Records `make_suggestions` prompt and attempts to bind a `footage` beat to `tc_shot_id`."""

    name = "prompt_recording_suggest_writer"

    def __init__(self, *, trend_item_id: int, tc_shot_id: int, real_shot_id: int) -> None:
        self._tid = trend_item_id
        self._tc_shot_id = tc_shot_id
        self._real_shot_id = real_shot_id
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is SuggestionsBatchSchema
        out = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=self._tid,
                    text="Đề xuất B kiểm tra cô lập thẻ chữ của đề xuất A",
                    formula_name="card-isolation",
                    recommended_shot_ids=[self._real_shot_id, self._tc_shot_id],
                    beats=[
                        BeatPlan(
                            role="hook",
                            duration_s=3.0,
                            visual_source="footage",
                            description="Cảnh thật",
                            shot_id=self._real_shot_id,
                            product_visible=False,
                        ),
                        BeatPlan(
                            role="payoff",
                            duration_s=3.0,
                            visual_source="footage",
                            description="Thử gán nhầm vào thẻ chữ của A",
                            shot_id=self._tc_shot_id,
                            product_visible=False,
                        ),
                    ],
                )
            ]
        )
        return schema.model_validate(out.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_text_card_shot_excluded_from_shared_library_except_when_preferred(
    tmp_path: Path,
) -> None:
    from videocreator.pipeline.plan_store import load_source_shots
    from videocreator.trends.suggest import summarize_shot_library

    app = create_app(data_dir=tmp_path / "data_tc_iso", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Độc Lập Thẻ Chữ",
        niche="Mẹo học tập",
        content_policy="hybrid_remix",
    )

    rel_1 = "footage/study_1.mp4"
    _make_sample_video(paths.media_dir / rel_1)
    with get_conn(paths.db_file) as conn:
        f1 = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_st1', ?, 4.5, 360, 640, 'ready')",
                (ws_id, rel_1),
            ).lastrowid
            or 0
        )
        real_shot = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Góc bàn học sáng sủa', 0, 9)",
                (f1,),
            ).lastrowid
            or 0
        )
        sid_a = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, 'Đề xuất A có thẻ chữ', ?, 'accepted', 'growth')
                """,
                (
                    ws_id,
                    json.dumps(
                        {
                            "formula": "sug-a",
                            "content_kind": "growth",
                            "beats": [
                                {"role": "hook", "duration_s": 3.0, "visual_source": "footage", "description": "Bàn học", "shot_id": real_shot, "product_visible": False},
                                {"role": "cta", "duration_s": 3.0, "visual_source": "text_card", "description": "Thẻ chữ A", "shot_id": None, "product_visible": False},
                            ],
                        }
                    ),
                ),
            ).lastrowid
            or 0
        )
        tid_b = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
                VALUES (?, 'tiktok', 'tt_study_b', 'https://tiktok.com/@s/video/2', '2026-11-26T00:00:00Z', 90.0, 'done', ?)
                """,
                (ws_id, json.dumps({"hook": "Mẹo ghi chép Cornell", "analysis_mode": "video"})),
            ).lastrowid
            or 0
        )

    # Render Suggestion A's `text_card` shot
    run_resolve_assets_job(paths, sid_a)
    req_a = query_one(
        paths.db_file,
        "SELECT shot_id FROM asset_requests WHERE suggestion_id = ?",
        (sid_a,),
    )
    assert req_a is not None and req_a["shot_id"] is not None
    tc_shot_a = int(req_a["shot_id"])

    # 1. `summarize_shot_library` excludes `tc_shot_a`
    lib = summarize_shot_library(paths.db_file, ws_id)
    lib_ids = {int(s["id"]) for s in lib["shots"]}
    assert real_shot in lib_ids
    assert tc_shot_a not in lib_ids

    # 2. Suggestion B in same workspace: prompt excludes `tc_shot_a` AND `_workspace_shot_ids` sets `shot_id=None`
    rec_writer = _PromptRecordingSuggestWriter(
        trend_item_id=tid_b,
        tc_shot_id=tc_shot_a,
        real_shot_id=real_shot,
    )
    sids_b = make_suggestions(
        paths,
        writer_provider=rec_writer,
        max_suggestions=1,
        trend_item_ids=[tid_b],
        workspace_id=ws_id,
        content_kind="growth",
        notify=False,
        auto_produce=False,
    )
    assert len(sids_b) == 1
    assert f'"id": {tc_shot_a}' not in rec_writer.prompts[0]

    sug_b = query_one(paths.db_file, "SELECT formula_json FROM suggestions WHERE id = ?", (sids_b[0],))
    assert sug_b is not None
    formula_b = json.loads(sug_b["formula_json"])
    assert formula_b["recommended_shot_ids"] == [real_shot]
    assert formula_b["beats"][0]["shot_id"] == real_shot
    assert formula_b["beats"][1]["shot_id"] is None

    # 3. `load_source_shots` returns `tc_shot_a` ONLY when listed in `preferred_shot_ids`
    without_pref = load_source_shots(paths, None, workspace_id=ws_id)
    assert [int(r["id"]) for r in without_pref] == [real_shot]

    with_pref = load_source_shots(
        paths,
        None,
        workspace_id=ws_id,
        preferred_shot_ids=[real_shot, tc_shot_a],
    )
    assert {int(r["id"]) for r in with_pref} == {real_shot, tc_shot_a}


class _BrollOpeningPlanWriter(AIProvider):
    """Deterministic planner writer returning a plan whose hook (index 0) is a B-roll shot."""

    name = "broll_opening_plan_writer"

    def __init__(self, *, broll_shot_id: int, real_shot_id: int) -> None:
        self._broll = broll_shot_id
        self._real = real_shot_id

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        from videocreator.pipeline.plan_schema import FactCheckResult, RemixPlansBatch

        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        assert schema is RemixPlansBatch
        cap = {"text": "Trà xanh Uji", "hashtags": ["#matcha"]}
        return schema.model_validate(
            {
                "plans": [
                    {
                        "formula": "broll-hook-test",
                        "title": "Mở đầu B-roll",
                        "shots": [
                            {"shot_id": self._broll, "start_s": 0.0, "duration_s": 3.0, "text": "Cảnh chuyển"},
                            {"shot_id": self._real, "start_s": 0.0, "duration_s": 3.0, "text": "Cảnh thật"},
                        ],
                        "captions": {p: cap for p in ("facebook", "instagram", "threads", "tiktok")},
                    }
                ]
            }
        )

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_br_prd_08_kept_for_all_footage_beats_and_relaxed_when_beat_needs_generation(
    tmp_path: Path,
) -> None:
    from videocreator.pipeline.planner import create_remix_plans
    from videocreator.trends.suggestion_formula import load_suggestion_formula

    app = create_app(data_dir=tmp_path / "data_br08", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh BR08",
        niche="Trà đạo",
        content_policy="hybrid_remix",
    )

    rel_1 = "footage/br_real.mp4"
    rel_2 = "footage/br_broll.mp4"
    _make_sample_video(paths.media_dir / rel_1)
    _make_sample_video(paths.media_dir / rel_2)

    with get_conn(paths.db_file) as conn:
        f_real = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_br1', ?, 4.5, 360, 640, 'ready')",
                (ws_id, rel_1),
            ).lastrowid
            or 0
        )
        f_broll = int(
            conn.execute(
                "INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status) VALUES (?, 'sha_br2', ?, 4.5, 360, 640, 'ready')",
                (ws_id, rel_2),
            ).lastrowid
            or 0
        )
        real_shot = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Cảnh pha trà thật', '[\"closeup\"]', 0, 9)",
                (f_real,),
            ).lastrowid
            or 0
        )
        broll_shot = int(
            conn.execute(
                "INSERT INTO shots (footage_id, idx, start_s, end_s, description, tags_json, has_product, quality) VALUES (?, 0, 0.0, 4.5, 'Cảnh B-roll lá trà', '[\"ai_broll\"]', 0, 8)",
                (f_broll,),
            ).lastrowid
            or 0
        )
        # Suggestion 1: `beats` are ALL `footage` with valid `shot_id` -> BR-PRD-08 must STILL reject B-roll hook!
        sid_all_footage = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, 'Toàn footage thật', ?, 'accepted', 'growth')
                """,
                (
                    ws_id,
                    json.dumps(
                        {
                            "formula": "all-real",
                            "content_kind": "growth",
                            "recommended_shot_ids": [real_shot, broll_shot],
                            "beats": [
                                {"role": "hook", "duration_s": 3.0, "visual_source": "footage", "description": "Cảnh 1", "shot_id": real_shot, "product_visible": False},
                                {"role": "payoff", "duration_s": 3.0, "visual_source": "footage", "description": "Cảnh 2", "shot_id": broll_shot, "product_visible": False},
                            ],
                        }
                    ),
                ),
            ).lastrowid
            or 0
        )
        # Suggestion 2: `beats` includes an `ai_broll` beat -> BR-PRD-08 is relaxed so generated scenes can open!
        sid_with_ai = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, 'Có 1 nhịp ai_broll', ?, 'accepted', 'growth')
                """,
                (
                    ws_id,
                    json.dumps(
                        {
                            "formula": "mixed-ai",
                            "content_kind": "growth",
                            "recommended_shot_ids": [broll_shot, real_shot],
                            "beats": [
                                {"role": "hook", "duration_s": 3.0, "visual_source": "ai_broll", "description": "Mở đầu AI", "shot_id": None, "product_visible": False},
                                {"role": "payoff", "duration_s": 3.0, "visual_source": "footage", "description": "Cảnh thật", "shot_id": real_shot, "product_visible": False},
                            ],
                        }
                    ),
                ),
            ).lastrowid
            or 0
        )

    plan_writer = _BrollOpeningPlanWriter(broll_shot_id=broll_shot, real_shot_id=real_shot)

    with pytest.raises(ValueError, match="Không có kịch bản hợp lệ"):
        create_remix_plans(
            paths,
            None,
            count=1,
            voice_lang="none",
            caption_lang="vi",
            target_duration_s=6.0,
            formula=load_suggestion_formula(paths.db_file, sid_all_footage),
            suggestion_id=sid_all_footage,
            workspace_id=ws_id,
            writer_provider=plan_writer,
            checker_provider=plan_writer,
        )

    vids_accepted = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=6.0,
        formula=load_suggestion_formula(paths.db_file, sid_with_ai),
        suggestion_id=sid_with_ai,
        workspace_id=ws_id,
        writer_provider=plan_writer,
        checker_provider=plan_writer,
    )
    assert len(vids_accepted) == 1
