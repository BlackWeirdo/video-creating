"""Real SQLite + FakeMuseGatewayServer (no mocks) tests for Muse R1-R3 dispatch recovery."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.app import create_app
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.muse_gateway.client import MuseGatewayClient
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.muse_gateway.errors import MuseGatewayError, MuseNotFound
from videocreator.muse_gateway.store import (
    claim_muse_task_for_import,
    create_muse_task,
    get_muse_task,
    recover_interrupted_muse_imports,
    update_muse_task,
)
from videocreator.paths import AppPaths
from videocreator.pipeline.asset_resolver import (
    ASSET_RESOLVER_PURPOSE,
    list_stale_asset_request_task_ids,
    reconcile_stale_asset_requests,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def _init_paths_for_fake(tmp_path: Path, base_url: str, *, max_attempts: int = 3) -> AppPaths:
    paths = AppPaths(tmp_path / "app_data")
    paths.ensure_dirs()
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.muse_gateway.enabled = True
    cfg.muse_gateway.mode = "local_sidecar"
    cfg.muse_gateway.base_url = base_url
    cfg.muse_gateway.max_parallel = 4
    cfg.muse_gateway.renders_per_account = 2
    cfg.muse_gateway.max_attempts = max_attempts
    cfg.muse_gateway.use_webhook = False
    save_settings(paths.config_file, cfg)
    return paths


def test_get_task_missing_raises_muse_not_found_subclass(tmp_path: Path) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        cfg = load_settings(paths.config_file).muse_gateway
        client = MuseGatewayClient(cfg)

        with pytest.raises(MuseNotFound) as exc_info:
            client.get_task("gw-missing")
        assert isinstance(exc_info.value, MuseGatewayError)
        assert "404" in str(exc_info.value)


def test_evicted_404_task_is_resubmitted_with_incremented_attempt_in_same_tick(
    tmp_path: Path,
) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        task = create_muse_task(
            paths.db_file,
            workspace_id=1,
            kind="video",
            prompt="Cận cảnh trang sức bạc trên bàn gỗ ấm",
        )
        tid = int(task["id"])

        tick1 = run_muse_dispatcher_tick(paths)
        assert tick1["submitted_now"] == 1
        sub1 = get_muse_task(paths.db_file, tid)
        assert sub1 is not None
        assert sub1["status"] == "submitted"
        old_gw_id = str(sub1["gateway_task_id"])
        assert old_gw_id in gw.state.tasks

        # Simulate gateway restart / eviction from the 500-task history ring
        del gw.state.tasks[old_gw_id]

        tick2 = run_muse_dispatcher_tick(paths)
        assert tick2["submitted_now"] == 1
        sub2 = get_muse_task(paths.db_file, tid)
        assert sub2 is not None
        assert sub2["status"] == "submitted"
        assert int(sub2["attempt"]) == 1
        assert str(sub2["gateway_task_id"]) != old_gw_id
        assert len(gw.state.submitted_payloads) == 2
        assert str(gw.state.submitted_payloads[-1]["idempotency_key"]).endswith("-a1")


def _seed_hybrid_suggestion(paths: AppPaths, *, suggestion_id: int = 701) -> tuple[int, int]:
    ws_id = int(
        create_workspace(
            paths.db_file,
            name=f"Kênh Phụ Kiện {suggestion_id}",
            slug=f"phu-kien-{suggestion_id}",
            content_policy="hybrid_remix",
        )
    )
    analysis = {
        "hook": "Cận cảnh phụ kiện bạc tinh tế",
        "structure": [
            {"t": "0-4s", "duration_s": 4.0, "role": "hook", "what": "Cận cảnh bàn tay mở hộp quà"}
        ],
        "cut_pace_s": 4.0,
        "music_mood": "Nhẹ nhàng",
        "why_it_works": "Mở đầu gần gũi",
        "analysis_mode": "video",
        "reference_duration_s": 10.0,
    }
    trend_id = suggestion_id + 1000
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (
                id, workspace_id, source, external_id, url, author,
                caption, published_at, score, analysis_json, analysis_status
            )
            VALUES (?, ?, 'tiktok', ?, ?, 'silver_shop', 'Gợi ý quà tặng',
                    '2026-12-05T00:00:00Z', 88.0, ?, 'done')
            """,
            (
                trend_id,
                ws_id,
                f"tt_rec_{suggestion_id}",
                f"https://tiktok.com/@silver/video/{trend_id}",
                json.dumps(analysis, ensure_ascii=False),
            ),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES (?, ?, ?, 'Đề xuất cảnh mở hộp phụ kiện bạc',
                    '{"formula":"hook","recommended_shot_ids":[]}', 'accepted')
            """,
            (suggestion_id, ws_id, trend_id),
        )
    return ws_id, suggestion_id


def _insert_asset_request(
    paths: AppPaths,
    *,
    workspace_id: int,
    suggestion_id: int,
    beat_idx: int,
    muse_task_id: int,
    status: str = "generating",
    shot_id: int | None = None,
    product_id: int | None = None,
) -> int:
    with get_conn(paths.db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO asset_requests (
                workspace_id, suggestion_id, beat_idx, role, prompt,
                product_id, muse_task_id, shot_id, status, attempts
            )
            VALUES (?, ?, ?, 'hook', 'Cảnh mở hộp quà nhẹ nhàng', ?, ?, ?, ?, 1)
            """,
            (workspace_id, suggestion_id, beat_idx, product_id, muse_task_id, shot_id, status),
        )
        return int(cur.lastrowid)


def test_recover_interrupted_muse_imports_reimports_succeeded_task(tmp_path: Path) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        task = create_muse_task(
            paths.db_file,
            workspace_id=1,
            kind="video",
            prompt="Cảnh đóng gói quà tặng trên bàn sáng",
        )
        tid = int(task["id"])

        run_muse_dispatcher_tick(paths)
        sub = get_muse_task(paths.db_file, tid)
        assert sub is not None and sub["status"] == "submitted"
        gw_id = str(sub["gateway_task_id"])

        # Simulate gateway finishing while app was stuck in `importing`
        gw.state.tasks[gw_id]["status"] = "succeeded"
        gw.state.tasks[gw_id]["duration_sec"] = 2.2
        gw.state.tasks[gw_id]["url"] = "/api/media/sample.mp4"
        gw.state.tasks[gw_id]["media"] = [
            {"url": "/api/media/sample.mp4", "kind": "video", "duration_sec": 2.2}
        ]
        assert claim_muse_task_for_import(paths.db_file, tid) is True
        assert get_muse_task(paths.db_file, tid)["status"] == "importing"  # type: ignore[index]

        recovered = recover_interrupted_muse_imports(paths.db_file)
        assert recovered == 1
        after_recover = get_muse_task(paths.db_file, tid)
        assert after_recover is not None and after_recover["status"] == "submitted"

        tick = run_muse_dispatcher_tick(paths)
        assert tick["completed_now"] == 1
        done = get_muse_task(paths.db_file, tid)
        assert done is not None
        assert done["status"] == "succeeded"
        assert done["shot_id"] is not None


def test_reconcile_stale_failed_task_marks_request_failed_and_enqueues_plan(
    tmp_path: Path,
) -> None:
    paths = AppPaths(tmp_path / "app_data")
    paths.ensure_dirs()
    migrate(paths.db_file)
    ws_id, sid = _seed_hybrid_suggestion(paths, suggestion_id=702)

    task = create_muse_task(
        paths.db_file,
        workspace_id=ws_id,
        kind="video",
        purpose=ASSET_RESOLVER_PURPOSE,
        ref_type="suggestion",
        ref_id=sid,
        prompt="Cảnh phụ kiện bạc bị lỗi",
    )
    tid = int(task["id"])
    update_muse_task(paths.db_file, tid, status="failed", error="Muse generation failed")
    req_id = _insert_asset_request(
        paths,
        workspace_id=ws_id,
        suggestion_id=sid,
        beat_idx=0,
        muse_task_id=tid,
        status="generating",
    )

    stale_ids = list_stale_asset_request_task_ids(paths.db_file)
    assert stale_ids == [tid]

    processed = reconcile_stale_asset_requests(paths, stale_ids)
    assert processed == 1

    req_after = query_one(paths.db_file, "SELECT status, error FROM asset_requests WHERE id = ?", (req_id,))
    assert req_after is not None
    assert req_after["status"] == "failed"

    plan_jobs = query_all(
        paths.db_file,
        "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sid,),
    )
    assert len(plan_jobs) == 1


def test_reconcile_stale_succeeded_task_marks_request_ready_and_enqueues_plan(
    tmp_path: Path,
) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        ws_id, sid = _seed_hybrid_suggestion(paths, suggestion_id=703)

        # Complete and import a real Muse task first so it has a real shot_id on disk
        task = create_muse_task(
            paths.db_file,
            workspace_id=ws_id,
            kind="video",
            purpose=ASSET_RESOLVER_PURPOSE,
            ref_type="suggestion",
            ref_id=sid,
            prompt="Cảnh bàn gỗ ánh sáng tự nhiên",
        )
        tid = int(task["id"])
        run_muse_dispatcher_tick(paths)  # submit
        run_muse_dispatcher_tick(paths)  # poll & import (no asset_requests row yet -> hook no-op)

        done_task = get_muse_task(paths.db_file, tid)
        assert done_task is not None
        assert done_task["status"] == "succeeded"
        real_shot_id = int(done_task["shot_id"])

        # Simulate app stopping right after media_import saved succeeded, before hook updated asset_requests
        req_id = _insert_asset_request(
            paths,
            workspace_id=ws_id,
            suggestion_id=sid,
            beat_idx=0,
            muse_task_id=tid,
            status="generating",
            product_id=None,
        )

        stale_ids = list_stale_asset_request_task_ids(paths.db_file)
        assert stale_ids == [tid]

        processed = reconcile_stale_asset_requests(paths, stale_ids)
        assert processed == 1

        req_after = query_one(
            paths.db_file, "SELECT status, shot_id FROM asset_requests WHERE id = ?", (req_id,)
        )
        assert req_after is not None
        assert req_after["status"] == "ready"
        assert int(req_after["shot_id"]) == real_shot_id

        plan_jobs = query_all(
            paths.db_file,
            "SELECT id, status FROM jobs WHERE kind = 'plan' AND ref_id = ?",
            (-sid,),
        )
        assert len(plan_jobs) == 1


def test_stale_list_excludes_submitted_and_ready_and_reconcile_skips_ready(
    tmp_path: Path,
) -> None:
    with FakeMuseGatewayServer(tmp_path) as gw:
        paths = _init_paths_for_fake(tmp_path, gw.base_url)
        ws_id, sid = _seed_hybrid_suggestion(paths, suggestion_id=704)

        # Task B: succeeded with real shot, request already ready
        t_done = create_muse_task(
            paths.db_file,
            workspace_id=ws_id,
            kind="video",
            purpose=ASSET_RESOLVER_PURPOSE,
            ref_type="suggestion",
            ref_id=sid,
            prompt="Cảnh đã hoàn tất",
        )
        tid_done = int(t_done["id"])
        run_muse_dispatcher_tick(paths)
        run_muse_dispatcher_tick(paths)
        done_row = get_muse_task(paths.db_file, tid_done)
        assert done_row is not None and done_row["status"] == "succeeded"
        ready_req_id = _insert_asset_request(
            paths,
            workspace_id=ws_id,
            suggestion_id=sid,
            beat_idx=1,
            muse_task_id=tid_done,
            status="ready",
            shot_id=int(done_row["shot_id"]),
        )

        # Task A: still submitted, request is generating
        t_sub = create_muse_task(
            paths.db_file,
            workspace_id=ws_id,
            kind="video",
            purpose=ASSET_RESOLVER_PURPOSE,
            ref_type="suggestion",
            ref_id=sid,
            prompt="Cảnh đang chạy",
        )
        tid_sub = int(t_sub["id"])
        update_muse_task(paths.db_file, tid_sub, status="submitted", gateway_task_id="gw-active-1")
        _insert_asset_request(
            paths,
            workspace_id=ws_id,
            suggestion_id=sid,
            beat_idx=0,
            muse_task_id=tid_sub,
            status="generating",
        )

        assert list_stale_asset_request_task_ids(paths.db_file) == []

        processed = reconcile_stale_asset_requests(paths, [tid_done])
        assert processed == 0
        ready_after = query_one(
            paths.db_file, "SELECT status, shot_id FROM asset_requests WHERE id = ?", (ready_req_id,)
        )
        assert ready_after == {"status": "ready", "shot_id": int(done_row["shot_id"])}
        assert (
            query_all(paths.db_file, "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = ?", (-sid,))
            == []
        )


def test_reconcile_stale_asset_requests_is_idempotent_across_repeated_calls(
    tmp_path: Path,
) -> None:
    paths = AppPaths(tmp_path / "app_data")
    paths.ensure_dirs()
    migrate(paths.db_file)
    ws_id, sid = _seed_hybrid_suggestion(paths, suggestion_id=705)

    task = create_muse_task(
        paths.db_file,
        workspace_id=ws_id,
        kind="video",
        purpose=ASSET_RESOLVER_PURPOSE,
        ref_type="suggestion",
        ref_id=sid,
        prompt="Cảnh kiểm tra idempotent",
    )
    tid = int(task["id"])
    update_muse_task(paths.db_file, tid, status="failed", error="Muse generation failed")
    _insert_asset_request(
        paths,
        workspace_id=ws_id,
        suggestion_id=sid,
        beat_idx=0,
        muse_task_id=tid,
        status="generating",
    )

    stale_ids = list_stale_asset_request_task_ids(paths.db_file)
    assert stale_ids == [tid]

    assert reconcile_stale_asset_requests(paths, stale_ids) == 1
    assert reconcile_stale_asset_requests(paths, stale_ids) == 0

    plan_jobs = query_all(
        paths.db_file,
        "SELECT id FROM jobs WHERE kind = 'plan' AND ref_id = ?",
        (-sid,),
    )
    assert len(plan_jobs) == 1


def test_app_lifespan_recovers_importing_muse_task_on_startup(tmp_path: Path) -> None:
    data_dir = tmp_path / "lifespan_app"
    paths = AppPaths(data_dir)
    paths.ensure_dirs()
    migrate(paths.db_file)
    task = create_muse_task(
        paths.db_file,
        workspace_id=1,
        kind="video",
        prompt="Cảnh bị kẹt khi app tắt",
    )
    tid = int(task["id"])
    update_muse_task(paths.db_file, tid, status="importing", gateway_task_id="gw-stuck-1")
    assert get_muse_task(paths.db_file, tid)["status"] == "importing"  # type: ignore[index]

    app = create_app(data_dir=data_dir, start_worker=False)
    with TestClient(app):
        pass

    recovered = get_muse_task(paths.db_file, tid)
    assert recovered is not None
    assert recovered["status"] == "submitted"
