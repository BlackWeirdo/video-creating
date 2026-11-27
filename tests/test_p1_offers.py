"""Real SQLite + FastAPI TestClient tests for WP-1.2 Offers CRUD and workspace isolation (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.products import get_product, list_products
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local


def test_offer_creation_links_workspace_product_and_validates_inputs(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_a = create_workspace(paths.db_file, name="Kênh Mỹ Phẩm A", niche="Skincare")

    with TestClient(app) as client:
        # 1. Affiliate without affiliate_url -> HTTP 400 (and no orphan product created)
        bad_aff = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_a,
                "name": "Serum Vitamin C",
                "kind": "affiliate",
                "network": "shopee",
            },
        )
        assert bad_aff.status_code == 400
        assert list_products(paths.db_file, workspace_id=ws_a, include_hidden=True) == []

        # Non-http affiliate_url -> HTTP 400
        bad_scheme = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_a,
                "name": "Serum Vitamin C",
                "kind": "affiliate",
                "affiliate_url": "ftp://shopee.vn/item/1",
            },
        )
        assert bad_scheme.status_code == 400

        # Commission > 100 -> HTTP 400
        bad_comm = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_a,
                "name": "Serum Vitamin C",
                "kind": "own",
                "commission_pct": 120,
            },
        )
        assert bad_comm.status_code == 400

        # Unknown profile_json key -> HTTP 400
        bad_prof = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_a,
                "name": "Serum Vitamin C",
                "kind": "own",
                "profile": {"usp": ["Thấm nhanh"], "secret_hack": "nope"},
            },
        )
        assert bad_prof.status_code == 400

        # 2. Valid affiliate offer creates exactly 1 product in the same workspace
        ok = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_a,
                "name": "Serum Rau Má Phục Hồi 30ml",
                "kind": "affiliate",
                "material": "Chiết xuất rau má Madagascar",
                "source_url": "https://example.com/products/serum-rau-ma",
                "affiliate_url": "https://shope.ee/abc123xyz",
                "network": "shopee",
                "price": 259000,
                "currency": "VND",
                "commission_pct": 12.5,
                "profile": {
                    "usp": ["Làm dịu da đỏ sau 15 phút", "Không cồn không hương liệu"],
                    "pains": ["Da kích ứng sau nắng"],
                    "personas": ["Sinh viên và nhân viên văn phòng da nhạy cảm"],
                    "objections": ["Sợ bết dính khi bôi ban ngày"],
                    "cta": "Bấm giỏ hàng góc trái nhận mã giảm hôm nay",
                    "compliance_notes": "Mỹ phẩm hỗ trợ chăm sóc da, không phải thuốc",
                },
            },
        )
        assert ok.status_code == 201, ok.text
        offer = ok.json()["offer"]
        assert offer["workspace_id"] == ws_a
        assert offer["kind"] == "affiliate"
        assert offer["affiliate_url"] == "https://shope.ee/abc123xyz"
        assert offer["commission_pct"] == 12.5
        assert offer["profile"]["usp"] == ["Làm dịu da đỏ sau 15 phút", "Không cồn không hương liệu"]
        assert offer["product"] is not None

        ws_products = list_products(paths.db_file, workspace_id=ws_a, include_hidden=True)
        assert len(ws_products) == 1
        assert ws_products[0]["id"] == offer["product_id"]
        assert ws_products[0]["workspace_id"] == ws_a
        assert ws_products[0]["name"] == "Serum Rau Má Phục Hồi 30ml"

        # PATCH updates offer & product; clearing affiliate_url on affiliate offer fails with 400
        bad_patch = client.patch(
            f"/api/v1/offers/{offer['id']}",
            json={"affiliate_url": ""},
        )
        assert bad_patch.status_code == 400

        good_patch = client.patch(
            f"/api/v1/offers/{offer['id']}",
            json={"name": "Serum Rau Má Phục Hồi Bản Mới", "status": "paused"},
        )
        assert good_patch.status_code == 200
        assert good_patch.json()["offer"]["status"] == "paused"
        assert good_patch.json()["offer"]["product"]["name"] == "Serum Rau Má Phục Hồi Bản Mới"

        # Default list_offers excludes paused; include_inactive=true includes it
        active_list = client.get(f"/api/v1/offers?workspace_id={ws_a}").json()["offers"]
        assert active_list == []
        all_list = client.get(f"/api/v1/offers?workspace_id={ws_a}&include_inactive=true").json()["offers"]
        assert len(all_list) == 1


def test_delete_unreferenced_offer_keeps_product_and_workspace_isolation(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_1 = create_workspace(paths.db_file, name="Kênh Đồ Gia Dụng", niche="Gia dụng")
    ws_2 = create_workspace(paths.db_file, name="Kênh Phụ Kiện Số", niche="Tech")

    with TestClient(app) as client:
        r1 = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_1,
                "name": "Ấm Đun Siêu Tốc Inox 304",
                "kind": "own",
                "price": 390000,
            },
        )
        assert r1.status_code == 201
        offer_1 = r1.json()["offer"]
        prod_1_id = int(offer_1["product_id"])

        r2 = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_2,
                "name": "Giá Đỡ Laptop Hợp Kim Nhôm",
                "kind": "affiliate",
                "affiliate_url": "https://tiktok.com/@shop/product/999",
                "network": "tiktok_shop",
            },
        )
        assert r2.status_code == 201
        offer_2 = r2.json()["offer"]

        # Workspace isolation: ws_1 never sees ws_2's offer
        list_ws1 = client.get(f"/api/v1/offers?workspace_id={ws_1}&include_inactive=true")
        assert list_ws1.status_code == 200
        ids_ws1 = [o["id"] for o in list_ws1.json()["offers"]]
        assert ids_ws1 == [offer_1["id"]]
        assert offer_2["id"] not in ids_ws1

        # Deleting unreferenced offer deletes `offers` row while keeping `products` row intact
        del_res = client.delete(f"/api/v1/offers/{offer_1['id']}")
        assert del_res.status_code == 200, del_res.text
        assert del_res.json()["outcome"] == "deleted"

        get_deleted = client.get(f"/api/v1/offers/{offer_1['id']}")
        assert get_deleted.status_code == 404

        preserved_product = get_product(paths.db_file, prod_1_id)
        assert preserved_product is not None
        assert preserved_product["name"] == "Ấm Đun Siêu Tốc Inox 304"


def test_patch_null_price_clears_stale_product_fact_unless_explicit_facts_given(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Trà Thảo Mộc", niche="Trà")

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/offers",
            json={
                "workspace_id": ws_id,
                "name": "Trà Hoa Cúc Đường Phèn",
                "kind": "own",
                "price": 150000,
                "facts": {"notes": "Hộp 20 gói lọc"},
            },
        )
        assert created.status_code == 201, created.text
        offer = created.json()["offer"]
        assert offer["price"] == 150000.0
        assert offer["product"]["facts"]["price"] == "150.000 VND"
        assert "price" in json.loads(offer["product"]["facts_json"])

        # PATCH price=null without `facts` -> clears `offers.price` AND deletes `price` key from product `facts_json`
        cleared = client.patch(
            f"/api/v1/offers/{offer['id']}",
            json={"price": None},
        )
        assert cleared.status_code == 200, cleared.text
        cleared_offer = cleared.json()["offer"]
        assert cleared_offer["price"] is None
        raw_facts_after_clear = json.loads(cleared_offer["product"]["facts_json"])
        assert "price" not in raw_facts_after_clear
        assert raw_facts_after_clear.get("notes") == "Hộp 20 gói lọc"
        assert cleared_offer["product"]["facts"]["price"] == ""

        # PATCH price=null WITH explicit `facts` -> explicit `facts` wins
        explicit = client.patch(
            f"/api/v1/offers/{offer['id']}",
            json={"price": None, "facts": {"price": "liên hệ"}},
        )
        assert explicit.status_code == 200, explicit.text
        explicit_offer = explicit.json()["offer"]
        assert explicit_offer["price"] is None
        assert explicit_offer["product"]["facts"]["price"] == "liên hệ"
        assert json.loads(explicit_offer["product"]["facts_json"])["price"] == "liên hệ"


def test_delete_offer_referenced_by_campaign_marks_offer_expired(tmp_path: Path) -> None:
    from videocreator.campaigns.crud import create_campaign
    from videocreator.offers import create_offer, delete_offer, get_offer

    app = create_app(data_dir=tmp_path / "data_camp_ref", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Tham Chiếu Campaign", niche="Đồ uống")

    offer = create_offer(paths.db_file, ws_id, name="Bột Cacao Nguyên Chất", kind="own", price=120000)
    create_campaign(paths.db_file, ws_id, name="Chiến dịch Cacao", offer_id=offer["id"], daily_target=2)

    del_res = delete_offer(paths.db_file, offer["id"], actor="test")
    assert del_res["outcome"] == "expired"

    refreshed = get_offer(paths.db_file, offer["id"])
    assert refreshed is not None
    assert refreshed["status"] == "expired"

