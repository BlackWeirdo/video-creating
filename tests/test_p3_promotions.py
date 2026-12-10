"""Real SQLite + FastAPI TestClient tests for WP-3.3 Promotion Router (no mocks)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai import AIError, AIProvider
from videocreator.app import create_app
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign, update_campaign
from videocreator.campaigns.router import assign_promotion, create_promotion, update_promotion
from videocreator.channels import update_channel_profile
from videocreator.db import get_conn, query_all, query_one
from videocreator.jobs import QuotaWaitRequested
from videocreator.offers import create_offer, get_offer
from videocreator.products import add_product_image
from videocreator.safe_paths import resolve_within
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class DeterministicPromotionRouterAI(AIProvider):
    """Handwritten deterministic writer handling both PromotionFitBatch and SuggestionsBatchSchema."""

    def __init__(
        self,
        *,
        fit_scores: dict[int, tuple[float, str]] | None = None,
        extra_unknown_ws: int | None = None,
    ) -> None:
        self.fit_scores = dict(fit_scores or {})
        self.extra_unknown_ws = extra_unknown_ws
        self.prompts: list[str] = []

    def generate_text(
        self, prompt: str, *, system: str = "", temperature: float = 0.7
    ) -> str:
        self.prompts.append(prompt)
        return "ok"

    def generate_json(
        self, prompt: str, schema: type[T], *, system: str = ""
    ) -> T:
        self.prompts.append(prompt)
        fields = getattr(schema, "model_fields", {})
        if "items" in fields:
            out_items: list[dict[str, object]] = [
                {"workspace_id": ws_id, "fit": fit, "reason": reason}
                for ws_id, (fit, reason) in self.fit_scores.items()
            ]
            if self.extra_unknown_ws is not None:
                out_items.append(
                    {
                        "workspace_id": self.extra_unknown_ws,
                        "fit": 0.95,
                        "reason": "Kênh lạ không thuộc ứng viên",
                    }
                )
            return schema.model_validate({"items": out_items})

        # Fallback: SuggestionsBatchSchema for Conductor ticks
        m = re.search(r'"trend_item_id":\s*(\d+)', prompt)
        tid = int(m.group(1)) if m else 1
        return schema.model_validate(
            {
                "suggestions": [
                    {
                        "trend_item_id": tid,
                        "text": "Gợi ý nội dung từ xu hướng",
                        "formula_name": "hook-first",
                        "angle": "benefit",
                        "beats": [
                            {
                                "role": "hook",
                                "duration_s": 3.0,
                                "visual_source": "ai_broll",
                                "description": "Mở đầu nhanh",
                                "shot_id": None,
                                "product_visible": False,
                            }
                        ],
                    }
                ]
            }
        )


def _seed_trend(db_file: Path, ws_id: int, ext_id: str) -> int:
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (
                workspace_id, source, external_id, url, author, caption,
                published_at, score, analysis_json, analysis_status
            )
            VALUES (?, 'tiktok', ?, ?, 'author', 'trend', '2026-11-27T10:00:00Z', 10.0, '{"analysis_mode":"video","hook":"hay"}', 'done')
            """,
            (ws_id, ext_id, f"https://example.com/{ext_id}"),
        )
        return int(cur.lastrowid or 0)


def test_promotion_assign_scores_clones_offer_with_images_once_and_filters_unknown_ws(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_promo_assign", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(paths.db_file, name="Kênh Nguồn Gia Dụng", niche="Gia dụng")
    ws_fit = create_workspace(paths.db_file, name="Kênh Bếp Hợp", niche="Nấu ăn")
    ws_low = create_workspace(paths.db_file, name="Kênh Game Không Hợp", niche="Gaming")
    ws_inelig = create_workspace(paths.db_file, name="Kênh Chưa Nhận Quảng Bá", niche="Du lịch")

    # Eligible channels have active campaigns with `accept_promotions = 1`
    for ws in (ws_src, ws_fit, ws_low):
        c = create_campaign(paths.db_file, ws, name=f"Campaign WS {ws}", daily_target=2)
        update_campaign(paths.db_file, c["id"], {"accept_promotions": True})

    # `ws_inelig` has an active campaign with `accept_promotions = 0` (must NOT appear in prompt)
    create_campaign(paths.db_file, ws_inelig, name="Campaign Không Nhận", daily_target=2)

    src_offer = create_offer(
        paths.db_file,
        ws_src,
        name="Nồi chiên không dầu Pro",
        kind="affiliate",
        material="Thép không gỉ",
        facts={"notes": "Dung tích 6L"},
        source_url="https://shop.example.com/noi-chien",
        affiliate_url="https://aff.example.com/nc?sub={sub_id}",
        network="shopee",
        price=1500000,
        commission_pct=8.5,
        profile={"usp": ["Ít dầu mỡ"], "cta": "Mua ngay"},
    )
    img_tmp = tmp_path / "upload_nc.png"
    img_tmp.write_bytes(b"\x89PNG\r\n\x1a\nfake_png_bytes")
    add_product_image(
        paths,
        int(src_offer["product_id"]),
        temp_file=img_tmp,
        original_filename="noi_chien.png",
    )
    src_offer_full = get_offer(paths.db_file, int(src_offer["id"]))
    assert src_offer_full is not None
    orig_img_rel = src_offer_full["product"]["images"][0]
    orig_img_path = resolve_within(paths.media_dir, orig_img_rel)
    assert orig_img_path.is_file()

    ai = DeterministicPromotionRouterAI(
        fit_scores={
            ws_src: (1.7, "Kênh nguồn khớp hoàn toàn"),  # > 1.0 -> clamped to 1.0
            ws_fit: (0.7, "Hợp ngách bếp núc"),
            ws_low: (0.3, "Lệch tệp khán giả"),
        },
        extra_unknown_ws=9999,
    )
    app.state.writer_provider = ai

    with TestClient(app) as client:
        # Strict bool check on campaign `accept_promotions`
        camp_inelig = create_campaign(paths.db_file, ws_inelig, name="Tmp", daily_target=1)
        bad_patch = client.patch(
            f"/api/v1/campaigns/{camp_inelig['id']}",
            json={"accept_promotions": "1"},
        )
        assert bad_patch.status_code == 400

        res = client.post(
            "/api/v1/promotions",
            json={
                "workspace_id": ws_src,
                "offer_id": src_offer["id"],
                "name": "Đẩy Nồi Chiên T12",
                "audience_brief": "Gia đình nấu ăn tại nhà",
                "max_items_per_channel": 5,
            },
        )
        assert res.status_code == 201
        promo = res.json()["promotion"]
        promo_id = int(promo["id"])

        # Prompt must exclude `ws_inelig` and wrap `<untrusted_offer>`
        assert len(ai.prompts) == 1
        assert f"workspace_id={ws_inelig}" not in ai.prompts[0]
        assert "<untrusted_offer>" in ai.prompts[0]

        asgns = promo["assignments"]
        assert [int(a["workspace_id"]) for a in asgns] == [ws_src, ws_fit, ws_low]
        assert asgns[0]["fit_score"] == pytest.approx(1.0)  # clamped from 1.7
        assert [a["selected"] for a in asgns] == [True, True, False]
        assert all(int(a["workspace_id"]) != 9999 for a in asgns)

        # Ineligible channel shown in UI list with required reason
        assert any(
            int(ch["workspace_id"]) == ws_inelig
            and ch["reason"] == "Chưa có campaign nhận quảng bá"
            for ch in promo["ineligible_channels"]
        )

        # Source workspace uses original offer; `ws_fit` received a cloned offer + copied image
        assert int(asgns[0]["offer_id"]) == int(src_offer["id"])
        cloned_offer_id = int(asgns[1]["offer_id"])
        assert cloned_offer_id != int(src_offer["id"])
        cloned_offer = get_offer(paths.db_file, cloned_offer_id)
        assert cloned_offer is not None
        assert int(cloned_offer["workspace_id"]) == ws_fit
        assert cloned_offer["status"] == "active"
        assert int(cloned_offer["product_id"]) != int(src_offer["product_id"])
        assert len(cloned_offer["product"]["images"]) == 1
        cloned_img_path = resolve_within(
            paths.media_dir, cloned_offer["product"]["images"][0]
        )
        assert cloned_img_path.is_file()
        assert orig_img_path.is_file()  # Original product image remained untouched!

        audit = query_one(
            paths.db_file,
            "SELECT * FROM audit_log WHERE action = 'offer.cloned_for_promotion' AND object_id = ?",
            (cloned_offer_id,),
        )
        assert audit is not None

        # Re-assigning where `ws_fit` stays selected does NOT create a second clone; dropping `< 0.6` clears `selected` but keeps cloned offer
        ai.fit_scores[ws_fit] = (0.4, "Tạm lệch tệp")
        re_res = client.post(f"/api/v1/promotions/{promo_id}/assign")
        assert re_res.status_code == 200
        re_fit = next(
            a for a in re_res.json()["assignments"] if int(a["workspace_id"]) == ws_fit
        )
        assert re_fit["selected"] is False
        assert int(re_fit["offer_id"]) == cloned_offer_id
        offers_ws_fit = query_all(
            paths.db_file, "SELECT id FROM offers WHERE workspace_id = ?", (ws_fit,)
        )
        assert len(offers_ws_fit) == 1


def test_conductor_promotion_routing_mix_balancing_and_limits(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_promo_cond", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(
        paths.db_file, name="Nguồn", niche="Review", content_policy="full_ai"
    )
    ws_dest = create_workspace(
        paths.db_file, name="Kênh Monetize", niche="Công nghệ", content_policy="full_ai"
    )
    ws_off = create_workspace(
        paths.db_file, name="Kênh Không Nhận", niche="Thể thao", content_policy="full_ai"
    )

    for ws in (ws_dest, ws_off):
        update_channel_profile(paths.db_file, ws, {"stage": "monetize"})  # 60/40 mix

    for idx in range(25):
        _seed_trend(paths.db_file, ws_dest, f"tr_dest_{idx}")
        _seed_trend(paths.db_file, ws_off, f"tr_off_{idx}")

    src_offer = create_offer(
        paths.db_file,
        ws_src,
        name="Tai nghe Bluetooth",
        kind="own",
        source_url="https://shop.example.com/tainghe",
    )
    own_offer_dest = create_offer(
        paths.db_file,
        ws_dest,
        name="Bàn phím cơ riêng",
        kind="own",
        source_url="https://shop.example.com/banphim",
    )

    # 1. Traffic-only campaign on `ws_dest` with `accept_promotions = True` vs `ws_off` (`accept_promotions = False`)
    camp_traffic_accept = create_campaign(
        paths.db_file, ws_dest, name="Traffic nhận promo", offer_id=None, daily_target=5
    )
    update_campaign(paths.db_file, camp_traffic_accept["id"], {"accept_promotions": True})

    create_campaign(
        paths.db_file, ws_off, name="Traffic từ chối promo", offer_id=None, daily_target=5
    )

    ai = DeterministicPromotionRouterAI(
        fit_scores={ws_dest: (0.85, "Rất hợp đồ công nghệ")}
    )
    promo = create_promotion(
        paths,
        workspace_id=ws_src,
        offer_id=int(src_offer["id"]),
        name="Đẩy tai nghe",
        max_items_per_channel=2,
        writer_provider=ai,
    )
    promo_id = int(promo["id"])
    cloned_offer_id = int(promo["assignments"][0]["offer_id"])

    day1 = datetime(2026, 11, 25, 3, 0, tzinfo=timezone.utc)
    run_conductor_tick(paths, now_dt=day1, writer_provider=ai)

    dest_items_d1 = query_all(
        paths.db_file,
        """
        SELECT ci.*, s.offer_id AS sug_offer_id
        FROM content_items ci
        JOIN suggestions s ON s.id = ci.suggestion_id
        WHERE ci.campaign_id = ?
        ORDER BY ci.id ASC
        """,
        (camp_traffic_accept["id"],),
    )
    # monetize 60/40 of daily_target=5 -> 2 promo + 3 growth
    dest_promo = [it for it in dest_items_d1 if it["kind"] == "promo"]
    dest_growth = [it for it in dest_items_d1 if it["kind"] == "growth"]
    assert len(dest_promo) == 2
    assert len(dest_growth) == 3
    assert all(int(it["promotion_id"]) == promo_id for it in dest_promo)
    assert all(int(it["sug_offer_id"]) == cloned_offer_id for it in dest_promo)

    # `ws_off` (`accept_promotions = 0`) creates 5 growth items
    off_items = query_all(
        paths.db_file,
        "SELECT kind FROM content_items WHERE workspace_id = ?",
        (ws_off,),
    )
    assert len(off_items) == 5
    assert all(it["kind"] == "growth" for it in off_items)

    # 2. On day 2, `max_items_per_channel = 2` is already reached by `ws_dest`, so this promotion yields 0 new items!
    day2 = day1 + timedelta(days=1)
    run_conductor_tick(paths, now_dt=day2, writer_provider=ai)
    dest_promo_d2 = query_all(
        paths.db_file,
        "SELECT * FROM content_items WHERE promotion_id = ? AND workspace_id = ?",
        (promo_id, ws_dest),
    )
    assert len(dest_promo_d2) == 2

    # 3. Campaign with own active offer + 1 active in-window promotion balances promo slots (promotion first on tie, then own offer)
    update_campaign(paths.db_file, camp_traffic_accept["id"], {"status": "ended"})
    camp_mixed = create_campaign(
        paths.db_file,
        ws_dest,
        name="Campaign có offer riêng + nhận promo",
        offer_id=int(own_offer_dest["id"]),
        daily_target=5,
    )
    update_campaign(paths.db_file, camp_mixed["id"], {"accept_promotions": True})

    promo2 = create_promotion(
        paths,
        workspace_id=ws_src,
        offer_id=int(src_offer["id"]),
        name="Đẩy tai nghe đợt 2",
        start_day="2026-11-27",
        end_day="2026-11-28",
        max_items_per_channel=10,
        writer_provider=ai,
    )
    promo2_id = int(promo2["id"])

    # Outside window (`2026-11-26`) -> promo2 skipped, uses own offer only
    day_before = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)
    run_conductor_tick(
        paths, now_dt=day_before, writer_provider=ai, campaign_id=camp_mixed["id"]
    )
    mixed_d0 = query_all(
        paths.db_file,
        "SELECT kind, promotion_id FROM content_items WHERE campaign_id = ? ORDER BY id ASC",
        (camp_mixed["id"],),
    )
    promo_d0 = [r for r in mixed_d0 if r["kind"] == "promo"]
    assert len(promo_d0) == 2
    assert all(r["promotion_id"] is None for r in promo_d0)

    # Inside window (`2026-11-27`) with paused promo2 -> still uses own offer only on a paused promo
    update_promotion(paths.db_file, promo2_id, {"status": "paused"})
    day3 = datetime(2026, 11, 27, 3, 0, tzinfo=timezone.utc)
    run_conductor_tick(
        paths, now_dt=day3, writer_provider=ai, campaign_id=camp_mixed["id"]
    )
    mixed_d3 = query_all(
        paths.db_file,
        "SELECT kind, promotion_id FROM content_items WHERE campaign_id = ? ORDER BY id ASC",
        (camp_mixed["id"],),
    )
    promo_d3 = [r for r in mixed_d3 if r["kind"] == "promo"]
    assert all(r["promotion_id"] is None for r in promo_d3)

    # Active promo2 inside window (`2026-11-28`): fresh campaign balances slots (promotion first on tie, then own offer)
    update_promotion(paths.db_file, promo2_id, {"status": "active"})
    update_campaign(paths.db_file, camp_mixed["id"], {"status": "ended"})
    camp_alt = create_campaign(
        paths.db_file,
        ws_dest,
        name="Campaign luân phiên",
        offer_id=int(own_offer_dest["id"]),
        daily_target=5,
    )
    update_campaign(paths.db_file, camp_alt["id"], {"accept_promotions": True})
    day4 = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)
    run_conductor_tick(
        paths, now_dt=day4, writer_provider=ai, campaign_id=camp_alt["id"]
    )
    alt_promos = query_all(
        paths.db_file,
        """
        SELECT ci.promotion_id, s.offer_id
        FROM content_items ci
        JOIN suggestions s ON s.id = ci.suggestion_id
        WHERE ci.campaign_id = ? AND ci.kind = 'promo'
        ORDER BY ci.id ASC
        """,
        (camp_alt["id"],),
    )
    # daily_target=5 on monetize (60/40) -> 2 promo slots: slot 1 -> promo2 (tie-break promo before own), slot 2 -> own_offer_dest (0 vs 1)
    assert len(alt_promos) == 2
    assert alt_promos[0]["promotion_id"] == promo2_id
    assert alt_promos[1]["promotion_id"] is None
    assert int(alt_promos[1]["offer_id"]) == int(own_offer_dest["id"])

    # API GET /api/v1/promotions reports exact `items` count per channel assignment
    with TestClient(app) as client:
        list_res = client.get("/api/v1/promotions")
        assert list_res.status_code == 200
        promos_by_id = {int(p["id"]): p for p in list_res.json()["promotions"]}
        assert promos_by_id[promo_id]["assignments"][0]["items"] == 2
        assert promos_by_id[promo2_id]["assignments"][0]["items"] == 1


class _FailingAI(AIProvider):
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def generate_text(
        self, prompt: str, *, system: str = "", temperature: float = 0.7
    ) -> str:
        raise self.exc

    def generate_json(
        self, prompt: str, schema: type[T], *, system: str = ""
    ) -> T:
        raise self.exc


def test_create_promotion_persists_with_assign_error_on_ai_or_quota_failure(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_promo_assign_err", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(paths.db_file, name="Nguồn B1", niche="Gia dụng")
    camp = create_campaign(paths.db_file, ws_src, name="Camp B1", daily_target=2)
    update_campaign(paths.db_file, camp["id"], {"accept_promotions": True})
    offer = create_offer(
        paths.db_file,
        ws_src,
        name="Máy xay sinh tố",
        kind="own",
        source_url="https://shop.example.com/mayxay",
    )

    with TestClient(app) as client:
        # 1. Writer raises AIError -> HTTP 201, non-empty assign_error, 1 promotion row, 0 assignment rows
        app.state.writer_provider = _FailingAI(AIError("upstream fail"))
        res_err = client.post(
            "/api/v1/promotions",
            json={
                "workspace_id": ws_src,
                "offer_id": offer["id"],
                "name": "Quảng bá B1 lỗi AI",
            },
        )
        assert res_err.status_code == 201
        body_err = res_err.json()
        assert body_err["assign_error"]
        promo_id = int(body_err["promotion"]["id"])
        assert (
            len(query_all(paths.db_file, "SELECT id FROM promotions")) == 1
        )
        assert (
            len(
                query_all(
                    paths.db_file,
                    "SELECT promotion_id FROM promotion_assignments WHERE promotion_id = ?",
                    (promo_id,),
                )
            )
            == 0
        )

        # 2. Switch to working writer -> POST /assign populates assignments, still 1 promotion row
        app.state.writer_provider = DeterministicPromotionRouterAI(
            fit_scores={ws_src: (0.85, "Phù hợp kênh nguồn")}
        )
        re_res = client.post(f"/api/v1/promotions/{promo_id}/assign")
        assert re_res.status_code == 200
        assert len(re_res.json()["assignments"]) == 1
        assert len(query_all(paths.db_file, "SELECT id FROM promotions")) == 1

        # 3. Writer raises QuotaWaitRequested -> HTTP 201 with quota assign_error message
        app.state.writer_provider = _FailingAI(QuotaWaitRequested("quota exhausted"))
        res_quota = client.post(
            "/api/v1/promotions",
            json={
                "workspace_id": ws_src,
                "offer_id": offer["id"],
                "name": "Quảng bá B1 hết quota",
            },
        )
        assert res_quota.status_code == 201
        assert "hết hạn mức" in res_quota.json()["assign_error"]


def test_clone_offer_isolates_missing_and_invalid_images_without_orphan_offers(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_promo_bad_img", start_worker=False)
    paths = app.state.paths

    ws_src = create_workspace(paths.db_file, name="Nguồn Ảnh Lỗi", niche="Gia dụng")
    ws_dst = create_workspace(paths.db_file, name="Đích Ảnh Lỗi", niche="Bếp")
    camp_dst = create_campaign(paths.db_file, ws_dst, name="Camp Đích", daily_target=2)
    update_campaign(paths.db_file, camp_dst["id"], {"accept_promotions": True})

    src_offer = create_offer(
        paths.db_file,
        ws_src,
        name="Chảo chống dính",
        kind="own",
        source_url="https://shop.example.com/chao",
    )
    src_pid = int(src_offer["product_id"])
    for fname in ("valid_keep.png", "valid_missing.png"):
        f_up = tmp_path / fname
        f_up.write_bytes(b"\x89PNG\r\n\x1a\nok_img")
        add_product_image(paths, src_pid, temp_file=f_up, original_filename=fname)

    full_src = get_offer(paths.db_file, int(src_offer["id"]))
    assert full_src is not None
    rel_keep, rel_missing = full_src["product"]["images"]
    # Delete the 2nd image from disk and inject a disallowed .bmp path into `images_json` via SQL
    resolve_within(paths.media_dir, rel_missing).unlink()
    bad_rel = f"products/{src_pid}/bad_ext.bmp"
    bad_abs = resolve_within(paths.media_dir, bad_rel)
    bad_abs.parent.mkdir(parents=True, exist_ok=True)
    bad_abs.write_bytes(b"BMfake")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE products SET images_json = ? WHERE id = ?",
            (json.dumps([rel_missing, bad_rel, rel_keep]), src_pid),
        )

    ai = DeterministicPromotionRouterAI(
        fit_scores={ws_dst: (0.9, "Hợp kênh bếp")}
    )
    promo = create_promotion(
        paths,
        workspace_id=ws_src,
        offer_id=int(src_offer["id"]),
        name="Đẩy chảo B1",
        writer_provider=ai,
    )
    asgns = promo["assignments"]
    assert len(asgns) == 1
    assert asgns[0]["selected"] is True
    cloned_oid = int(asgns[0]["offer_id"])
    cloned_offer = get_offer(paths.db_file, cloned_oid)
    assert cloned_offer is not None
    assert len(cloned_offer["product"]["images"]) == 1

    # Re-assigning does not duplicate the cloned offer
    assign_promotion(paths, int(promo["id"]), writer_provider=ai)
    assert len(query_all(paths.db_file, "SELECT id FROM offers WHERE workspace_id = ?", (ws_dst,))) == 1
