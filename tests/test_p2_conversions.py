"""Real SQLite + FastAPI TestClient + sample CSV tests for WP-2.3 conversions & campaign results (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.campaigns.crud import create_campaign
from videocreator.campaigns.results import campaign_results
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer
from videocreator.posting.accounts import upsert_account
from videocreator.posting.metrics import record_post_metric
from videocreator.tracking.conversions import (
    ConversionPeriodOverlapError,
    import_conversions_csv,
    parse_day,
    parse_number,
)
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
DAILY_COMMA_CSV = SAMPLES_DIR / "conversions_daily_comma.csv"
ORDERS_SEMICOLON_CSV = SAMPLES_DIR / "conversions_orders_semicolon.csv"


def test_parse_number_and_parse_day_cases() -> None:
    # Empty / symbols only -> 0
    assert parse_number("") == 0.0
    assert parse_number("   ") == 0.0
    assert parse_number("₫") == 0.0

    # Both `.` and `,` -> last separator is decimal
    assert parse_number("$1,234.50") == pytest.approx(1234.50)
    assert parse_number("1.234,50 đ") == pytest.approx(1234.50)
    assert parse_number("12,345,678.25 USD") == pytest.approx(12345678.25)
    assert parse_number("12.345.678,25 VNĐ") == pytest.approx(12345678.25)

    # Single separator type: multiple occurrences -> thousands separator
    assert parse_number("1.234.567") == pytest.approx(1234567.0)
    assert parse_number("1,234,567") == pytest.approx(1234567.0)

    # Single separator type: 1 occurrence with exact 3 digits after -> thousands separator
    assert parse_number("150.000") == pytest.approx(150000.0)
    assert parse_number("150.000 ₫") == pytest.approx(150000.0)
    assert parse_number("25,000") == pytest.approx(25000.0)

    # Otherwise -> decimal
    assert parse_number("12.5%") == pytest.approx(12.5)
    assert parse_number("12,5") == pytest.approx(12.5)
    assert parse_number("265.50") == pytest.approx(265.50)

    # Dates
    assert parse_day("2026-11-27") == "2026-11-27"
    assert parse_day("2026-11-27T15:30:00Z") == "2026-11-27"
    assert parse_day("27/11/2026 08:15") == "2026-11-27"
    assert parse_day("05-09-2026") == "2026-09-05"

    with pytest.raises(ValueError, match="Dòng 7"):
        parse_day("2026/99/99", line_no=7)


def test_import_both_csv_formats_idempotent_upsert_unmatched_and_encoding_guards(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_conv", start_worker=False)
    paths = app.state.paths

    ws_id = create_workspace(paths.db_file, name="Kênh Affiliate Chính", niche="Gia dụng")
    assert ws_id == 2  # Workspace #1 is default; newly created workspace is #2 (`vc2p*`)
    ws_other = create_workspace(paths.db_file, name="Kênh Khác", niche="Sách")

    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Máy Ép Chậm",
        kind="affiliate",
        affiliate_url="https://shope.ee/may-ep?sub={sub_id}",
    )
    offer_other = create_offer(
        paths.db_file,
        ws_other,
        name="Sách Kinh Tế",
        kind="affiliate",
        affiliate_url="https://shope.ee/sach?sub={sub_id}",
    )

    # Seed `tracked_links` for `vc2p1`, `vc2p2`, `vc2p7` in `ws_id`, and `vc99p999` in `ws_other`
    with get_conn(paths.db_file) as conn:
        for post_id, vid_id in ((1, 101), (2, 102), (7, 107)):
            conn.execute(
                """
                INSERT INTO tracked_links (
                    workspace_id, offer_id, post_id, video_id, platform,
                    kind, target_url, tracked_url, sub_id, attributable
                )
                VALUES (?, ?, ?, ?, 'facebook', 'affiliate', 'https://shope.ee/x', 'https://shope.ee/x', ?, 1)
                """,
                (ws_id, offer["id"], post_id, vid_id, f"vc2p{post_id}"),
            )
        # Foreign workspace tracked_link must NOT match `ws_id` imports!
        conn.execute(
            """
            INSERT INTO tracked_links (
                workspace_id, offer_id, post_id, video_id, platform,
                kind, target_url, tracked_url, sub_id, attributable
            )
            VALUES (?, ?, 999, 999, 'facebook', 'affiliate', 'https://shope.ee/y', 'https://shope.ee/y', 'vc99p999', 1)
            """,
            (ws_other, offer_other["id"]),
        )

    with TestClient(app) as client:
        # 1. Preview & import `conversions_daily_comma.csv` (with UTF-8 BOM prepended to verify `utf-8-sig`)
        comma_bytes_bom = b"\xef\xbb\xbf" + DAILY_COMMA_CSV.read_bytes()
        prev_1 = client.post(
            "/api/v1/conversions/preview",
            files={"file": ("daily.csv", comma_bytes_bom, "text/csv")},
        )
        assert prev_1.status_code == 200
        p1_json = prev_1.json()
        assert p1_json["delimiter"] == ","
        assert p1_json["columns"] == ["Date", "Sub ID", "Clicks", "Orders", "Revenue", "Commission"]
        assert len(p1_json["rows"]) == 5

        mapping_1 = {
            "sub_id": "Sub ID",
            "date": "Date",
            "clicks": "Clicks",
            "orders": "Orders",
            "revenue": "Revenue",
            "commission": "Commission",
        }
        imp_1 = client.post(
            "/api/v1/conversions/import",
            files={"file": ("daily.csv", comma_bytes_bom, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "accesstrade_daily",
                "mapping": json.dumps(mapping_1),
            },
        )
        assert imp_1.status_code == 200
        r1 = imp_1.json()
        assert r1["imported"] == 3  # (vc2p1, 11-25), (vc2p2, 11-26), (vc99p999, 11-26)
        assert r1["matched"] == 2
        assert r1["unmatched"] == ["vc99p999"]
        assert r1["skipped_rows"] == 1  # `organic_no_sub`

        row_p1 = query_one(
            paths.db_file,
            "SELECT * FROM conversions WHERE workspace_id = ? AND sub_id = 'vc2p1'",
            (ws_id,),
        )
        assert row_p1 is not None
        assert int(row_p1["post_id"]) == 1
        assert int(row_p1["video_id"]) == 101
        assert int(row_p1["clicks"]) == 60  # 45 + 15 grouped on same day
        assert int(row_p1["orders"]) == 4  # 3 + 1
        assert float(row_p1["revenue"]) == pytest.approx(1500.0)  # 1,234.50 + 265.50
        assert float(row_p1["commission"]) == pytest.approx(150.0)  # 123.45 + 26.55

        # Unmatched `vc99p999` (belongs to another workspace) is saved with `post_id IS NULL`
        row_unmatched = query_one(
            paths.db_file,
            "SELECT * FROM conversions WHERE workspace_id = ? AND sub_id = 'vc99p999'",
            (ws_id,),
        )
        assert row_unmatched is not None
        assert row_unmatched["post_id"] is None
        assert row_unmatched["video_id"] is None

        # Re-importing the exact same CSV overwrites the period without duplicating rows or doubling numbers!
        imp_1_again = client.post(
            "/api/v1/conversions/import",
            files={"file": ("daily.csv", comma_bytes_bom, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "accesstrade_daily",
                "mapping": json.dumps(mapping_1),
            },
        )
        assert imp_1_again.status_code == 200
        assert imp_1_again.json()["replaced"] == 0
        assert (
            len(
                query_all(
                    paths.db_file,
                    "SELECT id FROM conversions WHERE workspace_id = ? AND source = 'accesstrade_daily'",
                    (ws_id,),
                )
            )
            == 3
        )
        row_p1_after = query_one(
            paths.db_file,
            "SELECT clicks, orders, revenue, commission FROM conversions WHERE workspace_id = ? AND sub_id = 'vc2p1'",
            (ws_id,),
        )
        assert row_p1_after is not None
        assert int(row_p1_after["orders"]) == 4
        assert float(row_p1_after["commission"]) == pytest.approx(150.0)

        # 2. Preview & import `conversions_orders_semicolon.csv` (`;`, Vietnamese columns, `each_row_is_order=True`, embedded `abc-vc2p7-x`)
        semi_bytes = ORDERS_SEMICOLON_CSV.read_bytes()
        prev_2 = client.post(
            "/api/v1/conversions/preview",
            files={"file": ("orders.csv", semi_bytes, "text/csv")},
        )
        assert prev_2.status_code == 200
        assert prev_2.json()["delimiter"] == ";"

        imp_2 = client.post(
            "/api/v1/conversions/import",
            files={"file": ("orders.csv", semi_bytes, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "shopee_don",
                "mapping": json.dumps(
                    {
                        "sub_id": "Mã theo dõi",
                        "revenue": "Giá trị đơn",
                        "commission": "Hoa hồng",
                    }
                ),
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "each_row_is_order": "true",
            },
        )
        assert imp_2.status_code == 200
        r2 = imp_2.json()
        assert r2 == {
            "imported": 1,
            "matched": 1,
            "unmatched": [],
            "skipped_rows": 1,
            "replaced": 0,
        }
        row_p7 = query_one(
            paths.db_file,
            "SELECT * FROM conversions WHERE workspace_id = ? AND source = 'shopee_don' AND sub_id = 'vc2p7'",
            (ws_id,),
        )
        assert row_p7 is not None
        assert int(row_p7["post_id"]) == 7
        assert int(row_p7["orders"]) == 2  # 2 order rows aggregated
        assert float(row_p7["revenue"]) == pytest.approx(400000.0)  # 150.000 + 250.000
        assert float(row_p7["commission"]) == pytest.approx(48000.0)  # 18.000 + 30.000

        # 3. UTF-16 file is rejected with clear 400 error
        utf16_bytes = "Sub ID,Orders\nvc2p1,1\n".encode("utf-16")
        bad_enc = client.post(
            "/api/v1/conversions/preview",
            files={"file": ("utf16.csv", utf16_bytes, "text/csv")},
        )
        assert bad_enc.status_code == 400
        assert "UTF-8" in bad_enc.json()["detail"]


def test_campaign_results_aggregates_latest_post_metrics_and_conversions(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_results", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Đo Lường", niche="Đồ bếp")
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Chảo Gang Đúc",
        kind="affiliate",
        affiliate_url="https://shope.ee/chao?sub={sub_id}",
    )
    camp = create_campaign(
        paths.db_file,
        ws_id,
        name="Chiến dịch Chảo Gang",
        offer_id=offer["id"],
    )
    acc_fb = upsert_account(
        paths, platform="facebook", external_id="fb_r1", name="FB", access_token="t1", workspace_id=ws_id
    )
    acc_tt = upsert_account(
        paths, platform="tiktok", external_id="tt_r1", name="TT", access_token="t2", workspace_id=ws_id
    )

    with get_conn(paths.db_file) as conn:
        s1 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, 'Promo chảo gang', 'accepted', 'promo', ?)",
                (ws_id, offer["id"]),
            ).lastrowid
            or 0
        )
        s2 = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind) VALUES (?, 'Mẹo tôi chảo không dính', 'accepted', 'growth')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        v1 = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'posted', ?)",
                (ws_id, s1, json.dumps({"title": "Review Chảo Gang 5 Năm"}, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        v2 = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, plan_json) VALUES (?, ?, 'scheduled', ?)",
                (ws_id, s2, json.dumps({"title": "Cách Tôi Chảo Gang Mới Mua"}, ensure_ascii=False)),
            ).lastrowid
            or 0
        )
        conn.execute(
            "INSERT INTO content_items (campaign_id, workspace_id, kind, stage, suggestion_id, video_id) VALUES (?, ?, 'promo', 'posted', ?, ?), (?, ?, 'growth', 'scheduled', ?, ?)",
            (camp["id"], ws_id, s1, v1, camp["id"], ws_id, s2, v2),
        )

        # Video 1 has 2 `posted` posts; Video 2 has 1 `scheduled` post (0 views)
        p_fb = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-24T10:00:00Z', '2026-11-24T10:01:00Z')",
                (v1, acc_fb),
            ).lastrowid
            or 0
        )
        p_tt = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', '2026-11-24T10:00:00Z', '2026-11-24T10:02:00Z')",
                (v1, acc_tt),
            ).lastrowid
            or 0
        )
        conn.execute(
            "INSERT INTO posts (video_id, account_id, status, scheduled_at) VALUES (?, ?, 'scheduled', '2026-11-28T10:00:00Z')",
            (v2, acc_fb),
        )

        conn.execute(
            """
            INSERT INTO conversions (
                workspace_id, source, sub_id, post_id, video_id, offer_id,
                clicks, orders, revenue, commission, period_start, period_end
            )
            VALUES
                (?, 'shopee', ?, ?, ?, ?, 80, 5, 2500000, 250000, '2026-11-24', '2026-11-26'),
                (?, 'shopee', ?, ?, ?, ?, 40, 3, 1500000, 150000, '2026-11-24', '2026-11-26')
            """,
            (
                ws_id,
                f"vc{ws_id}p{p_fb}",
                p_fb,
                v1,
                offer["id"],
                ws_id,
                f"vc{ws_id}p{p_tt}",
                p_tt,
                v1,
                offer["id"],
            ),
        )

    # Record 24h & 72h checkpoints on `p_fb` (latest = 72h: 6,000 views) and 24h on `p_tt` (2,000 views) -> total 8,000 views
    record_post_metric(
        paths.db_file,
        post_id=p_fb,
        checkpoint="24h",
        metrics={"views": 1500, "likes": 80, "comments": 5, "shares": 2},
        fetched_at_iso="2026-11-25T10:05:00Z",
    )
    record_post_metric(
        paths.db_file,
        post_id=p_fb,
        checkpoint="72h",
        metrics={"views": 6000, "likes": 310, "comments": 20, "shares": 15},
        fetched_at_iso="2026-11-27T10:05:00Z",
    )
    record_post_metric(
        paths.db_file,
        post_id=p_tt,
        checkpoint="24h",
        metrics={"views": 2000, "likes": 120, "comments": 8, "shares": 6},
        fetched_at_iso="2026-11-25T10:06:00Z",
    )

    rows = campaign_results(paths.db_file, camp["id"])
    by_vid = {r["video_id"]: r for r in rows}

    r_v1 = by_vid[v1]
    assert r_v1["title"] == "Review Chảo Gang 5 Năm"
    assert r_v1["kind"] == "promo"
    assert r_v1["posts"] == 2
    assert r_v1["views"] == 8000  # 6000 (72h latest, NOT 1500+6000!) + 2000
    assert r_v1["clicks"] == 120
    assert r_v1["orders"] == 8
    assert r_v1["revenue"] == pytest.approx(4000000.0)
    assert r_v1["commission"] == pytest.approx(400000.0)
    assert r_v1["commission_per_1k_views"] == pytest.approx(50000.0)  # 400000 * 1000 / 8000

    r_v2 = by_vid[v2]
    assert r_v2["posts"] == 0
    assert r_v2["views"] == 0
    assert r_v2["commission_per_1k_views"] is None

    with TestClient(app) as client:
        api_res = client.get(f"/api/v1/campaigns/{camp['id']}/results")
        assert api_res.status_code == 200
        assert len(api_res.json()["results"]) == 2


def test_overlapping_periods_rejected_unless_replace_overlapping_or_different_source(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_overlap", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Kiểm Chồng Kỳ", niche="Gia dụng")

    week_csv = b"Sub ID,Orders,Commission\nvc2p1,2,40000\nvc2p2,1,20000\n"
    month_csv = b"Sub ID,Orders,Commission\nvc2p1,9,180000\n"
    mapping = {"sub_id": "Sub ID", "orders": "Orders", "commission": "Commission"}

    # 1. Import week `2026-11-01 -> 2026-11-07` (`shopee_don`) -> 2 rows
    res_week = import_conversions_csv(
        paths,
        ws_id,
        week_csv,
        source="shopee_don",
        mapping=mapping,
        period_start="2026-11-01",
        period_end="2026-11-07",
    )
    assert res_week["imported"] == 2
    assert res_week["replaced"] == 0

    # 2. Import overlapping month `2026-11-01 -> 2026-11-30` with same `source` and `replace_overlapping=False` -> rejected, DB untouched!
    with pytest.raises(ConversionPeriodOverlapError, match="2026-11-01 → 2026-11-07"):
        import_conversions_csv(
            paths,
            ws_id,
            month_csv,
            source="shopee_don",
            mapping=mapping,
            period_start="2026-11-01",
            period_end="2026-11-30",
        )
    rows_still = query_all(
        paths.db_file,
        "SELECT sub_id, orders, commission, period_start, period_end FROM conversions WHERE workspace_id = ? AND source = 'shopee_don' ORDER BY sub_id",
        (ws_id,),
    )
    assert len(rows_still) == 2
    assert int(rows_still[0]["orders"]) == 2

    # 3. Different `source` (`shopee_click`) on overlapping period `2026-11-01 -> 2026-11-30` -> allowed!
    click_csv = b"Sub ID,Clicks\nvc2p1,120\n"
    res_diff_src = import_conversions_csv(
        paths,
        ws_id,
        click_csv,
        source="shopee_click",
        mapping={"sub_id": "Sub ID", "clicks": "Clicks"},
        period_start="2026-11-01",
        period_end="2026-11-30",
    )
    assert res_diff_src["imported"] == 1
    assert res_diff_src["replaced"] == 0

    # 4. Retry month `2026-11-01 -> 2026-11-30` on `shopee_don` with `replace_overlapping=True` -> deletes the 2 week rows (`replaced == 2`) and saves month row!
    res_replaced = import_conversions_csv(
        paths,
        ws_id,
        month_csv,
        source="shopee_don",
        mapping=mapping,
        period_start="2026-11-01",
        period_end="2026-11-30",
        replace_overlapping=True,
    )
    assert res_replaced["imported"] == 1
    assert res_replaced["replaced"] == 2

    after_rows = query_all(
        paths.db_file,
        "SELECT sub_id, orders, commission, period_start, period_end FROM conversions WHERE workspace_id = ? AND source = 'shopee_don'",
        (ws_id,),
    )
    assert len(after_rows) == 1
    assert after_rows[0]["period_start"] == "2026-11-01"
    assert after_rows[0]["period_end"] == "2026-11-30"
    assert int(after_rows[0]["orders"]) == 9
    assert float(after_rows[0]["commission"]) == pytest.approx(180000.0)

    # 5. Daily file (dates `03`, `04`) then fixed period `01 -> 07` on same `source` -> rejected via API with 409, then accepted with `replace_overlapping=true` -> 200!
    daily_csv = b"Date,Sub ID,Orders\n2026-11-03,vc2p1,1\n2026-11-04,vc2p2,2\n"
    with TestClient(app) as client:
        imp_daily = client.post(
            "/api/v1/conversions/import",
            files={"file": ("daily.csv", daily_csv, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "lazada_report",
                "mapping": json.dumps({"sub_id": "Sub ID", "date": "Date", "orders": "Orders"}),
            },
        )
        assert imp_daily.status_code == 200
        assert imp_daily.json()["imported"] == 2

        conflict_res = client.post(
            "/api/v1/conversions/import",
            files={"file": ("week.csv", week_csv, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "lazada_report",
                "mapping": json.dumps(mapping),
                "period_start": "2026-11-01",
                "period_end": "2026-11-07",
            },
        )
        assert conflict_res.status_code == 409
        assert "Thay thế kỳ cũ" in conflict_res.json()["detail"]

        ok_replace_res = client.post(
            "/api/v1/conversions/import",
            files={"file": ("week.csv", week_csv, "text/csv")},
            data={
                "workspace_id": str(ws_id),
                "source": "lazada_report",
                "mapping": json.dumps(mapping),
                "period_start": "2026-11-01",
                "period_end": "2026-11-07",
                "replace_overlapping": "true",
            },
        )
        assert ok_replace_res.status_code == 200
        assert ok_replace_res.json()["replaced"] == 2


def test_import_conversions_csv_invalid_number_reports_line_and_column_without_writing(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_bad_num", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Lỗi Số CSV", niche="Phụ kiện")

    bad_csv = "Mã Sub,Hoa hồng thực nhận\nvc2p1,25000\nvc2p2,abc\n".encode("utf-8")
    with pytest.raises(ValueError) as exc_info:
        import_conversions_csv(
            paths,
            ws_id,
            bad_csv,
            source="shopee_don",
            mapping={"sub_id": "Mã Sub", "commission": "Hoa hồng thực nhận"},
            period_start="2026-11-01",
            period_end="2026-11-07",
        )

    msg = str(exc_info.value)
    assert "Dòng 3" in msg
    assert "Hoa hồng thực nhận" in msg

    cnt = query_one(
        paths.db_file,
        "SELECT COUNT(*) AS c FROM conversions WHERE workspace_id = ?",
        (ws_id,),
    )
    assert cnt is not None and int(cnt["c"]) == 0

