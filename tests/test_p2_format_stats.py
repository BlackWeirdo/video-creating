"""Real SQLite + FastAPI TestClient tests for WP-2.5 Format × Angle learning loop & epsilon-greedy selector (no mocks)."""
from __future__ import annotations

import asyncio
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Type, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai.base import AIProvider
from videocreator.app import create_app
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign, list_campaign_items
from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, query_all, query_one
from videocreator.learning import choose_format_and_angle, refresh_format_stats
from videocreator.offers import create_offer
from videocreator.posting.accounts import upsert_account
from videocreator.posting.metrics import record_post_metric
from videocreator.scheduler import AppScheduler
from videocreator.trends.formats import list_formats, update_format
from videocreator.trends.suggest import (
    VALID_PROMO_ANGLES,
    SuggestionCandidateSchema,
    SuggestionsBatchSchema,
    make_suggestions,
    select_suggestion_candidates,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class FirstCandidateSuggestWriter(AIProvider):
    """Deterministic writer picking the first candidate `trend_item_id` in the prompt and deliberately returning angle='benefit'."""

    name = "first_candidate_suggest_writer"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is SuggestionsBatchSchema
        marker = '"trend_item_id": '
        idx = prompt.find(marker)
        tid = 1
        if idx >= 0:
            tail = prompt[idx + len(marker) :]
            digits = ""
            for ch in tail:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                tid = int(digits)
        out = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=tid,
                    text=f"Ý tưởng bám sát format cho trend #{tid}",
                    formula_name="format-loop",
                    # Always return 'benefit' so we prove `preferred_angle` overrides writer output!
                    angle="benefit",
                )
            ]
        )
        return schema.model_validate(out.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


def _insert_format(db_file: Path, ws_id: int, name: str, *, trend_score: float = 1.0, status: str = "active") -> int:
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO formats (workspace_id, name, hook_type, structure_json, trend_score, status)
                VALUES (?, ?, 'Mở đầu trực quan', '[]', ?, ?)
                """,
                (ws_id, name, trend_score, status),
            ).lastrowid
            or 0
        )


def test_refresh_format_stats_scores_72h_filter_null_metrics_idempotency_and_formats_api(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_stats", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Học Format", niche="Gia dụng")
    ws_zero = create_workspace(paths.db_file, name="Kênh Trung Vị Không", niche="Thử nghiệm")

    acc_id = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_fmt_1",
        name="FB Format",
        access_token="tok_1",
        workspace_id=ws_id,
    )
    acc_zero = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_fmt_zero",
        name="FB Zero",
        access_token="tok_z",
        workspace_id=ws_zero,
    )

    fmt_a = _insert_format(paths.db_file, ws_id, "So sánh Trước - Sau")
    fmt_b = _insert_format(paths.db_file, ws_id, "POV Thử Nghiệm")
    fmt_z = _insert_format(paths.db_file, ws_zero, "Format Trung Vị 0")

    offer_aff = create_offer(
        paths.db_file,
        ws_id,
        name="Nồi Chiên Hơi Nước",
        kind="affiliate",
        affiliate_url="https://shope.ee/noi?sub={sub_id}",
    )
    offer_own = create_offer(
        paths.db_file,
        ws_id,
        name="Sách Công Thức Nấu Ăn",
        kind="own",
        source_url="https://bepnha.vn/sach",
    )

    with get_conn(paths.db_file) as conn:
        # 1. Growth suggestion on fmt_a -> 72h post: views=1000, likes=40, shares=5 -> eng = 1000 + 200 + 100 = 1300
        s_growth = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, format_id)
                VALUES (?, 'Mẹo vệ sinh nồi chiên', '{"formula": "hook-first"}', 'accepted', 'growth', ?)
                """,
                (ws_id, fmt_a),
            ).lastrowid
            or 0
        )
        v_growth = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', '{}')",
                (ws_id, s_growth),
            ).lastrowid
            or 0
        )
        p_growth = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-20T10:00:00Z', '2026-11-20T10:01:00Z')",
                (v_growth, acc_id),
            ).lastrowid
            or 0
        )

        # 2. Affiliate promo suggestion on fmt_a (`angle='pain'`) -> 72h post: views=2000, likes=50, shares=10 -> eng = 2450
        #    Two conversion rows (week 1 + week 2) -> total clicks=50, orders=3, commission=60000 -> score = 60000*1000/2000 = 30000.0
        s_promo_aff = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id, format_id)
                VALUES (?, 'Nồi chiên không khô thịt', ?, 'accepted', 'promo', ?, ?)
                """,
                (ws_id, json.dumps({"formula": "pas", "angle": "pain"}), offer_aff["id"], fmt_a),
            ).lastrowid
            or 0
        )
        v_promo_aff = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', '{}')",
                (ws_id, s_promo_aff),
            ).lastrowid
            or 0
        )
        p_promo_aff = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-20T11:00:00Z', '2026-11-20T11:01:00Z')",
                (v_promo_aff, acc_id),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO conversions (
                workspace_id, source, sub_id, post_id, video_id, offer_id,
                clicks, orders, revenue, commission, period_start, period_end
            )
            VALUES
                (?, 'shopee_w1', ?, ?, ?, ?, 30, 2, 2000000, 40000, '2026-11-20', '2026-11-22'),
                (?, 'shopee_w2', ?, ?, ?, ?, 20, 1, 1000000, 20000, '2026-11-23', '2026-11-25')
            """,
            (
                ws_id,
                f"vc{ws_id}p{p_promo_aff}",
                p_promo_aff,
                v_promo_aff,
                offer_aff["id"],
                ws_id,
                f"vc{ws_id}p{p_promo_aff}",
                p_promo_aff,
                v_promo_aff,
                offer_aff["id"],
            ),
        )

        # 3. Own-product promo suggestion on fmt_b (`angle='demo'`) -> 72h post with NULL likes/shares (Trap #5):
        #    views=4000, likes=NULL, shares=NULL -> eng = 4000; commission=0, orders=8 -> score = 8*1000/4000 = 2.0
        s_promo_own = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, offer_id, format_id)
                VALUES (?, 'Demo công thức trong sách', ?, 'accepted', 'promo', ?, ?)
                """,
                (ws_id, json.dumps({"formula": "demo", "angle": "demo"}), offer_own["id"], fmt_b),
            ).lastrowid
            or 0
        )
        v_promo_own = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', '{}')",
                (ws_id, s_promo_own),
            ).lastrowid
            or 0
        )
        p_promo_own = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-20T12:00:00Z', '2026-11-20T12:01:00Z')",
                (v_promo_own, acc_id),
            ).lastrowid
            or 0
        )
        conn.execute(
            """
            INSERT INTO conversions (
                workspace_id, source, sub_id, post_id, video_id, offer_id,
                clicks, orders, revenue, commission, period_start, period_end
            )
            VALUES (?, 'ga4', ?, ?, ?, ?, 80, 8, 1600000, 0, '2026-11-20', '2026-11-25')
            """,
            (ws_id, f"vc{ws_id}p{p_promo_own}", p_promo_own, v_promo_own, offer_own["id"]),
        )

        # 4. Post with ONLY `24h` checkpoint -> MUST NOT be counted in `format_stats` or median!
        s_only_24h = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, format_id)
                VALUES (?, 'Bài mới chỉ có 24h', '{}', 'accepted', 'growth', ?)
                """,
                (ws_id, fmt_b),
            ).lastrowid
            or 0
        )
        v_only_24h = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', '{}')",
                (ws_id, s_only_24h),
            ).lastrowid
            or 0
        )
        p_only_24h = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-26T12:00:00Z', '2026-11-26T12:01:00Z')",
                (v_only_24h, acc_id),
            ).lastrowid
            or 0
        )

        # 5. Workspace `ws_zero` with 0 views/likes/shares -> median == 0 -> growth score == 0.0
        s_zero = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, formula_json, status, content_kind, format_id) VALUES (?, 'Zero eng', '{}', 'accepted', 'growth', ?)",
                (ws_zero, fmt_z),
            ).lastrowid
            or 0
        )
        v_zero = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', '{}')",
                (ws_zero, s_zero),
            ).lastrowid
            or 0
        )
        p_zero = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-20T12:00:00Z', '2026-11-20T12:01:00Z')",
                (v_zero, acc_zero),
            ).lastrowid
            or 0
        )

    # Record checkpoints (note `p_growth` has BOTH 24h and 72h -> only 72h used; `p_promo_own` has NULL likes/shares)
    record_post_metric(
        paths.db_file,
        post_id=p_growth,
        checkpoint="24h",
        metrics={"views": 400, "likes": 10, "comments": 1, "shares": 1},
    )
    record_post_metric(
        paths.db_file,
        post_id=p_growth,
        checkpoint="72h",
        metrics={"views": 1000, "likes": 40, "comments": 5, "shares": 5},
    )
    record_post_metric(
        paths.db_file,
        post_id=p_promo_aff,
        checkpoint="72h",
        metrics={"views": 2000, "likes": 50, "comments": 8, "shares": 10},
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO post_metrics (post_id, checkpoint, views, likes, comments, shares, fetched_at) VALUES (?, '72h', 4000, NULL, NULL, NULL, '2026-11-23T12:05:00Z')",
            (p_promo_own,),
        )
    record_post_metric(
        paths.db_file,
        post_id=p_only_24h,
        checkpoint="24h",
        metrics={"views": 99999, "likes": 9999, "comments": 99, "shares": 999},
    )
    record_post_metric(
        paths.db_file,
        post_id=p_zero,
        checkpoint="72h",
        metrics={"views": 0, "likes": 0, "comments": 0, "shares": 0},
    )

    t_ref = datetime(2026, 11, 27, 3, 15, tzinfo=timezone.utc)
    written_1 = refresh_format_stats(paths.db_file, now_dt=t_ref)
    assert written_1 == 4  # 3 groups in ws_id + 1 group in ws_zero (`p_only_24h` excluded!)

    # Re-run a second time -> overwrites cleanly, never doubles!
    written_2 = refresh_format_stats(paths, now_dt=t_ref)
    assert written_2 == 4

    rows = query_all(
        paths.db_file,
        "SELECT * FROM format_stats WHERE workspace_id = ? ORDER BY format_id ASC, content_kind ASC, angle ASC",
        (ws_id,),
    )
    assert len(rows) == 3
    by_key = {(int(r["format_id"]), str(r["content_kind"]), str(r["angle"])): r for r in rows}

    # Workspace 1 72h engagements: [1300, 2450, 4000] -> median = 2450.0
    g_row = by_key[(fmt_a, "growth", "")]
    assert int(g_row["posts"]) == 1
    assert int(g_row["views"]) == 1000
    assert float(g_row["score"]) == pytest.approx(1300.0 / 2450.0, rel=1e-5)

    aff_row = by_key[(fmt_a, "promo", "pain")]
    assert int(aff_row["posts"]) == 1
    assert int(aff_row["views"]) == 2000  # NOT doubled despite 2 conversion rows!
    assert int(aff_row["clicks"]) == 50
    assert int(aff_row["orders"]) == 3
    assert float(aff_row["commission"]) == pytest.approx(60000.0)
    assert float(aff_row["score"]) == pytest.approx(30000.0)

    own_row = by_key[(fmt_b, "promo", "demo")]
    assert int(own_row["posts"]) == 1
    assert int(own_row["views"]) == 4000
    assert int(own_row["likes"]) == 0
    assert int(own_row["shares"]) == 0
    assert int(own_row["orders"]) == 8
    assert float(own_row["commission"]) == pytest.approx(0.0)
    assert float(own_row["score"]) == pytest.approx(2.0)

    z_row = query_one(
        paths.db_file, "SELECT * FROM format_stats WHERE workspace_id = ?", (ws_zero,)
    )
    assert z_row is not None
    assert float(z_row["score"]) == 0.0

    # Verify `GET /api/v1/formats` exposes `stats: [{content_kind, angle, posts, score}]`
    with TestClient(app) as client:
        api_res = client.get(f"/api/v1/formats?workspace_id={ws_id}")
        assert api_res.status_code == 200
        api_formats = {f["id"]: f for f in api_res.json()["formats"]}
        assert len(api_formats[fmt_a]["stats"]) == 2
        assert api_formats[fmt_a]["stats"][0]["content_kind"] == "promo"
        assert api_formats[fmt_a]["stats"][0]["angle"] == "pain"
        assert api_formats[fmt_a]["stats"][0]["posts"] == 1
        assert api_formats[fmt_a]["stats"][0]["score"] == pytest.approx(30000.0)

    # Verify nightly scheduler hook refreshes `format_stats` even on fresh changes.
    # Clear dummy tokens so `collect_channel_stats` inside the nightly tick makes zero real HTTP requests (A3).
    with get_conn(paths.db_file) as conn:
        conn.execute("DELETE FROM format_stats")
        conn.execute("UPDATE accounts SET secret_key = '' WHERE id IN (?, ?)", (acc_id, acc_zero))
    sched = AppScheduler(paths)
    asyncio.run(sched._tick_nightly_backup())
    after_nightly = query_all(
        paths.db_file, "SELECT * FROM format_stats WHERE workspace_id = ?", (ws_id,)
    )
    assert len(after_nightly) == 3


def test_choose_format_and_angle_epsilon_greedy_distribution_and_edge_cases(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_selector", start_worker=False)
    paths = app.state.paths
    ws_empty = create_workspace(paths.db_file, name="Kênh Trống Format", niche="Đọc sách")
    ws_id = create_workspace(paths.db_file, name="Kênh Epsilon", niche="Công nghệ")

    # 1. Workspace with no formats -> mode == "none"
    rng_empty = random.Random(42)
    assert choose_format_and_angle(paths.db_file, ws_empty, "promo", rng=rng_empty) == {
        "format_id": None,
        "angle": None,
        "mode": "none",
    }

    fmt_win = _insert_format(paths.db_file, ws_id, "Format Thắng")
    fmt_second = _insert_format(paths.db_file, ws_id, "Format Nhì")
    fmt_new = _insert_format(paths.db_file, ws_id, "Format Mới Chưa Bài")
    fmt_retired = _insert_format(
        paths.db_file, ws_id, "Format Đã Nghỉ", status="retired"
    )

    # 2. No group has `posts >= 3` -> ALWAYS `explore`, picking `fmt_new` (0 posts in format_stats)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO format_stats (workspace_id, format_id, angle, content_kind, posts, score)
            VALUES
                (?, ?, 'pain', 'promo', 2, 50000.0),
                (?, ?, 'demo', 'promo', 1, 10000.0),
                (?, ?, 'ugc_review', 'promo', 10, 999999.0)
            """,
            (ws_id, fmt_win, ws_id, fmt_second, ws_id, fmt_retired),
        )

    rng_cold = random.Random(42)
    for _ in range(50):
        pick = choose_format_and_angle(paths.db_file, ws_id, "promo", rng=rng_cold)
        assert pick["mode"] == "explore"
        assert pick["format_id"] == fmt_new
        assert pick["angle"] in VALID_PROMO_ANGLES

    pick_growth = choose_format_and_angle(paths.db_file, ws_id, "growth", rng=rng_cold)
    assert pick_growth == {"format_id": fmt_new, "angle": None, "mode": "explore"}

    # 3. Promote `fmt_win` (`pain`, `promo`) to `posts = 4` -> 1,000 runs with `random.Random(42)` gives 650..750 exploit!
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE format_stats SET posts = 4 WHERE workspace_id = ? AND format_id = ? AND angle = 'pain'",
            (ws_id, fmt_win),
        )

    rng_1k = random.Random(42)
    exploit_cnt = 0
    explore_cnt = 0
    for _ in range(1000):
        res = choose_format_and_angle(paths.db_file, ws_id, "promo", rng=rng_1k)
        if res["mode"] == "exploit":
            exploit_cnt += 1
            assert res["format_id"] == fmt_win
            assert res["angle"] == "pain"
        else:
            assert res["mode"] == "explore"
            explore_cnt += 1
            assert res["format_id"] == fmt_new
            assert res["angle"] in VALID_PROMO_ANGLES

    assert exploit_cnt + explore_cnt == 1000
    assert 650 <= exploit_cnt <= 750

    # Retiring all formats except retired -> mode becomes "none"
    for fid in (fmt_win, fmt_second, fmt_new):
        update_format(paths.db_file, fid, {"status": "retired"}, actor="test")
    assert choose_format_and_angle(paths.db_file, ws_id, "promo", rng=random.Random(1)) == {
        "format_id": None,
        "angle": None,
        "mode": "none",
    }


def test_select_suggestion_candidates_preferred_format_and_conductor_wiring_and_prompt_winners(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_conductor_loop", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file,
        name="Kênh Điều Phối Học",
        niche="Chăm sóc da",
        content_policy="full_ai",
    )

    update_channel_profile(
        paths.db_file,
        ws_id,
        {"stage": "monetize", "goal_mix": {"monetize": {"growth": 50, "promo": 50}}},
        actor="test",
    )

    fmt_default = _insert_format(paths.db_file, ws_id, "Format Điểm Nhiệt Cao", trend_score=9.5)
    fmt_winner = _insert_format(paths.db_file, ws_id, "Format Chốt Đơn Đỉnh", trend_score=1.2)
    fmt_unused = _insert_format(paths.db_file, ws_id, "Format Chưa Có Video Mẫu", trend_score=0.5)

    analysis_json = json.dumps({"hook": "Mở đầu 2 giây", "analysis_mode": "video"}, ensure_ascii=False)
    with get_conn(paths.db_file) as conn:
        t_high = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_high', 'https://tiktok.com/@x/video/1', '2026-11-26T00:00:00Z', 95.0, 'done', ?, ?)
                """,
                (ws_id, analysis_json, fmt_default),
            ).lastrowid
            or 0
        )
        t_win_1 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_win_1', 'https://tiktok.com/@x/video/2', '2026-11-26T00:00:00Z', 70.0, 'done', ?, ?)
                """,
                (ws_id, analysis_json, fmt_winner),
            ).lastrowid
            or 0
        )
        t_win_2 = int(
            conn.execute(
                """
                INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json, format_id)
                VALUES (?, 'tiktok', 'tt_win_2', 'https://tiktok.com/@x/video/3', '2026-11-26T00:00:00Z', 68.0, 'done', ?, ?)
                """,
                (ws_id, analysis_json, fmt_winner),
            ).lastrowid
            or 0
        )

    # 1. `select_suggestion_candidates`: without `preferred_format_id`, `t_high` comes first;
    #    with `preferred_format_id=fmt_winner`, `t_win_1` & `t_win_2` move to the front;
    #    with `preferred_format_id=fmt_unused` (no matching trend item), order matches baseline!
    base_order = [
        int(r["id"])
        for r in select_suggestion_candidates(paths.db_file, workspace_id=ws_id)
    ]
    assert base_order == [t_high, t_win_1, t_win_2]

    pref_order = [
        int(r["id"])
        for r in select_suggestion_candidates(
            paths.db_file, workspace_id=ws_id, preferred_format_id=fmt_winner
        )
    ]
    assert pref_order == [t_win_1, t_win_2, t_high]

    missing_fmt_order = [
        int(r["id"])
        for r in select_suggestion_candidates(
            paths.db_file, workspace_id=ws_id, preferred_format_id=fmt_unused
        )
    ]
    assert missing_fmt_order == base_order

    # 2. Seed `format_stats` so `fmt_winner` + `social_proof` is the clear exploit winner (`posts >= 3`)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO format_stats (workspace_id, format_id, angle, content_kind, posts, score)
            VALUES
                (?, ?, 'social_proof', 'promo', 5, 42000.0),
                (?, ?, '', 'growth', 4, 2.5)
            """,
            (ws_id, fmt_winner, ws_id, fmt_winner),
        )

    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Kem Chống Nắng Phổ Rộng",
        kind="affiliate",
        affiliate_url="https://shope.ee/kcn?sub={sub_id}",
    )
    camp = create_campaign(
        paths.db_file,
        ws_id,
        name="Chiến dịch KCN Vòng Học",
        offer_id=offer["id"],
        daily_target=2,
    )

    # Find a deterministic seed where both draws (`growth` and `promo`) roll >= 0.3 (`exploit`)
    seed_exploit = next(
        s
        for s in range(1, 500)
        if (lambda r: r.random() >= 0.3 and r.random() >= 0.3)(random.Random(s))
    )
    writer = FirstCandidateSuggestWriter()
    tick_res = run_conductor_tick(
        paths,
        now_dt=datetime(2026, 11, 27, 4, 0, tzinfo=timezone.utc),
        writer_provider=writer,
        campaign_id=camp["id"],
        rng=random.Random(seed_exploit),
    )
    assert tick_res["created"] == 2
    assert tick_res["exploit"] == 2
    assert tick_res["explore"] == 0

    # Prompt of `make_suggestions` contains the format name from `format_stats` ("Format Chốt Đơn Đỉnh")
    # and explicitly instructs using `social_proof` on the promo call!
    assert len(writer.prompts) == 2
    assert all("Format Chốt Đơn Đỉnh" in p for p in writer.prompts)
    promo_prompt = next(p for p in writer.prompts if "QUẢNG BÁ CHUYỂN ĐỔI" in p)
    assert "social_proof" in promo_prompt

    items = list_campaign_items(paths.db_file, camp["id"])
    assert len(items) == 2
    by_kind = {i["kind"]: i for i in items}

    # Both growth and promo suggestions picked `fmt_winner` (from `t_win_1` and `t_win_2`, skipping `t_high`!)
    assert by_kind["growth"]["format_id"] == fmt_winner
    assert by_kind["promo"]["format_id"] == fmt_winner
    # Even though `FirstCandidateSuggestWriter` returned `angle='benefit'`, `formula_json.angle` & `content_items.angle` saved `'social_proof'`!
    assert by_kind["promo"]["angle"] == "social_proof"
    promo_sug = query_one(
        paths.db_file,
        "SELECT format_id, formula_json FROM suggestions WHERE id = ?",
        (by_kind["promo"]["suggestion_id"],),
    )
    assert promo_sug is not None
    assert int(promo_sug["format_id"]) == fmt_winner
    assert json.loads(str(promo_sug["formula_json"]))["angle"] == "social_proof"

    # Also verify direct `make_suggestions` fallback when `format_stats` is empty for a workspace
    ws_fallback = create_workspace(paths.db_file, name="Kênh Chưa Có Format Stats", niche="Du lịch")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO trend_items (workspace_id, source, external_id, url, published_at, score, analysis_status, analysis_json)
            VALUES (?, 'tiktok', 'tt_fb_1', 'https://tiktok.com/@d/video/1', '2026-11-26T00:00:00Z', 80.0, 'done', ?)
            """,
            (ws_fallback, analysis_json),
        )
    writer_fb = FirstCandidateSuggestWriter()
    sids_fb = make_suggestions(
        paths,
        writer_provider=writer_fb,
        max_suggestions=1,
        workspace_id=ws_fallback,
        content_kind="growth",
        notify=False,
        auto_produce=False,
    )
    assert len(sids_fb) == 1
    assert "Format Chốt Đơn Đỉnh" not in writer_fb.prompts[0]
