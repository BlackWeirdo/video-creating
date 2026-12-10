"""Real SQLite + FastAPI TestClient + FakeMuseGatewayServer tests for WP-3.5 AI Presenter (D18, no mocks)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.app import create_app
from videocreator.channels.profiles import get_channel_profile, update_channel_profile
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all
from videocreator.jsonutil import loads_or
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.pipeline.assets.beats import BeatPromptBatch
from videocreator.pipeline.assets.requests import request_assets
from videocreator.pipeline.characters import create_character, save_character_ref_image
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


class _PresenterBeatWriter:
    """Handwritten deterministic writer inspecting prompt & returning presenter + ai_broll prompts."""

    name = "local_presenter_writer"
    route_kind = "local"

    def __init__(self) -> None:
        self.prompts_seen: list[str] = []

    def generate_json(self, prompt: str, schema: Any) -> Any:
        self.prompts_seen.append(prompt)
        assert schema is BeatPromptBatch
        return schema.model_validate(
            {
                "prompts": [
                    {
                        "beat_idx": 0,
                        "role": "hook",
                        "prompt": "Channel presenter speaking directly into camera in warm daylight, smooth subtle push-in.",
                    },
                    {
                        "beat_idx": 1,
                        "role": "broll",
                        "prompt": "Cozy home desk scene with gentle morning light and clean composition, no text.",
                    },
                ]
            }
        )


def _make_ref_png(dest: Path) -> bytes:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x10b981:s=256x256:d=0.1",
            "-frames:v",
            "1",
            "-c:v",
            "png",
            str(dest),
        ]
    )
    return dest.read_bytes()


def _seed_presenter_suggestion(db_file: Path, ws_id: int) -> int:
    formula = {
        "formula": "presenter-hook",
        "content_kind": "growth",
        "beats": [
            {
                "role": "hook",
                "duration_s": 4.0,
                "visual_source": "presenter",
                "description": "Người dẫn giới thiệu chủ đề trực tiếp trước ống kính",
                "shot_id": None,
                "product_visible": False,
            },
            {
                "role": "broll",
                "duration_s": 4.0,
                "visual_source": "ai_broll",
                "description": "Cảnh minh họa không gian làm việc",
                "shot_id": None,
                "product_visible": False,
            },
        ],
    }
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind)
                VALUES (?, 'Video người dẫn AI', ?, 'accepted', 'growth')
                """,
                (ws_id, json.dumps(formula, ensure_ascii=False)),
            ).lastrowid
            or 0
        )


def test_presenter_character_ref_attached_only_to_presenter_beat_and_legacy_fallback_when_unset(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_presenter", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.mode = "local_sidecar"
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        save_settings(paths.config_file, cfg)

        ws_with_pres = create_workspace(
            paths.db_file,
            name="Kênh Có Người Dẫn",
            content_policy="full_ai",
        )
        ws_no_pres = create_workspace(
            paths.db_file,
            name="Kênh Chưa Có Người Dẫn",
            content_policy="full_ai",
        )

        char_a = create_character(
            paths,
            workspace_id=ws_with_pres,
            name="MC Minh Anh",
            appearance_prompt="Nữ MC trẻ trung mặc áo blazer sáng màu",
        )
        png_bytes = _make_ref_png(tmp_path / "mc_ref.png")
        save_character_ref_image(
            paths,
            int(char_a["id"]),
            filename="mc_ref.png",
            data=png_bytes,
        )

        # Cross-workspace character assignment rejected with HTTP 400
        with TestClient(app) as client:
            bad_res = client.put(
                f"/api/v1/workspaces/{ws_no_pres}/channel-profile",
                json={"presenter_character_id": int(char_a["id"])},
            )
            assert bad_res.status_code == 400
            assert "Nhân vật người dẫn không thuộc kênh này" in bad_res.json()["detail"]

        update_channel_profile(
            paths.db_file,
            ws_with_pres,
            {
                "presenter_character_id": int(char_a["id"]),
                "persona": {"voice": "Tự tin, gần gũi"},
            },
        )
        prof = get_channel_profile(paths.db_file, ws_with_pres)
        assert prof["presenter_character_id"] == int(char_a["id"])
        assert "presenter_character_id" not in prof["persona"]

        # 1. Channel with presenter -> beat `presenter` has character ref; beat `ai_broll` has no character ref
        sug_1 = _seed_presenter_suggestion(paths.db_file, ws_with_pres)
        writer = _PresenterBeatWriter()
        cnt1 = request_assets(paths, sug_1, writer_provider=writer)
        assert cnt1 == 2
        assert len(writer.prompts_seen) == 1
        assert "MC Minh Anh" in writer.prompts_seen[0]
        assert "Tự tin, gần gũi" in writer.prompts_seen[0]

        tasks_1 = query_all(
            paths.db_file,
            "SELECT * FROM muse_tasks WHERE ref_type = 'suggestion' AND ref_id = ? ORDER BY id ASC",
            (sug_1,),
        )
        assert len(tasks_1) == 2
        refs_beat0 = loads_or(tasks_1[0]["refs_json"], [])
        refs_beat1 = loads_or(tasks_1[1]["refs_json"], [])
        assert {"type": "character", "id": int(char_a["id"])} in refs_beat0
        assert all(r.get("type") != "character" for r in refs_beat1)

        # Dispatcher submits successfully to FakeMuseGatewayServer with resolved data: URL ref
        dispatched = run_muse_dispatcher_tick(paths)
        assert dispatched["submitted_now"] >= 1
        assert len(gw.state.submitted_payloads) >= 2
        assert len(gw.state.submitted_payloads[0].get("images") or []) == 1
        assert gw.state.submitted_payloads[0]["images"][0].startswith(
            "data:image/png;base64,"
        )
        assert len(gw.state.submitted_payloads[1].get("images") or []) == 0

        # 2. Channel without presenter -> `presenter` beat falls back to legacy behavior (no character ref)
        sug_2 = _seed_presenter_suggestion(paths.db_file, ws_no_pres)
        writer_2 = _PresenterBeatWriter()
        cnt2 = request_assets(paths, sug_2, writer_provider=writer_2)
        assert cnt2 == 2
        tasks_2 = query_all(
            paths.db_file,
            "SELECT * FROM muse_tasks WHERE ref_type = 'suggestion' AND ref_id = ? ORDER BY id ASC",
            (sug_2,),
        )
        assert len(tasks_2) == 2
        assert loads_or(tasks_2[0]["refs_json"], []) == []

        # 3. `strict_footage` workspace remains blocked from AI generation even when presenter is configured
        ws_strict = create_workspace(
            paths.db_file,
            name="Kênh Footage Thật",
            content_policy="strict_footage",
        )
        char_s = create_character(paths, workspace_id=ws_strict, name="MC Strict")
        update_channel_profile(
            paths.db_file,
            ws_strict,
            {"presenter_character_id": int(char_s["id"])},
        )
        sug_s = _seed_presenter_suggestion(paths.db_file, ws_strict)
        with pytest.raises(PermissionError):
            request_assets(paths, sug_s, writer_provider=_PresenterBeatWriter())
