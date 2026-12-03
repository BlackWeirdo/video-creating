"""Real SQLite tests for growth vs promo fact-checking prompts and planner wiring (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from _trend_helpers import PlanBatchWriterAdapter
from videocreator.app import create_app
from videocreator.db import get_conn
from videocreator.offers import create_offer
from videocreator.pipeline.plan_prompts import check_plan_facts
from videocreator.pipeline.planner import create_remix_plans
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class _RecordingFactChecker:
    """Handwritten checker provider capturing prompts and returning an empty `FactCheckResult`."""

    name = "recording_fact_checker"
    route_kind = "local"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.prompts.append(prompt)
        return schema.model_validate({"unverified_claims": []})


def _sample_plan_dict() -> dict[str, Any]:
    cap = {"text": "Mẹo phân biệt bạc 925 tại nhà", "hashtags": ["#meovat"]}
    return {
        "shots": [
            {"shot_id": 1, "start_s": 0.0, "duration_s": 3.0, "text": "Bạn kiểm tra dấu 925 thế nào?"},
            {"shot_id": 2, "start_s": 3.0, "duration_s": 3.0, "text": "Soi kỹ ký hiệu dập chìm trên khóa."},
        ],
        "captions": {p: cap for p in ("facebook", "instagram", "threads", "tiktok")},
    }


def test_check_plan_facts_growth_vs_promo_and_default_prompts(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_fc", start_worker=False)
    paths = app.state.paths
    plan_dict = _sample_plan_dict()

    chk_growth = _RecordingFactChecker()
    assert check_plan_facts(
        paths,
        plan_dict,
        [],
        checker_provider=chk_growth,  # type: ignore[arg-type]
        content_kind="growth",
    ) == []
    p_growth = chk_growth.prompts[0]
    assert "sản phẩm, thương hiệu hoặc cửa hàng cụ thể" in p_growth
    assert "tuyệt đối" in p_growth
    assert "sức khỏe, an toàn, pháp lý" in p_growth
    assert "chỉ mang tính tham khảo" in p_growth
    assert "KHÔNG phải tuyên bố" in p_growth
    assert "chỉ được nói về cảm xúc" not in p_growth

    chk_promo = _RecordingFactChecker()
    assert check_plan_facts(
        paths,
        plan_dict,
        [],
        checker_provider=chk_promo,  # type: ignore[arg-type]
        content_kind="promo",
    ) == []
    p_promo = chk_promo.prompts[0]
    assert "chỉ được nói về cảm xúc" in p_promo
    assert "Mọi thông số cụ thể về chất liệu" in p_promo
    assert "chỉ mang tính tham khảo" in p_promo
    assert "KHÔNG phải tuyên bố" in p_promo

    chk_default = _RecordingFactChecker()
    assert check_plan_facts(
        paths,
        plan_dict,
        [],
        checker_provider=chk_default,  # type: ignore[arg-type]
    ) == []
    assert chk_default.prompts[0] == p_promo


def test_create_remix_plans_passes_content_kind_to_fact_checker(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_planner_fc", start_worker=False)
    paths = app.state.paths
    ws_id = int(create_workspace(paths.db_file, name="Kênh Mẹo Vặt", niche="Trang sức"))
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Bông tai bạc trơn",
        kind="own",
        material="Bạc S925",
    )
    pid = int(offer["product_id"])

    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status)
                VALUES (?, 'footage/fc.mp4', 'sha_fc_1', 20.0, 1080, 1920, 'portrait', ?, 'analysed')
                """,
                (ws_id, f"[{pid}]"),
            ).lastrowid
            or 0
        )
        sids: list[int] = []
        for idx in range(4):
            sid = int(
                conn.execute(
                    """
                    INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (ftg_id, idx, idx * 4.0, (idx + 1) * 4.0, f"Cảnh {idx + 1}", f"[{pid}]"),
                ).lastrowid
                or 0
            )
            sids.append(sid)
        sug_growth = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, 'Mẹo nhận biết bạc thật', '{"formula":"hook-first"}', 'accepted', 'growth')
                """,
                (ws_id,),
            ).lastrowid
            or 0
        )
        sug_promo = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id)
                VALUES (?, 'Giới thiệu bông tai', ?, 'accepted', 'promo', ?)
                """,
                (ws_id, json.dumps({"formula": "demo-result", "offer_id": offer["id"]}), offer["id"]),
            ).lastrowid
            or 0
        )

    cap = {"text": "Mẹo trang sức hằng ngày", "hashtags": ["trangsuc", "bac925", "meovat"]}
    caps = {p: cap for p in ("facebook", "instagram", "threads", "tiktok")}

    checker_growth = _RecordingFactChecker()
    writer_growth = PlanBatchWriterAdapter(
        [
            {
                "formula": "hook-first",
                "title": "Mẹo kiểm tra bạc",
                "shots": [
                    (sids[0], 0.0, 3.5, "Bạn phân biệt bạc thật bằng cách nào?"),
                    (sids[1], 4.0, 3.5, "Quan sát kỹ độ sáng và dấu khắc."),
                ],
                "captions": caps,
            }
        ]
    )
    vids_g = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15.0,
        suggestion_id=sug_growth,
        writer_provider=writer_growth,  # type: ignore[arg-type]
        checker_provider=checker_growth,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids_g) == 1
    assert "sản phẩm, thương hiệu hoặc cửa hàng cụ thể" in checker_growth.prompts[0]
    assert "chỉ được nói về cảm xúc" not in checker_growth.prompts[0]

    checker_promo = _RecordingFactChecker()
    writer_promo = PlanBatchWriterAdapter(
        [
            {
                "formula": "demo-result",
                "title": "Bông tai bạc S925",
                "shots": [
                    (sids[2], 8.0, 3.5, "Đeo nhẹ êm tai suốt cả ngày."),
                    (sids[3], 12.0, 3.5, "Bề mặt sáng bóng tinh tế."),
                ],
                "captions": caps,
            }
        ]
    )
    vids_p = create_remix_plans(
        paths,
        None,
        count=1,
        voice_lang="vi",
        caption_lang="vi",
        target_duration_s=15.0,
        suggestion_id=sug_promo,
        writer_provider=writer_promo,  # type: ignore[arg-type]
        checker_provider=checker_promo,  # type: ignore[arg-type]
        workspace_id=ws_id,
    )
    assert len(vids_p) == 1
    assert "chỉ được nói về cảm xúc" in checker_promo.prompts[0]
