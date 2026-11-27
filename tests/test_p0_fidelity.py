"""Real SQLite + FakeMuseGatewayServer + FFmpeg tests for WP-0.5 product fidelity check (no mocks)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes.fake_muse_gateway import FakeMuseGatewayServer  # noqa: E402

from videocreator.ai.base import BudgetExceeded
from videocreator.app import create_app
from videocreator.approvals import try_autopilot_approve
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_all, query_one
from videocreator.muse_gateway.dispatcher import run_muse_dispatcher_tick
from videocreator.pipeline.asset_resolver import (
    BeatPromptBatch,
    FIDELITY_UNCHECKED_PREFIX,
    request_assets,
)
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.fidelity import (
    FidelityVerdict,
    bind_fidelity_vision_provider,
    check_product_fidelity,
)
from videocreator.pipeline.plan_store import load_source_shots
from videocreator.pipeline.qa_gates import evaluate_hard_gates
from videocreator.posting.accounts import upsert_account
from videocreator.products import add_product_image, create_product
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


class _DeterministicFidelityVision:
    """In-process deterministic `AIProvider` returning scripted `FidelityVerdict` responses."""

    name = "local_fidelity_vision"
    route_kind = "local"

    def __init__(self, verdicts: list[dict[str, Any]]) -> None:
        self._verdicts = list(verdicts)
        self.calls: list[dict[str, Any]] = []

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: Any,
        *,
        thumbnails: list[Path] | None = None,
    ) -> Any:
        thumbs = list(thumbnails or [])
        assert schema is FidelityVerdict
        assert video.is_file()
        assert len(thumbs) == 3, f"Expected 1 product ref + 2 shot frames, got {len(thumbs)}"
        assert all(t.is_file() and t.stat().st_size > 0 for t in thumbs)
        assert thumbs[0].name == "ref_product_01.jpg"
        self.calls.append(
            {
                "video": video.name,
                "prompt": prompt,
                "thumb_names": [t.name for t in thumbs],
            }
        )
        idx = min(len(self.calls) - 1, len(self._verdicts) - 1)
        return schema.model_validate(self._verdicts[idx])

    def generate_json(self, prompt: str, schema: Any) -> Any:
        raise NotImplementedError


def _make_sample_png(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x10b981:s=320x320:d=0.1",
            "-frames:v",
            "1",
            "-c:v",
            "png",
            str(dest),
        ]
    )
    return dest


def _make_sample_shot_mp4(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x1e293b:s=360x640:r=24:d=2.4",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            "-an",
            str(dest),
        ]
    )
    return dest


def test_check_product_fidelity_threshold_and_two_frame_extraction(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_direct", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Gốm Thủ Công Bát Tràng",
        slug="gom-bat-trang",
        content_policy="full_ai",
    )
    prod_id = create_product(
        paths.db_file,
        name="Bình Gốm Men Hỏa Biến",
        material="Gốm nung 1280 độ",
        workspace_id=ws_id,
    )
    add_product_image(
        paths,
        prod_id,
        temp_file=_make_sample_png(tmp_path / "vase.png"),
        original_filename="binh_gom.png",
    )

    rel_mp4 = "assets/test_fidelity_shot.mp4"
    _make_sample_shot_mp4(paths.media_dir / rel_mp4)
    with get_conn(paths.db_file) as conn:
        aid = int(
            conn.execute(
                "INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json) VALUES (?, 'broll', ?, 2.4, '{}')",
                (ws_id, rel_mp4),
            ).lastrowid
        )
        shot_id = int(
            conn.execute(
                "INSERT INTO shots (asset_id, idx, start_s, end_s, description, quality) VALUES (?, 0, 0.0, 2.4, 'Test shot', 4)",
                (aid,),
            ).lastrowid
        )

    vis = _DeterministicFidelityVision(
        [
            {
                "same_product": True,
                "confidence": 0.86,
                "reason": "Đúng dáng bình cổ loe và lớp men xanh hỏa biến",
            },
            {
                "same_product": True,
                "confidence": 0.62,
                "reason": "Màu men gần giống nhưng phần miệng bình hơi mờ",
            },
            {
                "same_product": False,
                "confidence": 0.91,
                "reason": "AI sinh thành cốc thủy tinh trong suốt thay vì bình gốm",
            },
        ]
    )

    ok_1, reason_1 = check_product_fidelity(paths, shot_id, prod_id, vision_provider=vis)
    assert ok_1 is True
    assert "men xanh hỏa biến" in reason_1

    ok_2, reason_2 = check_product_fidelity(paths, shot_id, prod_id, vision_provider=vis)
    assert ok_2 is False
    assert "0.62 < 0.7" in reason_2

    ok_3, reason_3 = check_product_fidelity(paths, shot_id, prod_id, vision_provider=vis)
    assert ok_3 is False
    assert "cốc thủy tinh" in reason_3
    assert len(vis.calls) == 3
    assert "Bình Gốm Men Hỏa Biến" in vis.calls[0]["prompt"]


def test_rejected_product_shot_lowers_quality_and_retries_exactly_once(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_retry", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.mode = "local_sidecar"
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        cfg.ai.routes.writer = []
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Đèn Gỗ Thủ Công",
            slug="den-go-thu-cong",
            content_policy="full_ai",
        )
        prod_id = create_product(
            paths.db_file,
            name="Đèn Bàn Gỗ Óc Chó",
            material="Gỗ óc chó tự nhiên",
            workspace_id=ws_id,
        )
        add_product_image(
            paths,
            prod_id,
            temp_file=_make_sample_png(tmp_path / "lamp.png"),
            original_filename="den_ban_go.png",
        )

        # Beat 0 has product_id (role='hook'), Beat 1 is pure ambient B-roll (role='broll' -> product_id IS NULL, skips fidelity)
        two_beats = {
            "hook": "Ánh đèn vàng ấm trên mặt bàn gỗ óc chó",
            "structure": [
                {"duration_s": 5.0, "role": "hook", "what": "Bật công tắc đèn bàn gỗ"},
                {"duration_s": 5.0, "role": "broll", "what": "Không gian góc đọc sách buổi tối"},
            ],
        }
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
                VALUES (41, ?, 'tiktok', 'tt_41', 'https://tiktok.com/41', '2026-11-26T00:00:00Z', ?, 'done')
                """,
                (ws_id, json.dumps(two_beats, ensure_ascii=False)),
            )
            conn.execute(
                """
                INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
                VALUES (801, ?, 41, 'Đề xuất Đèn Bàn Gỗ Óc Chó', '{"formula":"hook-broll"}', 'accepted')
                """,
                (ws_id,),
            )

        created = request_assets(paths, 801)
        assert created == 2

        reqs_init = query_all(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = 801 ORDER BY beat_idx ASC",
        )
        assert reqs_init[0]["product_id"] == prod_id
        assert reqs_init[1]["product_id"] is None

        # Vision provider always returns `same_product=False` -> Beat 0 rejected, quality=1, retried ONCE, never twice!
        always_reject_vision = _DeterministicFidelityVision(
            [
                {
                    "same_product": False,
                    "confidence": 0.92,
                    "reason": "Chụp đèn kim loại màu trắng thay vì đèn gỗ óc chó",
                },
                {
                    "same_product": False,
                    "confidence": 0.88,
                    "reason": "Vẫn lệch chân đế kim loại tròn",
                },
            ]
        )

        with bind_fidelity_vision_provider(always_reject_vision):
            # Submit initial 2 tasks
            t1 = run_muse_dispatcher_tick(paths)
            assert t1["submitted_now"] == 2

            # Import initial 2 tasks -> Beat 1 (no product_id) becomes ready without calling vision;
            # Beat 0 fails fidelity -> status='rejected', shot.quality=1, and 1 retry muse_task queued + submitted!
            t2 = run_muse_dispatcher_tick(paths)
            assert t2["completed_now"] == 2
            assert t2["submitted_now"] == 1  # the single retry task was immediately submitted in step 2 of tick!
            assert len(always_reject_vision.calls) == 1  # Beat 1 (product_id=None) skipped fidelity check!

            req_b0_mid = query_one(
                paths.db_file,
                "SELECT * FROM asset_requests WHERE suggestion_id = 801 AND beat_idx = 0",
            )
            req_b1_mid = query_one(
                paths.db_file,
                "SELECT * FROM asset_requests WHERE suggestion_id = 801 AND beat_idx = 1",
            )
            assert req_b0_mid is not None and req_b1_mid is not None
            assert req_b0_mid["status"] == "rejected"
            assert int(req_b0_mid["attempts"]) == 2
            assert "Chụp đèn kim loại màu trắng" in str(req_b0_mid["prompt"])
            assert req_b1_mid["status"] == "ready"

            first_rejected_shot = query_one(
                paths.db_file, "SELECT * FROM shots WHERE id = ?", (int(req_b0_mid["shot_id"]),)
            )
            assert first_rejected_shot is not None
            assert int(first_rejected_shot["quality"]) == 1
            assert int(first_rejected_shot["has_product"]) == 0

            # `plan` job is NOT queued yet while the 1 retry task is still running
            assert query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -801") == []

            # Next tick imports the retry task -> fails fidelity again -> stays `rejected`, NO 3rd task created, `plan` enqueued using Beat 1's ready shot!
            t3 = run_muse_dispatcher_tick(paths)
            assert t3["completed_now"] == 1
            assert t3["submitted_now"] == 0
            assert len(always_reject_vision.calls) == 2

        all_tasks = query_all(
            paths.db_file,
            "SELECT * FROM muse_tasks WHERE purpose = 'asset_resolver' AND ref_id = 801 ORDER BY id ASC",
        )
        # 2 initial tasks + EXACTLY 1 retry task = 3 total muse_tasks
        assert len(all_tasks) == 3

        req_b0_final = query_one(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = 801 AND beat_idx = 0",
        )
        assert req_b0_final is not None
        assert req_b0_final["status"] == "rejected"
        assert int(req_b0_final["attempts"]) == 2

        second_rejected_shot = query_one(
            paths.db_file, "SELECT * FROM shots WHERE id = ?", (int(req_b0_final["shot_id"]),)
        )
        assert second_rejected_shot is not None
        assert int(second_rejected_shot["quality"]) == 1

        plan_jobs = query_all(
            paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -801"
        )
        assert len(plan_jobs) == 1
        saved_req = json.loads((paths.work_dir / "plan_req_-801.json").read_text(encoding="utf-8"))[0]
        assert saved_req["formula"]["recommended_shot_ids"] == [int(req_b1_mid["shot_id"])]


def test_fidelity_retry_succeeds_on_second_attempt_and_promotes_shot_to_ready(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_recover", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        cfg.ai.routes.writer = []
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Túi Da Thủ Công",
            slug="tui-da-thu-cong",
            content_policy="full_ai",
        )
        prod_id = create_product(
            paths.db_file,
            name="Túi Đeo Chéo Da Bò Sáp",
            material="Da bò sáp nâu trầm",
            workspace_id=ws_id,
        )
        add_product_image(
            paths,
            prod_id,
            temp_file=_make_sample_png(tmp_path / "bag.png"),
            original_filename="tui_da.png",
        )

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
                VALUES (51, ?, 'tiktok', 'tt_51', 'https://tiktok.com/51', '2026-11-26T00:00:00Z',
                        '{"hook":"Cận cảnh đường chỉ khâu tay","structure":[{"duration_s":5.0,"role":"hook","what":"Mở khóa đồng túi da"}]}', 'done')
                """,
                (ws_id,),
            )
            conn.execute(
                """
                INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
                VALUES (901, ?, 51, 'Đề xuất Túi Đeo Chéo Da Bò Sáp', '{"formula":"hook-first"}', 'accepted')
                """,
                (ws_id,),
            )

        assert request_assets(paths, 901) == 1
        recover_vision = _DeterministicFidelityVision(
            [
                {
                    "same_product": False,
                    "confidence": 0.85,
                    "reason": "Khóa kéo màu bạc thay vì khóa đồng cổ",
                },
                {
                    "same_product": True,
                    "confidence": 0.93,
                    "reason": "Đúng chất da bò sáp nâu trầm và khóa đồng cổ như ảnh gốc",
                },
            ]
        )

        with bind_fidelity_vision_provider(recover_vision):
            assert run_muse_dispatcher_tick(paths)["submitted_now"] == 1
            tick_first_done = run_muse_dispatcher_tick(paths)
            assert tick_first_done["completed_now"] == 1
            assert tick_first_done["submitted_now"] == 1  # retry submitted

            req_mid = query_one(
                paths.db_file,
                "SELECT shot_id, status FROM asset_requests WHERE suggestion_id = 901 AND beat_idx = 0",
            )
            assert req_mid is not None and req_mid["status"] == "rejected"
            rejected_s1_id = int(req_mid["shot_id"])

            tick_retry_done = run_muse_dispatcher_tick(paths)
            assert tick_retry_done["completed_now"] == 1

        req_final = query_one(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = 901 AND beat_idx = 0",
        )
        assert req_final is not None
        assert req_final["status"] == "ready"
        assert req_final["error"] is None
        good_shot_id = int(req_final["shot_id"])
        assert good_shot_id != rejected_s1_id

        # S1's asset has `fidelity_rejected = true`, even after `asset_requests.shot_id` moved to S2
        s1_asset = query_one(
            paths.db_file,
            "SELECT a.meta_json FROM shots s JOIN assets a ON s.asset_id = a.id WHERE s.id = ?",
            (rejected_s1_id,),
        )
        assert s1_asset is not None
        assert json.loads(s1_asset["meta_json"]).get("fidelity_rejected") is True

        # Planner library loader excludes S1 (both workspace-scoped and unscoped)
        ws_library_ids = [int(s["id"]) for s in load_source_shots(paths, None, workspace_id=ws_id)]
        assert good_shot_id in ws_library_ids
        assert rejected_s1_id not in ws_library_ids
        all_library_ids = [int(s["id"]) for s in load_source_shots(paths, None, workspace_id=None)]
        assert rejected_s1_id not in all_library_ids

        good_shot = query_one(paths.db_file, "SELECT * FROM shots WHERE id = ?", (good_shot_id,))
        assert good_shot is not None
        assert int(good_shot["has_product"]) == 1
        assert json.loads(good_shot["product_ids_json"]) == [prod_id]
        assert int(good_shot["quality"]) == 4

        saved_req = json.loads((paths.work_dir / "plan_req_-901.json").read_text(encoding="utf-8"))[0]
        assert saved_req["formula"]["recommended_shot_ids"] == [good_shot_id]
        assert rejected_s1_id not in saved_req["formula"]["recommended_shot_ids"]

        # Even though `asset_requests` is now `ready` pointing at S2, a video containing S1 still trips `fidelity_failed`
        with get_conn(paths.db_file) as conn:
            s1_vid_id = int(
                conn.execute(
                    """
                    INSERT INTO videos (workspace_id, product_ids_json, engine, status, plan_json, qc_json)
                    VALUES (?, '[]', 'ffmpeg', 'pending_approval', ?, '{"passed": true}')
                    """,
                    (
                        ws_id,
                        json.dumps(
                            {
                                "title": "Video lỡ chứa S1",
                                "shots": [{"shot_id": rejected_s1_id, "start_s": 0.0, "duration_s": 2.2, "text": "Thử"}],
                            },
                            ensure_ascii=False,
                        ),
                    ),
                ).lastrowid
            )
        assert "fidelity_failed" in evaluate_hard_gates(paths, s1_vid_id)


class _BudgetExceededVision:
    """In-process `AIProvider` raising `BudgetExceeded` on `describe_video`."""

    name = "local_budget_vision"
    route_kind = "api"

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: Any,
        *,
        thumbnails: list[Path] | None = None,
    ) -> Any:
        raise BudgetExceeded("Đã chạm trần ngân sách AI Vision trong ngày")

    def generate_json(self, prompt: str, schema: Any) -> Any:
        raise NotImplementedError


class _BeatPromptTriggerWriter:
    """In-process `AIProvider` returning prompts where beat #1 carries a DB trigger sentinel."""

    name = "local_trigger_writer"
    route_kind = "local"

    def generate_json(self, prompt: str, schema: Any) -> Any:
        assert schema is BeatPromptBatch
        return schema.model_validate(
            {
                "prompts": [
                    {
                        "beat_idx": 0,
                        "role": "hook",
                        "prompt": "Macro shot of ceramic cup steaming in warm morning sun, slow push-in.",
                    },
                    {
                        "beat_idx": 1,
                        "role": "process",
                        "prompt": "FAIL_INSERT_MUSE_TASK_SENTINEL pouring hot water into ceramic cup.",
                    },
                    {
                        "beat_idx": 2,
                        "role": "payoff",
                        "prompt": "Close-up of glazed ceramic cup on wooden tray, soft bokeh background.",
                    },
                ]
            }
        )


def test_fidelity_exception_marks_request_ready_unchecked_enqueues_plan_and_blocks_autopilot(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_unchecked", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        cfg.ai.routes.writer = []
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Nến Thơm Tinh Dầu",
            slug="nen-thom-tinh-dau",
            content_policy="full_ai",
            approval_mode="autopilot",
        )
        acct_id = upsert_account(
            paths,
            platform="youtube",
            external_id="UC_F2_TEST",
            name="Nến Thơm Shorts",
            access_token="tok_f2",
            workspace_id=ws_id,
            approval_mode="autopilot",
            autopilot_min_score=8.0,
        )
        prod_id = create_product(
            paths.db_file,
            name="Nến Thơm Hổ Phách",
            material="Sáp đậu nành tự nhiên",
            workspace_id=ws_id,
        )
        add_product_image(
            paths,
            prod_id,
            temp_file=_make_sample_png(tmp_path / "candle.png"),
            original_filename="nen_thom.png",
        )

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
                VALUES (61, ?, 'tiktok', 'tt_61', 'https://tiktok.com/61', '2026-11-26T00:00:00Z',
                        '{"hook":"Thắp nến buổi tối","structure":[{"duration_s":5.0,"role":"hook","what":"Đốt bấc gỗ nến thơm"}]}', 'done')
                """,
                (ws_id,),
            )
            conn.execute(
                """
                INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
                VALUES (1001, ?, 61, 'Đề xuất Nến Thơm Hổ Phách', '{"formula":"hook-first"}', 'accepted')
                """,
                (ws_id,),
            )

        assert request_assets(paths, 1001) == 1
        with bind_fidelity_vision_provider(_BudgetExceededVision()):
            assert run_muse_dispatcher_tick(paths)["submitted_now"] == 1
            assert run_muse_dispatcher_tick(paths)["completed_now"] == 1

        req_row = query_one(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = 1001 AND beat_idx = 0",
        )
        assert req_row is not None
        assert req_row["status"] == "ready"
        assert str(req_row["error"] or "").startswith(FIDELITY_UNCHECKED_PREFIX)
        shot_id = int(req_row["shot_id"])

        shot_row = query_one(paths.db_file, "SELECT * FROM shots WHERE id = ?", (shot_id,))
        assert shot_row is not None
        assert int(shot_row["has_product"]) == 0

        plan_jobs = query_all(
            paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -1001"
        )
        assert len(plan_jobs) == 1

        # Insert a rendered video waiting for approval that uses this unchecked shot -> blocked by `fidelity_unchecked`
        out_rel = "outputs/vid_f2_unchecked.mp4"
        _make_sample_shot_mp4(paths.media_dir / out_rel)
        plan_obj = {
            "title": "Nến Thơm Hổ Phách Buổi Tối",
            "shots": [{"shot_id": shot_id, "start_s": 0.0, "duration_s": 2.2, "text": "Hương ấm áp"}],
        }
        with get_conn(paths.db_file) as conn:
            vid_id = int(
                conn.execute(
                    """
                    INSERT INTO videos (
                        workspace_id, product_ids_json, engine, status, plan_json,
                        output_path, qc_json, quality_score, target_accounts_json
                    )
                    VALUES (?, '[]', 'ffmpeg', 'pending_approval', ?, ?, '{"passed": true}', 9.1, ?)
                    """,
                    (
                        ws_id,
                        json.dumps(plan_obj, ensure_ascii=False),
                        out_rel,
                        json.dumps([acct_id]),
                    ),
                ).lastrowid
            )

        gates = evaluate_hard_gates(paths, vid_id)
        assert "fidelity_unchecked" in gates
        assert try_autopilot_approve(paths, vid_id) is False
        v_after = query_one(paths.db_file, "SELECT status FROM videos WHERE id = ?", (vid_id,))
        assert v_after == {"status": "pending_approval"}


def test_create_muse_task_error_marks_single_beat_failed_without_orphaning_or_blocking_siblings(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_task_err", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(
        paths.db_file,
        name="Cốc Gốm Thủ Công",
        slug="coc-gom-thu-cong",
        content_policy="full_ai",
    )
    three_beats = {
        "hook": "Cận cảnh cốc gốm",
        "structure": [
            {"duration_s": 5.0, "role": "hook", "what": "Cảnh 1"},
            {"duration_s": 5.0, "role": "process", "what": "Cảnh 2"},
            {"duration_s": 5.0, "role": "payoff", "what": "Cảnh 3"},
        ],
    }
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            CREATE TRIGGER abort_muse_task_sentinel
            BEFORE INSERT ON muse_tasks
            WHEN instr(NEW.prompt, 'FAIL_INSERT_MUSE_TASK_SENTINEL') > 0
            BEGIN
                SELECT RAISE(ABORT, 'muse_tasks constraint rejected beat 1');
            END;
            """
        )
        conn.execute(
            """
            INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
            VALUES (62, ?, 'tiktok', 'tt_62', 'https://tiktok.com/62', '2026-11-26T00:00:00Z', ?, 'done')
            """,
            (ws_id, json.dumps(three_beats, ensure_ascii=False)),
        )
        conn.execute(
            """
            INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
            VALUES (1002, ?, 62, 'Đề xuất 3 nhịp thử lỗi tạo muse_task', '{"formula":"three-beat"}', 'accepted')
            """,
            (ws_id,),
        )

    created = request_assets(paths, 1002, writer_provider=_BeatPromptTriggerWriter())
    assert created == 2

    reqs = query_all(
        paths.db_file,
        "SELECT beat_idx, status, muse_task_id, error FROM asset_requests WHERE suggestion_id = 1002 ORDER BY beat_idx ASC",
    )
    assert len(reqs) == 3
    assert reqs[0]["status"] == "generating" and reqs[0]["muse_task_id"] is not None
    assert reqs[1]["status"] == "failed" and reqs[1]["muse_task_id"] is None
    assert "muse_tasks constraint rejected beat 1" in str(reqs[1]["error"] or "")
    assert reqs[2]["status"] == "generating" and reqs[2]["muse_task_id"] is not None

    # `plan` is not queued yet because beats 0 and 2 are still generating
    assert query_all(paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -1002") == []


def test_fidelity_retry_enqueue_failure_keeps_rejected_and_enqueues_plan_without_stalling(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_f8_retry_err", start_worker=False)
    paths = app.state.paths

    with FakeMuseGatewayServer(tmp_path) as gw:
        cfg = load_settings(paths.config_file)
        cfg.muse_gateway.enabled = True
        cfg.muse_gateway.base_url = gw.base_url
        cfg.muse_gateway.use_webhook = False
        cfg.ai.routes.writer = []
        save_settings(paths.config_file, cfg)

        ws_id = create_workspace(
            paths.db_file,
            name="Gốm Men Rạn",
            slug="gom-men-ran",
            content_policy="full_ai",
        )
        prod_id = create_product(
            paths.db_file,
            name="Chén Trà Men Rạn Cổ",
            material="Gốm men rạn",
            workspace_id=ws_id,
        )
        add_product_image(
            paths,
            prod_id,
            temp_file=_make_sample_png(tmp_path / "cup_f8.png"),
            original_filename="chen_tra_men_ran.png",
        )

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO trend_items (id, workspace_id, source, external_id, url, published_at, analysis_json, analysis_status)
                VALUES (63, ?, 'tiktok', 'tt_63', 'https://tiktok.com/63', '2026-11-26T00:00:00Z',
                        '{"hook":"Cận cảnh đường rạn men cổ","structure":[{"duration_s":5.0,"role":"hook","what":"Xoay nhẹ chén trà men rạn"}]}', 'done')
                """,
                (ws_id,),
            )
            conn.execute(
                """
                INSERT INTO suggestions (id, workspace_id, trend_item_id, text, formula_json, status)
                VALUES (1003, ?, 63, 'Đề xuất Chén Trà Men Rạn Cổ', '{"formula":"hook-first"}', 'accepted')
                """,
                (ws_id,),
            )

        assert request_assets(paths, 1003) == 1

        # Block ONLY the fidelity retry task (`prompt` contains "Product fidelity correction")
        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                CREATE TRIGGER abort_fidelity_retry_insert
                BEFORE INSERT ON muse_tasks
                WHEN instr(NEW.prompt, 'Product fidelity correction') > 0
                BEGIN
                    SELECT RAISE(ABORT, 'simulated retry muse_task insert failure');
                END;
                """
            )

        reject_vision = _DeterministicFidelityVision(
            [
                {
                    "same_product": False,
                    "confidence": 0.90,
                    "reason": "AI sinh ly sứ trắng trơn không có vết men rạn",
                }
            ]
        )
        with bind_fidelity_vision_provider(reject_vision):
            assert run_muse_dispatcher_tick(paths)["submitted_now"] == 1
            tick_done = run_muse_dispatcher_tick(paths)
            assert tick_done["completed_now"] == 1
            assert tick_done["submitted_now"] == 0

        req_row = query_one(
            paths.db_file,
            "SELECT * FROM asset_requests WHERE suggestion_id = 1003 AND beat_idx = 0",
        )
        assert req_row is not None
        assert req_row["status"] == "rejected"
        assert int(req_row["attempts"]) == 1
        err_text = str(req_row["error"] or "")
        assert "AI sinh ly sứ trắng trơn" in err_text
        assert "retry_failed:" in err_text
        assert "simulated retry muse_task insert failure" in err_text

        rejected_shot_id = int(req_row["shot_id"])
        s_asset = query_one(
            paths.db_file,
            "SELECT a.meta_json FROM shots s JOIN assets a ON s.asset_id = a.id WHERE s.id = ?",
            (rejected_shot_id,),
        )
        assert s_asset is not None
        assert json.loads(s_asset["meta_json"]).get("fidelity_rejected") is True

        # Only the 1 initial muse_task exists
        tasks = query_all(
            paths.db_file,
            "SELECT id FROM muse_tasks WHERE purpose = 'asset_resolver' AND ref_id = 1003",
        )
        assert len(tasks) == 1

        # Suggestion is NOT stuck: `plan` job was enqueued and excludes `rejected_shot_id`
        plan_jobs = query_all(
            paths.db_file, "SELECT * FROM jobs WHERE kind = 'plan' AND ref_id = -1003"
        )
        assert len(plan_jobs) == 1
        saved_req = json.loads((paths.work_dir / "plan_req_-1003.json").read_text(encoding="utf-8"))[0]
        assert rejected_shot_id not in saved_req["formula"]["recommended_shot_ids"]



