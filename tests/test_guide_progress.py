"""Real SQLite + FastAPI tests for GET /api/v1/guide/progress across content policies."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import execute
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAME_ORIGIN_HEADERS = {"Origin": "http://testserver"}


def test_guide_progress_strict_footage_auto_ticks_each_step(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_strict", start_worker=False)
    db_file = app.state.paths.db_file

    with TestClient(app) as client:
        r0 = client.get("/api/v1/guide/progress?workspace_id=1")
        assert r0.status_code == 200
        body0 = r0.json()
        assert body0["workspace_id"] == 1
        assert body0["content_policy"] == "strict_footage"
        step_ids = [s["id"] for s in body0["steps"]]
        assert step_ids == [
            "welcome",
            "ai_keys",
            "products",
            "footage",
            "first_video",
            "approval",
        ]
        by_id0 = {s["id"]: s for s in body0["steps"]}
        assert by_id0["welcome"]["done"] is False
        assert by_id0["products"]["done"] is False
        assert by_id0["footage"]["done"] is False
        assert by_id0["first_video"]["done"] is False
        assert by_id0["approval"]["done"] is False
        assert body0["all_completed"] is False

        # Complete onboarding wizard + store GEMINI_API_KEY
        rc = client.post(
            "/api/v1/onboarding/complete",
            headers=SAME_ORIGIN_HEADERS,
            json={
                "workspace": {
                    "mode": "update",
                    "id": 1,
                    "name": "Shop Hang That",
                    "niche": "ecommerce",
                    "content_policy": "strict_footage",
                    "approval_mode": "single",
                    "default_aspect_ratio": "9:16",
                },
                "daily_usd": 5.0,
                "secrets": {"GEMINI_API_KEY": "AIzaRealTestKey1234567890"},
            },
        )
        assert rc.status_code == 200

        # Add product + analysed footage + shot + pending video
        prod_id = execute(
            db_file,
            "INSERT INTO products (workspace_id, name, material, facts_json) VALUES (1, ?, ?, ?)",
            ("Áo khoác gió 2 lớp", "Polyester chống thấm", '{"price":"299000"}'),
        )
        foot_id = execute(
            db_file,
            """
            INSERT INTO footage (workspace_id, path, sha256, duration_s, width, height, product_ids_json, status)
            VALUES (1, ?, ?, 12.5, 1080, 1920, ?, 'analysed')
            """,
            ("footage/clip1.mp4", "sha_strict_001", f"[{prod_id}]"),
        )
        execute(
            db_file,
            """
            INSERT INTO shots (footage_id, idx, start_s, end_s, description, has_product, product_ids_json)
            VALUES (?, 0, 0.0, 4.0, 'Cận cảnh khóa kéo chống nước', 1, ?)
            """,
            (foot_id, f"[{prod_id}]"),
        )
        vid_id = execute(
            db_file,
            """
            INSERT INTO videos (workspace_id, footage_id, product_ids_json, status, output_path, duration_s)
            VALUES (1, ?, ?, 'pending_approval', 'renders/v1.mp4', 15.0)
            """,
            (foot_id, f"[{prod_id}]"),
        )

        r1 = client.get("/api/v1/guide/progress?workspace_id=1")
        assert r1.status_code == 200
        body1 = r1.json()
        by_id1 = {s["id"]: s for s in body1["steps"]}
        assert by_id1["welcome"]["done"] is True
        assert by_id1["ai_keys"]["done"] is True
        assert by_id1["products"]["done"] is True
        assert by_id1["footage"]["done"] is True
        assert by_id1["first_video"]["done"] is True
        assert by_id1["approval"]["done"] is False
        assert "1 video chờ" in by_id1["approval"]["detail"]
        assert body1["all_completed"] is False

        # Approve the rendered video -> 6/6 complete!
        execute(db_file, "UPDATE videos SET status = 'approved' WHERE id = ?", (vid_id,))
        r2 = client.get("/api/v1/guide/progress?workspace_id=1")
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2["completed_count"] == 6
        assert body2["total_count"] == 6
        assert body2["all_completed"] is True


def test_guide_progress_adapts_to_hybrid_remix_and_full_ai_workspaces(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_policies", start_worker=False)
    db_file = app.state.paths.db_file

    ws_hybrid = create_workspace(
        db_file,
        name="Kenh Viet Hoa Remix",
        niche="affiliate",
        content_policy="hybrid_remix",
    )
    ws_ai = create_workspace(
        db_file,
        name="Kenh Ke Truyen AI",
        niche="story",
        content_policy="full_ai",
    )

    with TestClient(app) as client:
        client.post(
            "/api/v1/onboarding/complete",
            headers=SAME_ORIGIN_HEADERS,
            json={
                "daily_usd": 5.0,
                "secrets": {"GEMINI_API_KEY": "AIzaPolicyKey123456789"},
            },
        )

        # Hybrid Remix workspace has 6 steps and points first_video CTA to /localize
        rh = client.get(f"/api/v1/guide/progress?workspace_id={ws_hybrid}")
        assert rh.status_code == 200
        bh = rh.json()
        assert bh["content_policy"] == "hybrid_remix"
        assert [s["id"] for s in bh["steps"]] == [
            "welcome",
            "ai_keys",
            "products",
            "footage",
            "first_video",
            "approval",
        ]
        first_vid_step = next(s for s in bh["steps"] if s["id"] == "first_video")
        assert first_vid_step["href"] == "/localize"

        # Full AI workspace has 5 steps (replaces products + footage with ai_assets)
        ra0 = client.get(f"/api/v1/guide/progress?workspace_id={ws_ai}")
        assert ra0.status_code == 200
        ba0 = ra0.json()
        assert ba0["content_policy"] == "full_ai"
        assert [s["id"] for s in ba0["steps"]] == [
            "welcome",
            "ai_keys",
            "ai_assets",
            "first_video",
            "approval",
        ]
        by_ai0 = {s["id"]: s for s in ba0["steps"]}
        assert by_ai0["ai_assets"]["done"] is False

        # Adding a character + approved video in ws_ai completes all 5 steps without touching ws_hybrid
        execute(
            db_file,
            "INSERT INTO characters (workspace_id, name) VALUES (?, ?)",
            (ws_ai, "MC Minh Anh"),
        )
        execute(
            db_file,
            "INSERT INTO videos (workspace_id, status, output_path) VALUES (?, 'approved', 'renders/ai1.mp4')",
            (ws_ai,),
        )

        ra1 = client.get(f"/api/v1/guide/progress?workspace_id={ws_ai}")
        ba1 = ra1.json()
        assert ba1["completed_count"] == 5
        assert ba1["total_count"] == 5
        assert ba1["all_completed"] is True

        # Hybrid workspace remains isolated (its products/videos are still 0)
        rh_after = client.get(f"/api/v1/guide/progress?workspace_id={ws_hybrid}").json()
        assert rh_after["counts"]["videos_rendered"] == 0
        assert rh_after["all_completed"] is False
