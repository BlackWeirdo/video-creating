"""Trends `/api/v1` endpoints: manual analyse route and analysis status serialization."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.db import get_conn
from _trend_helpers import _add_item, _jobs, _make_app, _status


@pytest.mark.local
def test_analyse_route_enqueues_job_and_404s_missing(tmp_path: Path) -> None:
    app, paths = _make_app(tmp_path)
    a = _add_item(paths, "youtube", "a", 5)
    with TestClient(app) as client:
        r = client.post(f"/api/v1/trends/{a}/analyse")
        assert r.status_code == 200 and r.json()["queued"] is True
        assert [j["ref_id"] for j in _jobs(paths, "queued")] == [a]
        assert _status(paths, a) == "queued"

        r = client.post("/api/v1/trends/99999/analyse")
        assert r.status_code == 404


@pytest.mark.local
def test_trends_api_serializes_analysis_states(tmp_path: Path) -> None:
    app, paths = _make_app(tmp_path)
    none_id = _add_item(paths, "youtube", "n", 1)
    queued_id = _add_item(paths, "youtube", "q", 2)
    running_id = _add_item(paths, "youtube", "r", 3)
    failed_id = _add_item(paths, "youtube", "f", 4)
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_items SET analysis_status = 'queued' WHERE id = ?", (queued_id,))
        conn.execute("UPDATE trend_items SET analysis_status = 'running' WHERE id = ?", (running_id,))
        conn.execute(
            "UPDATE trend_items SET analysis_status = 'failed', analysis_error = 'boom-xyz' WHERE id = ?",
            (failed_id,),
        )
    with TestClient(app) as client:
        r = client.get("/api/v1/trends?source=youtube")
    assert r.status_code == 200
    by_id = {int(t["id"]): t for t in r.json()["trends"]}
    assert by_id[none_id]["analysis_status"] == "pending"
    assert by_id[queued_id]["analysis_status"] == "queued"
    assert by_id[running_id]["analysis_status"] == "running"
    assert by_id[failed_id]["analysis_status"] == "failed"
    assert by_id[failed_id]["analysis_error"] == "boom-xyz"
