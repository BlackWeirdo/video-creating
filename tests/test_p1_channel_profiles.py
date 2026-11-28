"""Real SQLite + FastAPI TestClient + deterministic AIProvider tests for WP-1.1 channel profiles (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.channels import (
    channel_brief,
    current_mix,
    evaluate_stage_transition,
    get_channel_profile,
)
from videocreator.db import get_conn, query_one
from videocreator.trends.suggest import (
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
)
from videocreator.workspaces import channel_label, create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class RecordingSuggestWriter(AIProvider):
    """Deterministic in-process writer that records prompts passed to `generate_json`."""

    name = "recording_suggest_writer"

    def __init__(self, trend_item_id: int) -> None:
        self.prompts: list[str] = []
        self._trend_item_id = trend_item_id

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        batch = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=self._trend_item_id,
                    text="Ý tưởng mở đầu 2 giây theo giọng điệu chuyên gia gần gũi",
                    formula_name="hook-first",
                    recommended_shot_ids=[],
                    beat_shot_map=[],
                    missing_shots="",
                )
            ]
        )
        return schema.model_validate(batch.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_default_profile_and_validation_via_api(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Trà Shan Tuyết", niche="Trà cổ thụ")

    with TestClient(app) as client:
        # 1. Default profile matches D4 without writing to DB
        res = client.get(f"/api/v1/workspaces/{ws_id}/channel-profile")
        assert res.status_code == 200, res.text
        prof = res.json()["profile"]
        assert prof["stage"] == "launch"
        assert prof["stage_suggestion"] == ""
        assert prof["daily_post_cap"] == 3
        assert prof["goal_mix"] == {
            "launch": {"growth": 95, "promo": 5},
            "growth": {"growth": 80, "promo": 20},
            "monetize": {"growth": 60, "promo": 40},
        }
        assert prof["current_mix"] == {"growth": 95, "promo": 5}
        assert current_mix(paths.db_file, ws_id) == {"growth": 95, "promo": 5}

        row_count = query_one(
            paths.db_file,
            "SELECT COUNT(*) AS c FROM channel_profiles WHERE workspace_id = ?",
            (ws_id,),
        )
        assert int((row_count or {}).get("c") or 0) == 0

        # 2. Sum != 100 rejected with HTTP 400
        bad_mix = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={"goal_mix": {"launch": {"growth": 80, "promo": 10}}},
        )
        assert bad_mix.status_code == 400

        # 3. Unknown persona key (e.g. presenter_character_id) rejected with HTTP 400
        bad_persona = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "persona": {
                    "voice": "ấm áp",
                    "presenter_character_id": 99,
                }
            },
        )
        assert bad_persona.status_code == 400

        # Unknown stage rule key rejected with HTTP 400
        bad_rule = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={"stage_rules": {"monetize": {"min_revenue": 1000}}},
        )
        assert bad_rule.status_code == 400
        assert "chỉ hỗ trợ 'min_posts', 'min_followers'" in bad_rule.json()["detail"]

        # Out-of-range daily_post_cap rejected with HTTP 400
        bad_cap = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={"daily_post_cap": 25},
        )
        assert bad_cap.status_code == 400

        # Valid update persists and updates current_mix
        ok = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "stage": "growth",
                "daily_post_cap": 4,
                "persona": {
                    "voice": "chuyên gia trà vùng cao, trầm ấm",
                    "audience": "người uống trà 25-45 tuổi",
                    "visual_style": "ánh sáng sương sớm tự nhiên",
                    "do": ["mở đầu bằng cảnh rót trà nóng"],
                    "dont": ["không nói quá về tác dụng chữa bệnh"],
                },
            },
        )
        assert ok.status_code == 200, ok.text
        updated = ok.json()["profile"]
        assert updated["stage"] == "growth"
        assert updated["current_mix"] == {"growth": 80, "promo": 20}
        assert updated["daily_post_cap"] == 4
        assert updated["persona"]["voice"] == "chuyên gia trà vùng cao, trầm ấm"


def test_stage_transition_suggestion_and_confirmation(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gốm Thủ Công", niche="Gốm Việt")
    other_ws_id = create_workspace(paths.db_file, name="Kênh Khác", niche="Khác")

    with TestClient(app) as client:
        r = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "stage": "launch",
                "stage_rules": {"growth": {"min_posts": 30}},
            },
        )
        assert r.status_code == 200

        with get_conn(paths.db_file) as conn:
            cur_acc = conn.execute(
                """
                INSERT INTO accounts (platform, external_id, name, lang, secret_key, workspace_id)
                VALUES ('tiktok', 'tt_gom_01', 'Gom Viet TikTok', 'vi', 'sec_tt', ?)
                """,
                (ws_id,),
            )
            acc_id = int(cur_acc.lastrowid or 0)

            # Seed 29 posted videos + 2 scheduled videos in ws_id, plus 5 posted in other_ws_id
            for idx in range(31):
                cur_vid = conn.execute(
                    """
                    INSERT INTO videos (workspace_id, plan_json, captions_json, status)
                    VALUES (?, '{}', '{}', 'posted')
                    """,
                    (ws_id,),
                )
                vid_id = int(cur_vid.lastrowid or 0)
                st = "posted" if idx < 29 else "scheduled"
                conn.execute(
                    """
                    INSERT INTO posts (video_id, account_id, status, scheduled_at)
                    VALUES (?, ?, ?, '2026-11-25T10:00:00Z')
                    """,
                    (vid_id, acc_id, st),
                )

            for idx in range(5):
                cur_other = conn.execute(
                    """
                    INSERT INTO videos (workspace_id, plan_json, captions_json, status)
                    VALUES (?, '{}', '{}', 'posted')
                    """,
                    (other_ws_id,),
                )
                conn.execute(
                    """
                    INSERT INTO posts (video_id, account_id, status, scheduled_at)
                    VALUES (?, ?, 'posted', '2026-11-25T10:00:00Z')
                    """,
                    (int(cur_other.lastrowid or 0), acc_id),
                )

        # At 29 posted posts in ws_id -> no suggestion yet
        assert evaluate_stage_transition(paths.db_file, ws_id) == ""
        assert get_channel_profile(paths.db_file, ws_id)["stage_suggestion"] == ""

        # Promote one scheduled post in ws_id to 'posted' -> hits 30 posted posts
        with get_conn(paths.db_file) as conn:
            row_sched = conn.execute(
                """
                SELECT p.id FROM posts p
                JOIN videos v ON v.id = p.video_id
                WHERE v.workspace_id = ? AND p.status = 'scheduled'
                LIMIT 1
                """,
                (ws_id,),
            ).fetchone()
            assert row_sched is not None
            conn.execute("UPDATE posts SET status = 'posted' WHERE id = ?", (int(row_sched["id"]),))

        suggested = evaluate_stage_transition(paths.db_file, ws_id)
        assert suggested == "growth"

        prof_before = get_channel_profile(paths.db_file, ws_id)
        assert prof_before["stage"] == "launch"
        assert prof_before["stage_suggestion"] == "growth"

        # User confirms stage transition via API
        conf = client.post(f"/api/v1/workspaces/{ws_id}/channel-profile/confirm-stage")
        assert conf.status_code == 200, conf.text
        prof_after = conf.json()["profile"]
        assert prof_after["stage"] == "growth"
        assert prof_after["stage_suggestion"] == ""
        assert prof_after["current_mix"] == {"growth": 80, "promo": 20}

        # Confirming again when suggestion is empty returns 400
        conf_again = client.post(f"/api/v1/workspaces/{ws_id}/channel-profile/confirm-stage")
        assert conf_again.status_code == 400


def test_make_suggestions_prompt_contains_persona_brief(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Nến Thơm Mộc", niche="Nến thơm")

    with TestClient(app) as client:
        res = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "persona": {
                    "voice": "thư giãn, tinh tế như kể chuyện đêm khuya",
                    "audience": "người làm việc sáng tạo thích decor phòng ngủ",
                    "visual_style": "ánh nến vàng ấm macro",
                    "do": ["quay cận bấc gỗ cháy lách tách"],
                    "dont": ["không dùng nhạc remix chói tai"],
                }
            },
        )
        assert res.status_code == 200

    # `channel_label` signature and output stay unchanged; `channel_brief` appends concise persona
    plain_label = channel_label(paths.db_file, ws_id)
    brief = channel_brief(paths.db_file, ws_id)
    assert plain_label == "Kênh Nến Thơm Mộc (ngành hàng: Nến thơm)"
    assert plain_label in brief
    assert "thư giãn, tinh tế như kể chuyện đêm khuya" in brief
    assert "không dùng nhạc remix chói tai" in brief

    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (
                workspace_id, source, external_id, url, caption, author,
                published_at, score, analysis_status, analysis_json
            )
            VALUES (?, 'youtube', 'yt_candle_1', 'https://youtube.com/shorts/yt_candle_1',
                    'Đốt nến bấc gỗ buổi tối', 'candle_studio', '2026-11-25T08:00:00Z', 92.0, 'done', ?)
            """,
            (
                ws_id,
                json.dumps(
                    {
                        "hook": "Tiếng bấc gỗ nổ lách tách trong 2 giây đầu",
                        "structure": [{"t": "0-3s", "role": "hook", "duration_s": 3.0, "what": "Cận cảnh đốt nến"}],
                        "analysis_mode": "video",
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        tid = int(cur.lastrowid or 0)

    writer = RecordingSuggestWriter(trend_item_id=tid)
    created = make_suggestions(
        paths,
        max_suggestions=1,
        writer_provider=writer,
        workspace_id=ws_id,
    )
    assert len(created) == 1
    assert len(writer.prompts) == 1
    sent_prompt = writer.prompts[0]
    assert "thư giãn, tinh tế như kể chuyện đêm khuya" in sent_prompt
    assert "người làm việc sáng tạo thích decor phòng ngủ" in sent_prompt
    assert "không dùng nhạc remix chói tai" in sent_prompt
