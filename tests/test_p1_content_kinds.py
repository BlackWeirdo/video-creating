"""Real SQLite + FFmpeg + deterministic AIProvider tests for WP-1.5 `growth` & `promo` content kinds (no mocks)."""
from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Type, TypeVar

import pytest
from pydantic import BaseModel

from _trend_helpers import PlanBatchWriterAdapter
from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer
from videocreator.pipeline.asset_resolver import (
    BeatPromptBatch,
    BeatPromptItem,
    request_assets,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.plan_prompts import build_script_prompt
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    ScriptBatch,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.pipeline.planner import create_remix_plans
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.pipeline.quality_score import (
    GROWTH_RUBRIC,
    CriterionScore,
    VideoQualityScore,
    build_score_prompt,
    criteria_labels,
    score_rendered_video,
    weakest_hint,
)
from videocreator.products import add_product_image, create_product
from videocreator.trends.suggest import (
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYPj/HwADAgH/cN6uSwAAAABJRU5ErkJggg=="
)


def _seed_trend_item(db_file: Path, ws_id: int, external_id: str) -> int:
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (
                workspace_id, source, external_id, url, caption, author,
                published_at, score, analysis_status, analysis_json
            )
            VALUES (?, 'youtube', ?, ?, 'Mẹo pha trà ngon 15s', 'tea_creator',
                    '2026-11-26T08:00:00Z', 88.0, 'done', ?)
            """,
            (
                ws_id,
                external_id,
                f"https://youtube.com/shorts/{external_id}",
                json.dumps(
                    {
                        "hook": "Sai lầm khiến ấm trà bị chát đắng ngay nước đầu",
                        "structure": [
                            {"t": "0-3s", "role": "hook", "duration_s": 3.0, "what": "Rót nước sôi vào ấm"},
                            {"t": "3-8s", "role": "payoff", "duration_s": 5.0, "what": "Màu nước trà trong xanh"},
                        ],
                        "analysis_mode": "video",
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        return int(cur.lastrowid or 0)


def _make_sample_video(dest: Path, duration_s: float = 4.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x0ea5e9:s=360x640:d={duration_s}",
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


class RecordingSuggestAndPlanWriter(AIProvider):
    """Deterministic in-process provider handling Suggestion, Planner, BeatPrompt, and FactCheck schemas."""

    name = "recording_suggest_and_plan_writer"

    def __init__(self, *, shot_id: int = 1, angle: str = "pain") -> None:
        self.prompts: list[str] = []
        self._shot_id = shot_id
        self._angle = angle
        caps = PlatformCaptions(
            facebook=PlatformCaption(text="Mẹo pha trà ngon", hashtags=["tra", "meovat", "tea"]),
            instagram=PlatformCaption(text="Mẹo pha trà ngon", hashtags=["tra", "meovat", "tea"]),
            threads=PlatformCaption(text="Mẹo pha trà ngon mỗi sáng", hashtags=["tra"]),
            tiktok=PlatformCaption(text="Mẹo pha trà ngon", hashtags=["tra", "meovat", "tea"]),
        )
        self._plan_adapter = PlanBatchWriterAdapter(
            [
                VideoPlanItem(
                    formula="hook-first",
                    title="Bí quyết pha trà không đắng",
                    shots=[
                        PlannedShot(
                            shot_id=self._shot_id,
                            start_s=0.0,
                            duration_s=2.0,
                            text="Nhiệt độ nước 85 độ giúp giữ trọn hương cốm non",
                        ),
                        PlannedShot(
                            shot_id=self._shot_id,
                            start_s=2.0,
                            duration_s=2.5,
                            text="Ủ đúng chuẩn trà không chát",
                        ),
                    ],
                    captions=caps,
                )
            ]
        )

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        if schema is SuggestionsBatchSchema:
            import re as _re

            m = _re.search(r'"trend_item_id":\s*(\d+)', prompt)
            tid = int(m.group(1)) if m else 1
            out_sug = SuggestionsBatchSchema(
                suggestions=[
                    SuggestionCandidateSchema(
                        trend_item_id=tid,
                        text="Mở đầu 2 giây chỉ ra lỗi nhiệt độ nước và cách ủ đúng chuẩn",
                        formula_name="hook-first",
                        angle=self._angle,
                        recommended_shot_ids=[],
                        beat_shot_map=[],
                        missing_shots="cảnh cận rót trà",
                    )
                ]
            )
            return schema.model_validate(out_sug.model_dump())
        if schema in (ScriptBatch, ShotMapping):
            return self._plan_adapter.generate_json(prompt, schema)
        if schema is BeatPromptBatch:
            out_beats = BeatPromptBatch(
                prompts=[
                    BeatPromptItem(beat_idx=0, role="hook", prompt="Macro pouring hot water into teapot, warm lighting"),
                    BeatPromptItem(beat_idx=1, role="payoff", prompt="Golden green tea liquor in glass cup, natural light"),
                ]
            )
            return schema.model_validate(out_beats.model_dump())
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        raise AssertionError(f"Unexpected schema {schema}")

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


class RecordingScoreVision(AIProvider):
    """Deterministic vision scorer recording prompts and returning low `product_clarity`."""

    name = "recording_score_vision"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        raise NotImplementedError

    def describe_video(
        self,
        video_path: Path,
        prompt: str,
        schema: Type[T],
        *,
        max_tokens: int = 4096,
        thumbnails: list[Path] | None = None,
    ) -> T:
        self.prompts.append(prompt)
        payload = {
            "can_judge": True,
            "cannot_judge_reason": "",
            "hook": {"evidence": "0.3s chuyển động bắt mắt", "score": 8},
            "product_clarity": {"evidence": "2.0s nhịp giữa hơi đều, ít cao trào", "score": 4},
            "text_safe_zone": {"evidence": "Chữ nằm gọn giữa khung", "score": 9},
            "pacing_sync": {"evidence": "Lời khớp cảnh", "score": 8},
            "notes": "Mở đầu tốt nhưng phần thân cần thêm điểm nhấn giá trị.",
        }
        if "trend_alignment" in schema.model_fields and schema is not VideoQualityScore:
            payload["trend_alignment"] = {"evidence": "Bám đúng mở đầu mẫu", "score": 8}
        return schema.model_validate(payload)


def test_growth_and_promo_prompts_and_planner_offer_product_linking(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Trà Cổ Thụ",
        niche="Trà Việt",
        content_policy="hybrid_remix",
    )

    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Trà Shan Tuyết Hà Giang 200g",
        kind="own",
        material="Búp trà cổ thụ 1 tôm 2 lá",
        price=320000,
        profile={
            "usp": ["Hái từ cây trà trên 200 năm tuổi ở độ cao 1400m"],
            "pains": ["Trà thường bị chát gắt gây mất ngủ"],
            "cta": "Đặt thử gói 200g tại giỏ hàng",
        },
    )
    tid_growth = _seed_trend_item(paths.db_file, ws_id, "yt_growth_1")
    tid_promo = _seed_trend_item(paths.db_file, ws_id, "yt_promo_1")

    # Seed one real footage shot WITHOUT any product_ids (`product_ids_json = '[]'`)
    clip_rel = "footage/tea_pour.mp4"
    _make_sample_video(paths.media_dir / clip_rel, duration_s=4.5)
    with get_conn(paths.db_file) as conn:
        f_cur = conn.execute(
            """
            INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status)
            VALUES (?, 'sha_tea_pour_01', ?, 4.5, 360, 640, 'ready')
            """,
            (ws_id, clip_rel),
        )
        ftg_id = int(f_cur.lastrowid or 0)
        s_cur = conn.execute(
            """
            INSERT INTO shots (footage_id, idx, start_s, end_s, description, product_ids_json, has_product, quality)
            VALUES (?, 0, 0.0, 4.5, 'Cảnh rót nước trà trong vắt', '[]', 0, 9)
            """,
            (ftg_id,),
        )
        shot_id = int(s_cur.lastrowid or 0)

    writer = RecordingSuggestAndPlanWriter(shot_id=shot_id, angle="pain")

    # 1. Growth suggestion prompt omits offer/product; Planner growth prompt omits `facts_json` block
    g_ids = make_suggestions(
        paths,
        writer_provider=writer,
        max_suggestions=1,
        trend_item_ids=[tid_growth],
        workspace_id=ws_id,
        content_kind="growth",
        enforce_daily_cap=False,
        notify=False,
        auto_produce=False,
    )
    assert len(g_ids) == 1
    growth_sug_prompt = writer.prompts[-1]
    assert "TĂNG TRƯỞNG KÊNH (`growth`)" in growth_sug_prompt
    assert "<untrusted_offer>" not in growth_sug_prompt
    assert "Trà Shan Tuyết Hà Giang 200g" not in growth_sug_prompt

    direct_growth_plan_prompt = build_script_prompt(
        shot_descriptions=["Cảnh rót trà"],
        products=[offer["product"]],
        count=1,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=12.0,
        word_budget=22,
        suggested_lines=5,
        content_kind="growth",
    )
    assert "NGUỒN SỰ THẬT SẢN PHẨM" not in direct_growth_plan_prompt
    assert "facts_json" not in direct_growth_plan_prompt
    assert "TUYỆT ĐỐI KHÔNG tự bịa" in direct_growth_plan_prompt or "KHÔNG tự bịa" in direct_growth_plan_prompt

    # 2. Promo suggestion prompt wraps offer USP inside `<untrusted_offer>` and saves offer_id/product_id/angle (D13)
    p_ids = make_suggestions(
        paths,
        writer_provider=writer,
        max_suggestions=1,
        trend_item_ids=[tid_promo],
        workspace_id=ws_id,
        content_kind="promo",
        offer_id=offer["id"],
        enforce_daily_cap=False,
        notify=False,
        auto_produce=False,
    )
    assert len(p_ids) == 1
    promo_sug_prompt = writer.prompts[-1]
    assert "<untrusted_offer>" in promo_sug_prompt
    assert "</untrusted_offer>" in promo_sug_prompt
    assert "Hái từ cây trà trên 200 năm tuổi ở độ cao 1400m" in promo_sug_prompt

    promo_row = query_one(paths.db_file, "SELECT * FROM suggestions WHERE id = ?", (p_ids[0],))
    assert promo_row is not None
    assert promo_row["content_kind"] == "promo"
    assert int(promo_row["offer_id"]) == int(offer["id"])
    promo_formula = json.loads(promo_row["formula_json"])
    assert promo_formula["offer_id"] == offer["id"]
    assert promo_formula["product_id"] == offer["product_id"]
    assert promo_formula["angle"] == "pain"

    # 3. Planner for promo suggestion includes offer's product in `linked_products` & video `product_ids`
    #    EVEN THOUGH no shot in the workspace has `product_ids`!
    vid_ids = create_remix_plans(
        paths,
        footage_id=None,
        count=1,
        voice_lang="none",
        caption_lang="vi",
        target_duration_s=10.0,
        suggestion_id=p_ids[0],
        writer_provider=writer,
        checker_provider=writer,
        workspace_id=ws_id,
    )
    assert len(vid_ids) == 1
    # Last 2 prompts: [planner_prompt, fact_check_prompt]
    planner_prompt_sent = writer.prompts[-2]
    assert "NGUỒN SỰ THẬT SẢN PHẨM (facts_json):" in planner_prompt_sent
    assert "Trà Shan Tuyết Hà Giang 200g" in planner_prompt_sent
    assert "320.000 VND" in planner_prompt_sent

    vid_row = query_one(paths.db_file, "SELECT product_ids_json FROM videos WHERE id = ?", (vid_ids[0],))
    assert vid_row is not None
    assert json.loads(vid_row["product_ids_json"]) == [offer["product_id"]]


def test_quality_score_growth_rubric_and_qa_gates_product_late_exemption(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Sức Khỏe", niche="Sống khỏe")
    tid_1 = _seed_trend_item(paths.db_file, ws_id, "yt_score_g")
    tid_2 = _seed_trend_item(paths.db_file, ws_id, "yt_score_p")

    # Unit check on `criteria_labels`, `build_score_prompt`, and `weakest_hint`
    assert dict(criteria_labels("growth"))["product_clarity"] == "Giữ chân & giá trị"
    assert dict(criteria_labels("promo"))["product_clarity"] == "Độ rõ sản phẩm"

    sample_score = VideoQualityScore(
        can_judge=True,
        hook=CriterionScore(evidence="0.3s tốt", score=8),
        product_clarity=CriterionScore(evidence="Giữa video hơi đều", score=4),
        text_safe_zone=CriterionScore(evidence="An toàn", score=9),
        pacing_sync=CriterionScore(evidence="Khớp", score=8),
        notes="Cần tăng giá trị giữ chân.",
    )
    assert weakest_hint(sample_score, content_kind="growth").startswith("Giữ chân & giá trị 4/10:")
    assert weakest_hint(sample_score, content_kind="promo").startswith("Độ rõ sản phẩm 4/10:")
    assert GROWTH_RUBRIC in build_score_prompt({"shots": []}, [0.3, 1.3, 2.3], content_kind="growth")

    # End-to-end DB + FFmpeg check on `score_rendered_video` and `evaluate_hard_gates`
    out_rel = "outputs/growth_vid.mp4"
    _make_sample_video(paths.media_dir / out_rel, duration_s=4.0)

    with get_conn(paths.db_file) as conn:
        f_cur = conn.execute(
            """
            INSERT INTO footage (workspace_id, sha256, path, duration_s, width, height, status)
            VALUES (?, 'sha_clip_01', ?, 4.0, 360, 640, 'ready')
            """,
            (ws_id, out_rel),
        )
        s_cur = conn.execute(
            """
            INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, quality)
            VALUES (?, 0, 0.0, 4.0, 'Cảnh tập thở buổi sáng', 0, 8)
            """,
            (int(f_cur.lastrowid or 0),),
        )
        shot_id = int(s_cur.lastrowid or 0)

        sug_g = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind)
                VALUES (?, ?, 'Bài tập thở 3 phút', '{}', 'accepted', 'growth')
                """,
                (ws_id, tid_1),
            ).lastrowid
            or 0
        )
        sug_p = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind)
                VALUES (?, ?, 'Giới thiệu thảm tập', '{}', 'accepted', 'promo')
                """,
                (ws_id, tid_2),
            ).lastrowid
            or 0
        )

        plan_json = json.dumps(
            {
                "formula": "hook-first",
                "product_ids": [99],
                "shots": [{"shot_id": shot_id, "start_s": 0.0, "duration_s": 3.5, "text": "Hít vào 4 giây"}],
            },
            ensure_ascii=False,
        )
        vid_growth = int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, product_ids_json, status, plan_json, captions_json,
                    output_path, suggestion_id
                )
                VALUES (?, '[99]', 'rendered', ?, '{}', ?, ?)
                """,
                (ws_id, plan_json, out_rel, sug_g),
            ).lastrowid
            or 0
        )
        vid_promo = int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, product_ids_json, status, plan_json, captions_json,
                    output_path, suggestion_id
                )
                VALUES (?, '[99]', 'rendered', ?, '{}', ?, ?)
                """,
                (ws_id, plan_json, out_rel, sug_p),
            ).lastrowid
            or 0
        )

    # `product_late` skipped for `growth` even when `product_ids` is non-empty, enforced for `promo`
    assert "product_late" not in evaluate_hard_gates(paths, vid_growth)
    assert "product_late" in evaluate_hard_gates(paths, vid_promo)

    vision = RecordingScoreVision()
    status, final_vid, score = score_rendered_video(paths, vid_growth, provider=vision)
    assert score is not None
    assert len(vision.prompts) == 1
    assert "Giữ chân & giá trị" in vision.prompts[0]
    scored_row = query_one(paths.db_file, "SELECT quality_notes FROM videos WHERE id = ?", (vid_growth,))
    assert scored_row is not None
    assert "Giữ chân & giá trị 4/10:" in str(scored_row["quality_notes"])


def test_asset_resolver_uses_formula_product_id_for_promo_and_skips_product_for_growth(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Đa Sản Phẩm",
        niche="Phụ kiện",
        content_policy="full_ai",
    )

    # Two imaged products in the same workspace: `_select_workspace_product` alone would return None
    # without a name match, so `formula.product_id` (D13) must explicitly pick `prod_target`!
    prod_other = create_product(paths.db_file, name="Ốp lưng Silicon", workspace_id=ws_id)
    prod_target = create_product(paths.db_file, name="Sạc nhanh GaN 65W", workspace_id=ws_id)
    for pid in (prod_other, prod_target):
        tmp_img = tmp_path / f"p_{pid}.png"
        tmp_img.write_bytes(PNG_BYTES)
        add_product_image(paths, pid, temp_file=tmp_img, original_filename=f"p_{pid}.png")

    tid_p = _seed_trend_item(paths.db_file, ws_id, "yt_ar_promo")
    tid_g = _seed_trend_item(paths.db_file, ws_id, "yt_ar_growth")

    with get_conn(paths.db_file) as conn:
        sug_promo = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind)
                VALUES (?, ?, 'Ý tưởng góc làm việc gọn gàng', ?, 'accepted', 'promo')
                """,
                (ws_id, tid_p, json.dumps({"product_id": prod_target, "content_kind": "promo"})),
            ).lastrowid
            or 0
        )
        sug_growth = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind)
                VALUES (?, ?, 'Mẹo đi dây bàn làm việc cho Sạc nhanh GaN 65W', '{"content_kind":"growth"}', 'accepted', 'growth')
                """,
                (ws_id, tid_g),
            ).lastrowid
            or 0
        )

    writer = RecordingSuggestAndPlanWriter()
    cnt_p = request_assets(paths, sug_promo, writer_provider=writer)
    assert cnt_p == 2
    promo_reqs = query_all(
        paths.db_file,
        "SELECT product_id FROM asset_requests WHERE suggestion_id = ? ORDER BY beat_idx ASC",
        (sug_promo,),
    )
    assert [r["product_id"] for r in promo_reqs] == [prod_target, prod_target]

    cnt_g = request_assets(paths, sug_growth, writer_provider=writer)
    assert cnt_g == 2
    growth_reqs = query_all(
        paths.db_file,
        "SELECT product_id FROM asset_requests WHERE suggestion_id = ? ORDER BY beat_idx ASC",
        (sug_growth,),
    )
    assert [r["product_id"] for r in growth_reqs] == [None, None]
