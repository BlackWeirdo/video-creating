"""Real local HTTP server + SQLite + in-process poster tests for WP-2.2 pre-publish offer checks (no mocks)."""
from __future__ import annotations

import json
import shutil
import socket
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one
from videocreator.offers import create_offer, get_offer
from videocreator.posting.accounts import upsert_account
from videocreator.posting.base import PostResult
from videocreator.posting.publish import publish_due_posts
from videocreator.posting.service import schedule_approved_video
from videocreator.tracking.precheck import check_offer_before_publish
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
SAMPLE_HTML_TEXT = (SAMPLES_DIR / "offer_page_jsonld.html").read_text(encoding="utf-8")
CLIP_PORTRAIT = SAMPLES_DIR / "clip1_6s.mp4"


class InProcessPoster:
    def __init__(self, platform: str = "facebook") -> None:
        self.platform = platform
        self.published: list[tuple[int, str]] = []

    def publish(
        self,
        account: dict[str, Any],
        video_url: str,
        video_path: Path,
        caption: str,
        post: dict[str, Any],
    ) -> PostResult:
        self.published.append((int(post["id"]), caption))
        return PostResult(
            status="posted",
            external_post_id=f"{self.platform}_{post['id']}",
            permalink=f"https://example.com/{self.platform}/{post['id']}",
        )


def _start_configurable_offer_server() -> tuple[ThreadingHTTPServer, int, dict[str, Any]]:
    state: dict[str, Any] = {
        "status_code": 200,
        "body": SAMPLE_HTML_TEXT,
        "requests": [],
    }

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            state["requests"].append(self.path)
            code = int(state["status_code"])
            payload = str(state["body"]).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port, state


def _seed_scheduled_promo_post(
    paths,
    *,
    ws_id: int,
    acc_id: int,
    offer_id: int,
    scheduled_iso: str,
    tag: str,
) -> int:
    rel = f"output/precheck_{tag}.mp4"
    dest = paths.media_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copy2(CLIP_PORTRAIT, dest)

    with get_conn(paths.db_file) as conn:
        sid = int(
            conn.execute(
                "INSERT INTO suggestions (workspace_id, text, status, content_kind, offer_id) VALUES (?, ?, 'accepted', 'promo', ?)",
                (ws_id, f"Promo {tag}", offer_id),
            ).lastrowid
            or 0
        )
        vid = int(
            conn.execute(
                "INSERT INTO videos (workspace_id, suggestion_id, status, output_path, captions_json) VALUES (?, ?, 'approved', ?, ?)",
                (
                    ws_id,
                    sid,
                    rel,
                    json.dumps({"facebook": {"text": f"Bài {tag}", "hashtags": ["#deal"]}}, ensure_ascii=False),
                ),
            ).lastrowid
            or 0
        )
    pids = schedule_approved_video(
        paths.db_file,
        vid,
        account_ids=[acc_id],
        scheduled_at_iso=scheduled_iso,
    )
    assert len(pids) == 1
    return pids[0]


def test_precheck_price_drift_404_auto_pause_403_unverified_and_out_of_stock(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_precheck", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng")
    acc_fb = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_pre_1",
        name="FB Gia Dụng",
        access_token="tok_pre_1",
        workspace_id=ws_id,
    )

    base_dt = datetime(2026, 11, 27, 11, 0, 0, tzinfo=timezone.utc)
    sched_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    fb_poster = InProcessPoster("facebook")

    server, port, srv_state = _start_configurable_offer_server()
    try:
        checker = lambda p, oid: check_offer_before_publish(
            p, oid, allow_private_hosts=True, now_dt=base_dt
        )

        # 1. Price drift 20% (`offers.price = 240833` vs page `289000`, or `offers.price = 250000` vs page `300000`) -> post `failed`, offer stays `active`
        srv_state["status_code"] = 200
        srv_state["body"] = SAMPLE_HTML_TEXT.replace('"289000"', '"346800"')  # +20% vs 289000
        offer_drift = create_offer(
            paths.db_file,
            ws_id,
            name="Bình Elmich Lệch Giá",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/drift",
            price=289000,
            currency="VND",
        )
        pid_drift = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_drift["id"], scheduled_iso=sched_iso, tag="drift"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=checker,
            now_dt=base_dt + timedelta(seconds=5),
        )
        p_drift = query_one(paths.db_file, "SELECT status, error FROM posts WHERE id = ?", (pid_drift,))
        assert p_drift is not None
        assert p_drift["status"] == "failed"
        assert "Offer thay đổi: giá trang" in str(p_drift["error"] or "")
        assert get_offer(paths.db_file, offer_drift["id"])["status"] == "active"  # type: ignore[index]

        # 2. HTTP 404 -> post `failed`, offer auto-paused, `offer.auto_paused` recorded in `audit_log`
        srv_state["status_code"] = 404
        srv_state["body"] = "Not Found"
        offer_404 = create_offer(
            paths.db_file,
            ws_id,
            name="Bình Đã Gỡ 404",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/gone-404",
            price=289000,
        )
        pid_404 = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_404["id"], scheduled_iso=sched_iso, tag="404"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=checker,
            now_dt=base_dt + timedelta(seconds=10),
        )
        p_404 = query_one(paths.db_file, "SELECT status, error FROM posts WHERE id = ?", (pid_404,))
        assert p_404 is not None and p_404["status"] == "failed"
        assert get_offer(paths.db_file, offer_404["id"])["status"] == "paused"  # type: ignore[index]
        audits = query_all(
            paths.db_file,
            "SELECT * FROM audit_log WHERE action = 'offer.auto_paused' AND object_id = ?",
            (offer_404["id"],),
        )
        assert len(audits) == 1

        # 3. HTTP 403 -> `unverified`, post still `posted`!
        srv_state["status_code"] = 403
        srv_state["body"] = "Forbidden by anti-bot"
        offer_403 = create_offer(
            paths.db_file,
            ws_id,
            name="Bình Sàn Chặn Bot 403",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/bot-403",
            price=289000,
        )
        pid_403 = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_403["id"], scheduled_iso=sched_iso, tag="403"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=checker,
            now_dt=base_dt + timedelta(seconds=15),
        )
        p_403 = query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_403,))
        assert p_403 is not None and p_403["status"] == "posted"
        refreshed_403 = get_offer(paths.db_file, offer_403["id"])
        assert refreshed_403 is not None
        assert refreshed_403["check"]["status"] == "unverified"
        assert json.loads(refreshed_403["check_json"])["status"] == "unverified"

        # 4. JSON-LD `"availability": "https://schema.org/OutOfStock"` -> post `failed`, offer stays `active`
        srv_state["status_code"] = 200
        srv_state["body"] = SAMPLE_HTML_TEXT.replace(
            "https://schema.org/InStock",
            "https://schema.org/OutOfStock",
        )
        offer_oos = create_offer(
            paths.db_file,
            ws_id,
            name="Bình Hết Hàng Tạm Thời",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/oos",
            price=289000,
        )
        pid_oos = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_oos["id"], scheduled_iso=sched_iso, tag="oos"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=checker,
            now_dt=base_dt + timedelta(seconds=20),
        )
        p_oos = query_one(paths.db_file, "SELECT status, error FROM posts WHERE id = ?", (pid_oos,))
        assert p_oos is not None and p_oos["status"] == "failed"
        assert "Offer thay đổi:" in str(p_oos["error"] or "")
        assert get_offer(paths.db_file, offer_oos["id"])["status"] == "active"  # type: ignore[index]
    finally:
        server.shutdown()
        server.server_close()


def test_precheck_connection_refused_503_uncached_empty_source_url_and_6h_cache_invalidation(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_cache", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Cache", niche="Phụ kiện")
    acc_fb = upsert_account(
        paths,
        platform="facebook",
        external_id="fb_cache_1",
        name="FB Cache",
        access_token="tok_cache_1",
        workspace_id=ws_id,
    )

    base_dt = datetime(2026, 11, 27, 13, 0, 0, tzinfo=timezone.utc)
    sched_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    fb_poster = InProcessPoster("facebook")

    # 5a. Closed local port -> connection error -> `unverified` (post `posted`, `checked_at` stays NULL, offer unchanged)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    closed_port = int(sock.getsockname()[1])
    sock.close()

    offer_down = create_offer(
        paths.db_file,
        ws_id,
        name="Offer Server Tạm Tắt",
        kind="own",
        source_url=f"http://127.0.0.1:{closed_port}/item",
        price=289000,
    )
    down_results: list[dict[str, Any]] = []

    def _recording_down_checker(p, oid: int) -> dict[str, Any]:
        res = check_offer_before_publish(p, oid, allow_private_hosts=True, now_dt=base_dt)
        down_results.append(res)
        return res

    pid_down = _seed_scheduled_promo_post(
        paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_down["id"], scheduled_iso=sched_iso, tag="down"
    )
    publish_due_posts(
        paths,
        poster_overrides={"facebook": fb_poster},
        offer_checker=_recording_down_checker,
        now_dt=base_dt + timedelta(seconds=5),
    )
    assert len(down_results) == 1
    assert down_results[0]["status"] == "unverified"
    p_down = query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_down,))
    assert p_down is not None and p_down["status"] == "posted"
    down_after = get_offer(paths.db_file, offer_down["id"])
    assert down_after is not None
    assert down_after["status"] == "active"
    assert down_after["checked_at"] is None

    server, port, srv_state = _start_configurable_offer_server()
    try:
        # 5b. HTTP 503 -> `unverified`, post `posted`, NOT cached so a second post triggers a second HTTP request!
        srv_state["requests"].clear()
        srv_state["status_code"] = 503
        srv_state["body"] = "Service Unavailable"
        offer_503 = create_offer(
            paths.db_file,
            ws_id,
            name="Offer 503 Tạm Quá Tải",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/temp-503",
            price=289000,
        )
        res_503_list: list[dict[str, Any]] = []

        def _checker_503(p, oid: int) -> dict[str, Any]:
            r = check_offer_before_publish(
                p, oid, allow_private_hosts=True, now_dt=base_dt + timedelta(seconds=30)
            )
            res_503_list.append(r)
            return r

        pid_503_1 = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_503["id"], scheduled_iso=sched_iso, tag="503_1"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=_checker_503,
            now_dt=base_dt + timedelta(seconds=30),
        )
        assert len(srv_state["requests"]) == 1
        assert res_503_list[-1]["status"] == "unverified"
        assert query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_503_1,))["status"] == "posted"  # type: ignore[index]
        assert get_offer(paths.db_file, offer_503["id"])["checked_at"] is None  # type: ignore[index]

        pid_503_2 = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_503["id"], scheduled_iso=sched_iso, tag="503_2"
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=_checker_503,
            now_dt=base_dt + timedelta(seconds=45),
        )
        assert len(srv_state["requests"]) == 2
        assert query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_503_2,))["status"] == "posted"  # type: ignore[index]
        # 6. Affiliate offer with empty `source_url` (and `affiliate_url` pointing to local server):
        #    MUST NEVER fetch `affiliate_url` -> 0 server requests, post `posted`, `unverified`!
        srv_state["requests"].clear()
        offer_aff_no_src = create_offer(
            paths.db_file,
            ws_id,
            name="Affiliate Không Có Source URL",
            kind="affiliate",
            source_url="",
            affiliate_url=f"http://127.0.0.1:{port}/aff-click-trap?sub={{sub_id}}",
            network="shopee",
        )
        pid_aff = _seed_scheduled_promo_post(
            paths,
            ws_id=ws_id,
            acc_id=acc_fb,
            offer_id=offer_aff_no_src["id"],
            scheduled_iso=sched_iso,
            tag="aff_no_src",
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=lambda p, oid: check_offer_before_publish(
                p, oid, allow_private_hosts=True, now_dt=base_dt + timedelta(minutes=1)
            ),
            now_dt=base_dt + timedelta(minutes=1),
        )
        assert srv_state["requests"] == []
        p_aff = query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_aff,))
        assert p_aff is not None and p_aff["status"] == "posted"
        aff_after = get_offer(paths.db_file, offer_aff_no_src["id"])
        assert aff_after is not None and aff_after["check"]["status"] == "unverified"

        # 7. Cache 6h + PATCH invalidation:
        #    Two posts for the same offer within 6 hours -> 1 HTTP request; PATCH offer -> clears cache -> 2nd HTTP request!
        srv_state["requests"].clear()
        srv_state["status_code"] = 200
        srv_state["body"] = SAMPLE_HTML_TEXT

        offer_cached = create_offer(
            paths.db_file,
            ws_id,
            name="Bình Elmich Có Cache 6 Giờ",
            kind="own",
            source_url=f"http://127.0.0.1:{port}/cached-product",
            price=289000,
            currency="VND",
        )
        pid_c1 = _seed_scheduled_promo_post(
            paths, ws_id=ws_id, acc_id=acc_fb, offer_id=offer_cached["id"], scheduled_iso=sched_iso, tag="c1"
        )
        t_c1 = base_dt + timedelta(minutes=10)
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=lambda p, oid: check_offer_before_publish(
                p, oid, allow_private_hosts=True, now_dt=t_c1
            ),
            now_dt=t_c1,
        )
        assert len(srv_state["requests"]) == 1
        assert query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_c1,))["status"] == "posted"  # type: ignore[index]

        # Second post 2 hours later (< 6h) -> served from cache, still 1 HTTP request!
        t_c2 = t_c1 + timedelta(hours=2)
        pid_c2 = _seed_scheduled_promo_post(
            paths,
            ws_id=ws_id,
            acc_id=acc_fb,
            offer_id=offer_cached["id"],
            scheduled_iso=t_c2.strftime("%Y-%m-%dT%H:%M:%SZ"),
            tag="c2",
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=lambda p, oid: check_offer_before_publish(
                p, oid, allow_private_hosts=True, now_dt=t_c2
            ),
            now_dt=t_c2,
        )
        assert len(srv_state["requests"]) == 1
        assert query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_c2,))["status"] == "posted"  # type: ignore[index]

        # PATCH offer via API clears `checked_at` and `check_json` -> next post triggers 2nd HTTP request!
        with TestClient(app) as client:
            patch_res = client.patch(
                f"/api/v1/offers/{offer_cached['id']}",
                json={"name": "Bình Elmich Đã Sửa Tên"},
            )
            assert patch_res.status_code == 200
            assert patch_res.json()["offer"]["checked_at"] is None
            assert patch_res.json()["offer"]["check"] == {}

        t_c3 = t_c2 + timedelta(minutes=5)
        pid_c3 = _seed_scheduled_promo_post(
            paths,
            ws_id=ws_id,
            acc_id=acc_fb,
            offer_id=offer_cached["id"],
            scheduled_iso=t_c3.strftime("%Y-%m-%dT%H:%M:%SZ"),
            tag="c3",
        )
        publish_due_posts(
            paths,
            poster_overrides={"facebook": fb_poster},
            offer_checker=lambda p, oid: check_offer_before_publish(
                p, oid, allow_private_hosts=True, now_dt=t_c3
            ),
            now_dt=t_c3,
        )
        assert len(srv_state["requests"]) == 2
        assert query_one(paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_c3,))["status"] == "posted"  # type: ignore[index]
    finally:
        server.shutdown()
        server.server_close()


def test_precheck_skipped_when_post_already_has_remote_container_id(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_container_skip", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Container Retry", niche="Mỹ phẩm")
    acc_ig = upsert_account(
        paths,
        platform="instagram",
        external_id="ig_acc_1",
        name="IG Shop",
        access_token="tok_ig_1",
        workspace_id=ws_id,
    )
    offer = create_offer(
        paths.db_file,
        ws_id,
        name="Kem Chống Nắng Phổ Rộng",
        kind="own",
        source_url="https://shop.example.com/kcn",
        price=320000,
    )

    base_dt = datetime(2026, 11, 27, 14, 0, 0, tzinfo=timezone.utc)
    sched_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Post #1 already uploaded its container to the platform (`remote_container_id` non-empty)
    pid_with_container = _seed_scheduled_promo_post(
        paths,
        ws_id=ws_id,
        acc_id=acc_ig,
        offer_id=offer["id"],
        scheduled_iso=sched_iso,
        tag="has_container",
    )
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE posts SET remote_container_id = 'ig_container_98765' WHERE id = ?",
            (pid_with_container,),
        )

    checker_calls = 0

    def _always_blocked_checker(_paths, _oid: int) -> dict[str, Any]:
        nonlocal checker_calls
        checker_calls += 1
        return {
            "status": "blocked",
            "reason": "giá trang 450.000 VND khác giá đã lưu 320.000 VND",
            "dead_link": False,
        }

    ig_poster = InProcessPoster("instagram")
    publish_due_posts(
        paths,
        poster_overrides={"instagram": ig_poster},
        r2_uploader=lambda _p: ("videos/ig.mp4", "https://cdn.example.com/videos/ig.mp4"),
        offer_checker=_always_blocked_checker,
        now_dt=base_dt + timedelta(seconds=10),
    )
    assert checker_calls == 0
    assert len(ig_poster.published) == 1
    p_ok = query_one(
        paths.db_file, "SELECT status FROM posts WHERE id = ?", (pid_with_container,)
    )
    assert p_ok is not None and p_ok["status"] == "posted"

    # Post #2 has NO `remote_container_id` -> same `offer_checker` is invoked and blocks the post!
    pid_fresh = _seed_scheduled_promo_post(
        paths,
        ws_id=ws_id,
        acc_id=acc_ig,
        offer_id=offer["id"],
        scheduled_iso=sched_iso,
        tag="fresh_no_container",
    )
    publish_due_posts(
        paths,
        poster_overrides={"instagram": ig_poster},
        r2_uploader=lambda _p: ("videos/ig2.mp4", "https://cdn.example.com/videos/ig2.mp4"),
        offer_checker=_always_blocked_checker,
        now_dt=base_dt + timedelta(seconds=20),
    )
    assert checker_calls == 1
    p_fail = query_one(paths.db_file, "SELECT status, error FROM posts WHERE id = ?", (pid_fresh,))
    assert p_fail is not None and p_fail["status"] == "failed"
    assert "Offer thay đổi:" in str(p_fail["error"] or "")
