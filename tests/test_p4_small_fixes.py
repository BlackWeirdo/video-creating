"""Real SQLite + FastAPI TestClient tests for WP-4.7 channel info and silent bio refresh when R2 unconfigured (no mocks)."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.channels import update_channel_profile
from videocreator.posting.storage_r2 import is_r2_configured
from videocreator.tracking.bio_page import refresh_all_bio_pages
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def test_patch_workspace_updates_name_niche_and_tg_chat_id(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_ws_patch", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Cũ", niche="general")

    with TestClient(app) as client:
        res = client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={
                "name": "Kênh Mới",
                "niche": "Gia dụng thông minh",
                "tg_chat_id": "-100987654321",
            },
        )
        assert res.status_code == 200
        ws_after = res.json()["workspace"]
        assert ws_after["name"] == "Kênh Mới"
        assert ws_after["niche"] == "Gia dụng thông minh"
        assert ws_after["tg_chat_id"] == "-100987654321"

        res_get = client.get(f"/api/v1/workspaces/{ws_id}")
        assert res_get.status_code == 200
        ws_get = res_get.json()["workspace"]
        assert ws_get["name"] == "Kênh Mới"
        assert ws_get["niche"] == "Gia dụng thông minh"
        assert ws_get["tg_chat_id"] == "-100987654321"


def test_refresh_all_bio_pages_skips_quietly_when_r2_unconfigured(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_bio_skip", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Có CTA", niche="Đồ bếp")
    update_channel_profile(
        paths.db_file,
        ws_id,
        {"bio_ctas": [{"kind": "zalo", "label": "Nhắn Zalo", "url": "https://zalo.me/123"}]},
        actor="test",
    )

    assert is_r2_configured(paths) is False

    records: list[logging.LogRecord] = []

    class _ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    bio_logger = logging.getLogger("videocreator.tracking.bio_page")
    handler = _ListHandler(level=logging.INFO)
    prev_level = bio_logger.level
    bio_logger.setLevel(logging.INFO)
    bio_logger.addHandler(handler)
    try:
        changed = refresh_all_bio_pages(paths)
    finally:
        bio_logger.removeHandler(handler)
        bio_logger.setLevel(prev_level)

    assert changed == 0
    assert any(
        rec.levelno == logging.INFO
        and "R2 chưa cấu hình; bỏ qua làm mới trang bio" in rec.getMessage()
        for rec in records
    )

    # Once R2 secrets and config are set, is_r2_configured returns True
    from videocreator.config import load_settings, save_settings
    from videocreator.secrets_store import SecretsStore

    sec = SecretsStore(paths.secrets_file)
    sec.set("R2_ACCOUNT_ID", "acc_123")
    sec.set("R2_ACCESS_KEY_ID", "key_123")
    sec.set("R2_SECRET_ACCESS_KEY", "secret_123")
    cfg = load_settings(paths.config_file)
    cfg.r2.bucket = "bio-bucket"
    cfg.r2.public_base = "https://bio.example.com"
    save_settings(paths.config_file, cfg)

    assert is_r2_configured(paths) is True
