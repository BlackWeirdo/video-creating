"""Real SQLite + local HTTP server + FastAPI TestClient tests for WP-3.4 Offer Scout (no mocks)."""
from __future__ import annotations

import functools
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai import AIProvider
from videocreator.app import create_app
from videocreator.db import get_conn, query_all
from videocreator.offer_scout import (
    ignore_offer_candidate,
    import_offer_candidates_csv,
    score_all_offer_candidates,
    top_offer_candidates,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


class DeterministicOfferWriter(AIProvider):
    """Handwritten writer extracting structured USP/profile for `import_offer_from_url`."""

    def generate_text(
        self, prompt: str, *, system: str = "", temperature: float = 0.7
    ) -> str:
        return "ok"

    def generate_json(
        self, prompt: str, schema: type[T], *, system: str = ""
    ) -> T:
        return schema.model_validate(
            {
                "name": "Bình Giữ Nhiệt Inox 316 Elmich 500ml",
                "material": "Inox 316",
                "facts": {"price": "289000 VND", "notes": "Giữ nóng 12h"},
                "profile": {
                    "usp": ["Ruột Inox 316 chuẩn y tế"],
                    "pains": ["Bình thường bị gỉ hoặc ám mùi"],
                    "personas": ["Dân văn phòng"],
                    "objections": ["Giá cao"],
                    "cta": "Đặt ngay",
                    "compliance_notes": "",
                },
            }
        )


def _start_offer_page_server(html_body: str) -> tuple[ThreadingHTTPServer, list[str]]:
    seen_paths: list[str] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            seen_paths.append(self.path)
            if self.path.startswith("/product"):
                raw = html_body.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path.startswith("/images/"):
                png = b"\x89PNG\r\n\x1a\nfake_png_bytes"
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, _format: str, *_args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    th = Thread(target=functools.partial(server.serve_forever, poll_interval=0.1), daemon=True)
    th.start()
    return server, seen_paths


def test_offer_scout_csv_import_dedupe_and_scoring_math(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_scout_csv", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng")

    raw_csv = (SAMPLES_DIR / "offer_feed_semicolon.csv").read_bytes()
    mapping = {
        "name": "Tên sản phẩm",
        "url": "Link gốc",
        "affiliate_url": "Link Affiliate",
        "price": "Giá bán",
        "commission_pct": "Hoa hồng %",
        "rating": "Đánh giá",
        "reviews": "Số review",
    }

    res1 = import_offer_candidates_csv(
        paths, ws_id, raw_csv, network="shopee", mapping=mapping
    )
    assert res1 == {"imported": 3, "updated": 0, "skipped_rows": 1}

    top1 = top_offer_candidates(paths.db_file, ws_id, limit=5)
    assert len(top1) == 3
    # Candidate without price scores 0.0
    no_price = next(c for c in top1 if "Đèn Bàn Học" in c["name"])
    assert no_price["opportunity_score"] == 0.0

    # Ignore 1 candidate and re-import CSV -> no new rows, updated count incremented, `ignored` preserved!
    ignore_offer_candidate(paths.db_file, no_price["id"])
    res2 = import_offer_candidates_csv(
        paths, ws_id, raw_csv, network="shopee", mapping=mapping
    )
    assert res2 == {"imported": 0, "updated": 3, "skipped_rows": 1}
    assert len(query_all(paths.db_file, "SELECT id FROM offer_candidates")) == 3
    assert all("Đèn Bàn Học" not in c["name"] for c in top_offer_candidates(paths.db_file, ws_id, limit=5))

    # Add recent trend_items (both accented & unaccented captions) matching `Bình Giữ Nhiệt Inox` -> boosts demand & score!
    binh_before = next(
        c for c in top_offer_candidates(paths.db_file, ws_id, limit=5) if "Bình Giữ Nhiệt" in c["name"]
    )
    with get_conn(paths.db_file) as conn:
        for idx, cap in enumerate(
            (
                "Review bình giữ nhiệt văn phòng siêu bền",
                "So sánh binh giu nhiet inox 316 và loại thường",
                "Mẹo chọn bình giữ nhiệt mùa hè",
            )
        ):
            conn.execute(
                """
                INSERT INTO trend_items (
                    workspace_id, source, external_id, url, author, caption,
                    published_at, fetched_at, score
                )
                VALUES (?, 'tiktok', ?, ?, 'a', ?, '2026-11-26T10:00:00Z', ?, 10.0)
                """,
                (
                    ws_id,
                    f"tr_{idx}",
                    f"https://tiktok.example.com/{idx}",
                    cap,
                    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                ),
            )
    score_all_offer_candidates(paths.db_file)
    top_after = top_offer_candidates(paths.db_file, ws_id, limit=5)
    binh_after = next(c for c in top_after if "Bình Giữ Nhiệt" in c["name"])
    assert binh_after["score"]["m"] == 3
    assert binh_after["score"]["demand"] > binh_before["score"]["demand"]
    assert binh_after["opportunity_score"] > binh_before["opportunity_score"]


def test_create_offer_from_candidate_never_hits_affiliate_url_and_handles_offline_fallback(
    tmp_path: Path,
) -> None:
    html_sample = (SAMPLES_DIR / "offer_page_jsonld.html").read_text(encoding="utf-8")
    server, seen_paths = _start_offer_page_server(html_sample)
    port = server.server_port

    app = create_app(data_dir=tmp_path / "data_scout_create", start_worker=False)
    paths = app.state.paths
    app.state.writer_provider = DeterministicOfferWriter()
    app.state.allow_private_offer_hosts = True
    ws_id = create_workspace(paths.db_file, name="Kênh Tạo Offer", niche="Gia dụng")

    csv_text = (
        "name;url;affiliate_url;price;commission_pct;rating;reviews\n"
        f"Bình Inox Online;http://127.0.0.1:{port}/product-1;http://127.0.0.1:{port}/aff-secret-1?sub={{sub_id}};289.000;10;4.9;318\n"
        f"Bình Offline Fallback;http://127.0.0.1:{port}/product-offline;http://127.0.0.1:{port}/aff-secret-2?sub={{sub_id}};199.000;8;4.5;100\n"
        f"Thiếu Link Affiliate;http://127.0.0.1:{port}/product-no-aff;;150.000;10;4.5;80\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        imp_res = client.post(
            "/api/v1/offer-candidates/import",
            files={"file": ("feed.csv", csv_text, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "network": "shopee",
                "mapping": json.dumps(
                    {
                        "name": "name",
                        "url": "url",
                        "affiliate_url": "affiliate_url",
                        "price": "price",
                        "commission_pct": "commission_pct",
                        "rating": "rating",
                        "reviews": "reviews",
                    }
                ),
            },
        )
        assert imp_res.status_code == 200
        list_res = client.get(f"/api/v1/offer-candidates?workspace_id={ws_id}&limit=5")
        assert list_res.status_code == 200
        cands = list_res.json()["candidates"]
        cand_online = next(c for c in cands if c["name"] == "Bình Inox Online")
        cand_offline = next(c for c in cands if c["name"] == "Bình Offline Fallback")
        cand_no_aff = next(c for c in cands if c["name"] == "Thiếu Link Affiliate")

        # 1. Missing affiliate_url -> 400
        no_aff_res = client.post(f"/api/v1/offer-candidates/{cand_no_aff['id']}/create-offer")
        assert no_aff_res.status_code == 400

        # 2. Online product page -> imported from JSON-LD/HTML, and ZERO requests sent to `affiliate_url`!
        ok_res = client.post(f"/api/v1/offer-candidates/{cand_online['id']}/create-offer")
        assert ok_res.status_code == 201
        ok_body = ok_res.json()
        assert ok_body["fallback_manual"] is False
        assert ok_body["offer"]["name"] == "Bình Giữ Nhiệt Inox 316 Elmich 500ml"
        assert "/product-1" in seen_paths
        assert all("/aff-secret" not in p for p in seen_paths)

        # 3. Shut down server -> offline page gracefully falls back to creating offer manually from CSV data
        server.shutdown()
        server.server_close()

        fb_res = client.post(f"/api/v1/offer-candidates/{cand_offline['id']}/create-offer")
        assert fb_res.status_code == 201
        fb_body = fb_res.json()
        assert fb_body["fallback_manual"] is True
        assert fb_body["offer"]["name"] == "Bình Offline Fallback"
        assert float(fb_body["offer"]["price"]) == pytest.approx(199000.0)


def test_create_offer_from_promoted_or_ignored_candidate_returns_400(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_scout_dup", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Chống Trùng", niche="Gia dụng")

    csv_bytes = (
        "name;url;affiliate_url;price;commission_pct\n"
        "SP Trùng 1;http://127.0.0.1:1/p1;http://127.0.0.1:1/aff1?sub={sub_id};150.000;10\n"
        "SP Bỏ Qua 2;http://127.0.0.1:1/p2;http://127.0.0.1:1/aff2?sub={sub_id};200.000;12\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        imp_res = client.post(
            "/api/v1/offer-candidates/import",
            files={"file": ("dup.csv", csv_bytes, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "network": "shopee",
                "mapping": json.dumps(
                    {
                        "name": "name",
                        "url": "url",
                        "affiliate_url": "affiliate_url",
                        "price": "price",
                        "commission_pct": "commission_pct",
                    }
                ),
            },
        )
        assert imp_res.status_code == 200
        cands = client.get(f"/api/v1/offer-candidates?workspace_id={ws_id}&limit=5").json()["candidates"]
        cand1 = next(c for c in cands if c["name"] == "SP Trùng 1")
        cand2 = next(c for c in cands if c["name"] == "SP Bỏ Qua 2")

        first_res = client.post(f"/api/v1/offer-candidates/{cand1['id']}/create-offer")
        assert first_res.status_code == 201
        created_oid = int(first_res.json()["offer"]["id"])

        second_res = client.post(f"/api/v1/offer-candidates/{cand1['id']}/create-offer")
        assert second_res.status_code == 400
        assert f"Offer #{created_oid}" in second_res.json()["detail"]
        assert len(query_all(paths.db_file, "SELECT id FROM offers WHERE workspace_id = ?", (ws_id,))) == 1

        ig_res = client.post(f"/api/v1/offer-candidates/{cand2['id']}/ignore")
        assert ig_res.status_code == 200
        ig_create = client.post(f"/api/v1/offer-candidates/{cand2['id']}/create-offer")
        assert ig_create.status_code == 400
        assert ig_create.json()["detail"] == "Ứng viên đã bị bỏ qua."
        assert len(query_all(paths.db_file, "SELECT id FROM offers WHERE workspace_id = ?", (ws_id,))) == 1
