"""Real SQLite + FastAPI TestClient + deterministic AIProvider tests for WP-1.4 Channel Bootstrap (no mocks)."""
from __future__ import annotations

from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.channels.bootstrap import (
    BootstrapHotThresholdsSchema,
    BootstrapPersonaSchema,
    BootstrapWatchItemSchema,
    ChannelBootstrapDraftSchema,
    bootstrap_channel,
)
from videocreator.db import get_conn, query_all, query_one
from videocreator.workspaces import create_workspace, get_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class DeterministicBootstrapWriter(AIProvider):
    """In-process deterministic writer returning watch items across ready + non-ready sources."""

    name = "deterministic_bootstrap_writer"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        draft = ChannelBootstrapDraftSchema(
            watch_items=[
                BootstrapWatchItemSchema(source="youtube", kind="keyword", value="cà phê đặc sản pha tay"),
                BootstrapWatchItemSchema(source="youtube", kind="keyword", value="máy pha cà phê mini"),
                BootstrapWatchItemSchema(source="youtube", kind="keyword", value="cold brew ủ lạnh tại nhà"),
                BootstrapWatchItemSchema(source="youtube", kind="keyword", value="review hạt arabica cầu đất"),
                BootstrapWatchItemSchema(source="youtube", kind="account", value="UC1234567890abcdef"),
                # Locked source (no APIFY_API_TOKEN configured) -> must be filtered out of draft
                BootstrapWatchItemSchema(source="tiktok", kind="hashtag", value="#caphedacsan"),
            ],
            hot_thresholds=BootstrapHotThresholdsSchema(
                min_views=22000,
                min_outlier_mult=1.9,
            ),
            persona=BootstrapPersonaSchema(
                voice="barista thực chiến, truyền cảm hứng nhưng ngắn gọn",
                audience="người uống cà phê hạt văn phòng 24-40 tuổi",
                visual_style="cận cảnh dòng chảy crema vàng óng dưới nắng sáng",
                do=["mở đầu bằng tiếng xay hạt hoặc chiết xuất espresso"],
                dont=["không chê bai cà phê truyền thống"],
            ),
        )
        return schema.model_validate(draft.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def test_bootstrap_draft_is_read_only_and_apply_is_workspace_isolated(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    # Configure ONLY YouTube key so `youtube` is `ready` while `tiktok`/`facebook` stay `locked`
    app.state.secrets.set("YOUTUBE_API_KEY", "AIzaSyA12345678901234567890123456789012")

    ws_a = create_workspace(paths.db_file, name="Kênh Cà Phê Thủ Công", niche="general")
    ws_b = create_workspace(paths.db_file, name="Kênh Cà Phê Đối Thủ", niche="Cà phê")

    # Seed an existing watch item on Workspace B with the SAME `(youtube, keyword, 'máy pha cà phê mini')` disabled
    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO watch_items (source, kind, value, enabled, workspace_id)
            VALUES ('youtube', 'keyword', 'máy pha cà phê mini', 0, ?)
            """,
            (ws_b,),
        )
        ws_b_watch_id = int(cur.lastrowid or 0)

    writer = DeterministicBootstrapWriter()
    draft = bootstrap_channel(
        paths,
        ws_a,
        niche="Cà phê đặc sản tại nhà",
        secrets=app.state.secrets,
        writer_provider=writer,
    )

    # 1. Draft schema & filtering to `ready` sources ONLY (`tiktok` was locked -> filtered out)
    assert draft["workspace_id"] == ws_a
    assert draft["niche"] == "Cà phê đặc sản tại nhà"
    assert draft["ready_sources"] == ["youtube"]
    assert len(draft["watch_items"]) == 5
    assert all(it["source"] == "youtube" for it in draft["watch_items"])
    assert draft["hot_thresholds"] == {"min_views": 22000, "min_outlier_mult": 1.9}
    assert draft["persona"]["voice"] == "barista thực chiến, truyền cảm hứng nhưng ngắn gọn"

    # 2. `bootstrap_channel` MUST NOT write anything to DB
    ws_a_before = get_workspace(paths.db_file, ws_a)
    assert ws_a_before is not None and ws_a_before["niche"] == "general"
    assert (
        int(
            (
                query_one(
                    paths.db_file,
                    "SELECT COUNT(*) AS c FROM watch_items WHERE workspace_id = ?",
                    (ws_a,),
                )
                or {}
            ).get("c")
            or 0
        )
        == 0
    )
    assert (
        int(
            (
                query_one(
                    paths.db_file,
                    "SELECT COUNT(*) AS c FROM channel_profiles WHERE workspace_id = ?",
                    (ws_a,),
                )
                or {}
            ).get("c")
            or 0
        )
        == 0
    )
    assert (
        int(
            (
                query_one(
                    paths.db_file,
                    "SELECT COUNT(*) AS c FROM trend_auto_configs WHERE workspace_id = ?",
                    (ws_a,),
                )
                or {}
            ).get("c")
            or 0
        )
        == 0
    )

    # 3. Apply a ticked subset of 3 watch items via API
    ticked = draft["watch_items"][:3]  # Includes `'máy pha cà phê mini'`
    with TestClient(app) as client:
        res = client.post(
            f"/api/v1/workspaces/{ws_a}/bootstrap/apply",
            json={"draft": draft, "selected_watch_items": ticked},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["watch_items_applied"] == 3
        assert body["workspace"]["niche"] == "Cà phê đặc sản tại nhà"
        assert body["auto_hunter_config"]["min_views"] == 22000
        assert body["auto_hunter_config"]["min_outlier_mult"] == 1.9
        assert body["profile"]["persona"]["voice"] == "barista thực chiến, truyền cảm hứng nhưng ngắn gọn"

    # Workspace A has exactly the 3 ticked watch items enabled
    ws_a_rows = query_all(
        paths.db_file,
        "SELECT source, kind, value, enabled FROM watch_items WHERE workspace_id = ? ORDER BY id ASC",
        (ws_a,),
    )
    assert [r["value"] for r in ws_a_rows] == [
        "cà phê đặc sản pha tay",
        "máy pha cà phê mini",
        "cold brew ủ lạnh tại nhà",
    ]
    assert all(int(r["enabled"]) == 1 for r in ws_a_rows)

    # Workspace B's watch item with the SAME value remains 100% untouched (enabled=0, same id & workspace)
    ws_b_row = query_one(
        paths.db_file,
        "SELECT id, workspace_id, value, enabled FROM watch_items WHERE id = ?",
        (ws_b_watch_id,),
    )
    assert ws_b_row == {
        "id": ws_b_watch_id,
        "workspace_id": ws_b,
        "value": "máy pha cà phê mini",
        "enabled": 0,
    }
