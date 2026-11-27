"""Real SQLite + FastAPI TestClient tests for WP-1.0 workspace-scoped `watch_items` (no mocks)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import DEFAULT_MIGRATIONS_DIR, get_conn, migrate, query_all
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def test_two_workspaces_can_watch_same_item_independently(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    # Enable YouTube source in test secrets so `/api/v1/watchlist` treats `youtube` as `ready`
    app.state.secrets.set("YOUTUBE_API_KEY", "yt_dummy_local_key")

    ws_a = create_workspace(paths.db_file, name="Kênh Trà A", slug="kenh-tra-a")
    ws_b = create_workspace(paths.db_file, name="Kênh Trà B", slug="kenh-tra-b")

    with TestClient(app) as client:
        r_a = client.post(
            "/api/v1/watchlist",
            json={
                "workspace_id": ws_a,
                "source": "youtube",
                "kind": "keyword",
                "value": "tra o long cao son",
            },
        )
        assert r_a.status_code == 201, r_a.text
        item_a = r_a.json()["item"]
        assert int(item_a["workspace_id"]) == ws_a

        r_b = client.post(
            "/api/v1/watchlist",
            json={
                "workspace_id": ws_b,
                "source": "youtube",
                "kind": "keyword",
                "value": "tra o long cao son",
            },
        )
        assert r_b.status_code == 201, r_b.text
        item_b = r_b.json()["item"]
        assert int(item_b["workspace_id"]) == ws_b
        assert int(item_b["id"]) != int(item_a["id"])

        rows = query_all(
            paths.db_file,
            "SELECT id, workspace_id, enabled, value FROM watch_items WHERE value = 'tra o long cao son' ORDER BY id ASC",
        )
        assert len(rows) == 2
        assert [int(r["workspace_id"]) for r in rows] == [ws_a, ws_b]

        # Disable B's row, then re-submit on A -> B's row stays disabled and owned by B
        p_b = client.patch(f"/api/v1/watchlist/{item_b['id']}", json={"enabled": False})
        assert p_b.status_code == 200

        r_a_again = client.post(
            "/api/v1/watchlist",
            json={
                "workspace_id": ws_a,
                "source": "youtube",
                "kind": "keyword",
                "value": "tra o long cao son",
            },
        )
        assert r_a_again.status_code == 201
        assert int(r_a_again.json()["item"]["id"]) == int(item_a["id"])

        rows_after = query_all(
            paths.db_file,
            "SELECT id, workspace_id, enabled FROM watch_items WHERE value = 'tra o long cao son' ORDER BY id ASC",
        )
        assert rows_after == [
            {"id": int(item_a["id"]), "workspace_id": ws_a, "enabled": 1},
            {"id": int(item_b["id"]), "workspace_id": ws_b, "enabled": 0},
        ]

        # Legacy `/watchlist/add` inserts cleanly into workspace 1 without stealing ws_a / ws_b rows
        leg = client.post(
            "/watchlist/add",
            data={"source": "youtube", "kind": "keyword", "value": "tra o long cao son"},
            follow_redirects=False,
        )
        assert leg.status_code == 303
        rows_three = query_all(
            paths.db_file,
            "SELECT workspace_id FROM watch_items WHERE value = 'tra o long cao son' ORDER BY workspace_id ASC",
        )
        assert [int(r["workspace_id"]) for r in rows_three] == [1, ws_a, ws_b]


def test_migration_038_preserves_existing_watch_item_ids_and_rows(tmp_path: Path) -> None:
    pre_038_dir = tmp_path / "migs_037"
    pre_038_dir.mkdir(parents=True, exist_ok=True)
    for sql_file in sorted(DEFAULT_MIGRATIONS_DIR.glob("*.sql")):
        num = int(sql_file.name.split("_", 1)[0])
        if num <= 37:
            shutil.copy2(sql_file, pre_038_dir / sql_file.name)

    db_file = tmp_path / "legacy_037.db"
    ver_before = migrate(db_file, migrations_dir=pre_038_dir)
    assert ver_before == 37

    ws2 = create_workspace(db_file, name="WS Hai", slug="ws-hai")
    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO watch_items (id, source, kind, value, enabled, created_at, workspace_id)
            VALUES
                (5, 'youtube', 'keyword', 'gom bat trang', 1, '2026-11-20T01:00:00Z', 1),
                (12, 'tiktok', 'hashtag', 'trangsucbac', 0, '2026-11-21T02:00:00Z', ?),
                (29, 'facebook', 'page', 'xuonggomviet', 1, '2026-11-22T03:00:00Z', 1)
            """,
            (ws2,),
        )

    ver_after = migrate(db_file)
    assert ver_after >= 38

    migrated_rows = query_all(
        db_file,
        "SELECT id, source, kind, value, enabled, created_at, workspace_id FROM watch_items ORDER BY id ASC",
    )
    assert migrated_rows == [
        {
            "id": 5,
            "source": "youtube",
            "kind": "keyword",
            "value": "gom bat trang",
            "enabled": 1,
            "created_at": "2026-11-20T01:00:00Z",
            "workspace_id": 1,
        },
        {
            "id": 12,
            "source": "tiktok",
            "kind": "hashtag",
            "value": "trangsucbac",
            "enabled": 0,
            "created_at": "2026-11-21T02:00:00Z",
            "workspace_id": ws2,
        },
        {
            "id": 29,
            "source": "facebook",
            "kind": "page",
            "value": "xuonggomviet",
            "enabled": 1,
            "created_at": "2026-11-22T03:00:00Z",
            "workspace_id": 1,
        },
    ]

    # Workspace `ws2` can now also watch `'gom bat trang'` without colliding with id=5 in workspace 1
    with get_conn(db_file) as conn:
        conn.execute(
            "INSERT INTO watch_items (source, kind, value, enabled, workspace_id) VALUES ('youtube', 'keyword', 'gom bat trang', 1, ?)",
            (ws2,),
        )
    assert len(query_all(db_file, "SELECT id FROM watch_items")) == 4
