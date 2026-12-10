"""Real SQLite + FastAPI TestClient tests for WP-3.6 bio page CTA buttons & UTM handling (no mocks)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.channels.profiles import get_channel_profile, update_channel_profile
from videocreator.tracking.bio_page import publish_bio_page, render_bio_html
from videocreator.workspaces import create_workspace, get_workspace

pytestmark = pytest.mark.local


def test_bio_cta_validation_xss_escape_utm_override_and_reupload_without_links(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_bio_cta", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Tư Vấn", niche="Sức khỏe")
    ws = get_workspace(paths.db_file, ws_id)
    assert ws is not None

    # 1. `javascript:` URL rejected with 400 on PUT /channel-profile
    with TestClient(app) as client:
        bad_res = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "bio_ctas": [
                    {"kind": "zalo", "label": "Chat Zalo", "url": "javascript:alert(1)"}
                ]
            },
        )
        assert bad_res.status_code == 400

        # Valid CTA with `<script>` in label + pre-existing `utm_source=old` in URL -> 200
        ok_res = client.put(
            f"/api/v1/workspaces/{ws_id}/channel-profile",
            json={
                "bio_ctas": [
                    {
                        "kind": "zalo",
                        "label": "Zalo <script>alert(1)</script>",
                        "url": "https://zalo.me/12345?utm_source=old&ref=vip",
                    }
                ]
            },
        )
        assert ok_res.status_code == 200
        prof = ok_res.json()["profile"]
        assert "bio_ctas" in prof
        assert "bio_ctas" not in prof["persona"]

    # 2. render_bio_html escapes `<script>`, overrides `utm_source=bio`, adds UTM params, contains NO JS
    html_out = render_bio_html(ws, [], ctas=get_channel_profile(paths.db_file, ws_id)["bio_ctas"])
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "utm_source=bio" in html_out
    assert "utm_source=old" not in html_out
    assert "utm_medium=cta" in html_out
    assert f"utm_campaign={ws['slug']}" in html_out
    assert "utm_content=zalo" in html_out
    assert "ref=vip" in html_out

    # 3. publish_bio_page uploads even when 0 tracked links exist (D19), then re-uploads on CTA change preserving bio_key
    uploads: list[tuple[str, bytes, str]] = []

    def _uploader(key: str, data: bytes, ctype: str) -> str:
        uploads.append((key, data, ctype))
        return f"https://bio.example.com/{key}"

    pub1 = publish_bio_page(paths, ws_id, uploader=_uploader, force=False)
    assert pub1["changed"] is True
    assert len(uploads) == 1
    first_key = pub1["bio_key"]
    first_bytes = uploads[0][1]

    # Updating CTA triggers a new upload (hash changed) with the exact same `bio_key`
    update_channel_profile(
        paths.db_file,
        ws_id,
        {
            "bio_ctas": [
                {
                    "kind": "telegram",
                    "label": "Kênh Telegram",
                    "url": "https://t.me/kenhtuvan",
                }
            ]
        },
    )
    pub2 = publish_bio_page(paths, ws_id, uploader=_uploader, force=False)
    assert pub2["changed"] is True
    assert pub2["bio_key"] == first_key
    assert len(uploads) == 2
    assert uploads[1][1] != first_bytes
