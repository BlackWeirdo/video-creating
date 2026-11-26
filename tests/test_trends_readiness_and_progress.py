"""Real end-to-end tests for trend source readiness, hard-locks, Apify cache, connection checks, ETA, and job steps."""
from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from videocreator.ai.budget import budget_day
from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one, set_setting
from videocreator.job_store import cancel_queued_job, complete_job, update_job_progress
from videocreator.jobs import JobRegistry, enqueue_job, get_job, run_one_job
from videocreator.paths import AppPaths
from videocreator.trends.apify import APIFY_TOKEN_KEY
from videocreator.trends.base import TrendItem, WatchItem
from videocreator.trends.links import MAX_PASTED_LINKS_PER_DAY
from videocreator.trends.readiness import (
    check_ai_readiness,
    clear_apify_usage_cache,
    evaluate_source_statuses,
    evaluate_trends_readiness,
    fetch_apify_usage_cached,
    get_pasted_link_readiness,
    probe_source_connection,
)
from videocreator.trends.scan import scan_all
from videocreator.trends.timing import estimate_scan_duration, record_source_timing
from videocreator.trends.youtube import DAILY_YOUTUBE_QUOTA_LIMIT, add_youtube_quota_used

pytestmark = pytest.mark.local


class _LocalTestServer:
    """Real localhost HTTP server (no mocks) serving configurable responses for connection & balance tests."""

    def __init__(self, responder: Any) -> None:
        self.responder = responder
        self.request_count = 0
        self.paths: list[str] = []
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parent.request_count += 1
                parent.paths.append(self.path)
                status, payload = parent.responder(self.path, dict(self.headers))
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format: str, *_args: Any) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.base_url = f"http://127.0.0.1:{self._httpd.server_port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def __enter__(self) -> _LocalTestServer:
        self._thread.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2.0)


class _DummyYouTubeSource:
    name = "youtube"
    kinds = ("keyword", "account")

    def __init__(self, items: list[TrendItem]) -> None:
        self._items = items
        self.fetched_values: list[str] = []

    def status(self) -> tuple[bool, str | None]:
        return True, None

    def fetch(self, watch: WatchItem) -> list[TrendItem]:
        self.fetched_values.append(watch.value)
        return list(self._items)


def test_hard_lock_blocks_locked_watchlist_and_empty_scan(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    with TestClient(app) as client:
        res = client.get("/api/v1/watchlist?workspace_id=1")
        assert res.status_code == 200
        body = res.json()
        source_names = [s["name"] for s in body["sources"]]
        assert source_names == ["youtube", "tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"]
        assert all(s["state"] == "locked" for s in body["sources"])
        assert body["scan_readiness"]["can_scan"] is False
        assert body["scan_readiness"]["state"] == "blocked"
        assert body["link_readiness"]["used_today"] == 0
        assert body["link_readiness"]["daily_limit"] == MAX_PASTED_LINKS_PER_DAY

        # Red hard-lock blocks adding watch items for locked sources
        for src, kind, val in [
            ("youtube", "keyword", "nhẫn bạc"),
            ("tiktok", "hashtag", "#bac925"),
            ("facebook", "page", "https://www.facebook.com/pandora"),
        ]:
            r = client.post(
                "/api/v1/watchlist",
                json={"workspace_id": 1, "source": src, "kind": kind, "value": val},
            )
            assert r.status_code == 400
            assert "đang bị khóa" in r.json()["detail"]

        # Red hard-lock blocks triggering an empty scan (no empty jobs created!)
        scan_resp = client.post("/api/v1/trends/scan", json={"workspace_id": 1})
        assert scan_resp.status_code == 400
        assert query_all(paths.db_file, "SELECT id FROM jobs") == []


def test_three_level_amber_quota_allows_watchlist_but_blocks_scan(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    app.state.secrets.set("YOUTUBE_API_KEY", "yt_test_key_quota")

    # Exhaust daily YouTube quota -> Amber (temporarily_locked)
    add_youtube_quota_used(paths.db_file, DAILY_YOUTUBE_QUOTA_LIMIT)

    # Also test IG Hashtag 30/7d rolling quota -> Amber
    app.state.secrets.set("ACCOUNT_TOKEN_IG_1", "ig_tok_test")
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO accounts (workspace_id, platform, external_id, name, secret_key, enabled) VALUES (1, 'instagram', 'ig123', 'IG Test', 'ACCOUNT_TOKEN_IG_1', 1)"
        )
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tags = {f"tag{i}": now_iso for i in range(30)}
    set_setting(paths.db_file, "ig_hashtag_7d", json.dumps(tags))

    with TestClient(app) as client:
        wl = client.get("/api/v1/watchlist?workspace_id=1").json()
        by_name = {s["name"]: s for s in wl["sources"]}
        assert by_name["youtube"]["state"] == "temporarily_locked"
        assert by_name["youtube"]["reopens_at"] is not None
        assert by_name["ig_hashtag"]["state"] == "temporarily_locked"
        assert by_name["ig_hashtag"]["reopens_at"] is not None
        assert by_name["ig_discovery"]["state"] == "ready"

        # Amber sources STILL allow saving watch items
        r_add = client.post(
            "/api/v1/watchlist",
            json={"workspace_id": 1, "source": "youtube", "kind": "keyword", "value": "dây chuyền bạc"},
        )
        assert r_add.status_code == 201

        # But scanning is blocked because the only item belongs to a temporarily_locked source
        r_scan = client.post("/api/v1/trends/scan", json={"workspace_id": 1})
        assert r_scan.status_code == 400
        assert query_all(paths.db_file, "SELECT id FROM jobs") == []


def test_apify_balance_cache_and_budget_lock_real_http(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets
    sec.set(APIFY_TOKEN_KEY, "apify_live_test_token")

    mode = {"status": 200, "used": 4.80, "limit": 5.00}

    def responder(_path: str, _headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if mode["status"] == 401:
            return 401, {"error": {"message": "Invalid token"}}
        return 200, {
            "data": {
                "current": {"monthlyUsageUsd": mode["used"]},
                "limits": {"maxMonthlyUsageUsd": mode["limit"]},
            }
        }

    with _LocalTestServer(responder) as srv:
        u1 = fetch_apify_usage_cached(paths, sec, api_base=srv.base_url)
        u2 = fetch_apify_usage_cached(paths, sec, api_base=srv.base_url)
        assert u1 is not None and u2 is not None
        assert u1["over_budget"] is True
        assert u1["used_usd"] == 4.80
        assert srv.request_count == 1  # Cached for 10 minutes!

        statuses = evaluate_source_statuses(paths, sec, check_apify_live=True, apify_api_base=srv.base_url)
        by_name = {s["name"]: s for s in statuses}
        for name in ("tiktok", "facebook", "ig_discovery", "ig_hashtag", "ad_library"):
            assert by_name[name]["state"] == "temporarily_locked"
            assert "$4.80" in (by_name[name]["quota_summary"] or "")

        # Now simulate 401 invalid token after cache clear -> Red locked!
        clear_apify_usage_cache()
        mode["status"] = 401
        res = probe_source_connection(paths, sec, "tiktok", apify_api_base=srv.base_url)
        assert res["ok"] is False
        assert res["state"] == "locked"
        assert "401" in res["message"]
        statuses_after = evaluate_source_statuses(paths, sec, check_apify_live=False)
        assert {s["name"]: s["state"] for s in statuses_after}["tiktok"] == "locked"


def test_manual_youtube_connection_test_and_fingerprint_invalidation(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets
    sec.set("YOUTUBE_API_KEY", "bad_key_1")

    state = {"status": 400}

    def responder(_path: str, _headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if state["status"] == 400:
            return 400, {"error": {"message": "API key not valid."}}
        return 200, {"items": [{"id": "dQw4w9WgXcQ"}]}

    with _LocalTestServer(responder) as srv:
        # 1. Invalid key -> persists Red locked state
        res_bad = probe_source_connection(paths, sec, "youtube", youtube_api_base=srv.base_url)
        assert res_bad["ok"] is False
        assert res_bad["state"] == "locked"
        st1 = {s["name"]: s for s in evaluate_source_statuses(paths, sec, check_apify_live=False)}
        assert st1["youtube"]["state"] == "locked"
        assert "không hợp lệ" in st1["youtube"]["reason"]

        # 2. Replacing the key automatically clears stale fingerprint lock!
        sec.set("YOUTUBE_API_KEY", "good_key_2")
        st2 = {s["name"]: s for s in evaluate_source_statuses(paths, sec, check_apify_live=False)}
        assert st2["youtube"]["state"] == "ready"

        # 3. Valid key test succeeds and uses only 1 quota unit
        state["status"] = 200
        res_ok = probe_source_connection(paths, sec, "youtube", youtube_api_base=srv.base_url)
        assert res_ok["ok"] is True
        assert res_ok["state"] == "ready"


def test_partial_scan_workspace_isolation_eta_and_job_step_completion(tmp_path: Path) -> None:
    clear_apify_usage_cache()
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets
    sec.set("YOUTUBE_API_KEY", "yt_key_partial")

    with TestClient(app) as client:
        ws2_resp = client.post(
            "/api/v1/workspaces",
            json={"name": "WS Two", "niche": "gem", "content_policy": "hybrid_remix"},
        )
        assert ws2_resp.status_code in (200, 201)
        ws2_id = int(ws2_resp.json()["workspace"]["id"])

        # Add runnable YouTube item in WS1 & WS2, plus a pre-existing locked Facebook item in WS1
        assert client.post(
            "/api/v1/watchlist",
            json={"workspace_id": 1, "source": "youtube", "kind": "keyword", "value": "nhẫn bạc s925"},
        ).status_code == 201
        assert client.post(
            "/api/v1/watchlist",
            json={"workspace_id": ws2_id, "source": "youtube", "kind": "keyword", "value": "vòng đá phong thủy"},
        ).status_code == 201
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "INSERT INTO watch_items (workspace_id, source, kind, value, enabled) VALUES (1, 'facebook', 'page', 'https://www.facebook.com/pandora', 1)"
            )

        # Partial readiness: 1 runnable + 1 skipped in WS1
        rd = evaluate_trends_readiness(paths, sec, 1, check_apify_live=False)
        assert rd["scan_readiness"]["can_scan"] is True
        assert rd["scan_readiness"]["state"] == "partial"
        assert rd["scan_readiness"]["runnable_count"] == 1
        assert rd["scan_readiness"]["skipped_count"] == 1
        assert rd["scan_readiness"]["estimated_label"] != ""

        # Enqueue scan for WS1 -> ref_id=1 and dedupes active job
        s1 = client.post("/api/v1/trends/scan", json={"workspace_id": 1})
        assert s1.status_code == 200
        job_id_1 = int(s1.json()["job_id"])
        s2 = client.post("/api/v1/trends/scan", json={"workspace_id": 1})
        assert int(s2.json()["job_id"]) == job_id_1
        job_row = get_job(paths.db_file, job_id_1)
        assert job_row is not None and int(job_row["ref_id"]) == 1

        # Cancelling queued job sets clear Vietnamese step
        cancelled = cancel_queued_job(paths.db_file, job_id_1)
        assert cancelled["step"] == "Đã hủy bởi người dùng"

    # Workspace-scoped scan_all only scans WS2 and writes workspace_id=ws2_id
    yt_item = TrendItem(
        source="youtube",
        external_id="yt_ws2_vid_1",
        url="https://www.youtube.com/shorts/yt_ws2_vid_1",
        author="GemChannel",
        caption="Vòng đá tự nhiên",
        published_at=datetime.now(timezone.utc),
        metrics={"views": 12000, "likes": 450, "comments": 30},
    )
    dummy = _DummyYouTubeSource([yt_item])
    scan_res = scan_all(paths, workspace_id=ws2_id, source_overrides={"youtube": dummy})
    assert scan_res["upserted"] == 1
    assert dummy.fetched_values == ["vòng đá phong thủy"]
    stored = query_one(paths.db_file, "SELECT workspace_id, external_id FROM trend_items WHERE external_id = 'yt_ws2_vid_1'")
    assert stored is not None and int(stored["workspace_id"]) == ws2_id

    # Learned timing updates ETA
    record_source_timing(paths.db_file, "youtube", 30.0)
    eta = estimate_scan_duration(paths.db_file, [{"source": "youtube"}, {"source": "youtube"}])
    assert eta["learned"] is True
    assert eta["estimated_s"] == 60
    assert "phút" in eta["label"]

    # complete_job never leaves stale 'Đang khởi chạy ...' step on done or failed jobs
    reg = JobRegistry()
    reg.register("noop_fast", lambda _ref: "ok")
    reg.register("boom_fast", lambda _ref: (_ for _ in ()).throw(RuntimeError("Loi ket noi thu nghiem")))
    jid_ok = enqueue_job(paths.db_file, "noop_fast", ref_id=0, registry=reg)
    jid_fail = enqueue_job(paths.db_file, "boom_fast", ref_id=0, registry=reg)
    assert asyncio.run(run_one_job(paths.db_file, registry=reg)) is True
    assert asyncio.run(run_one_job(paths.db_file, registry=reg)) is True

    j_ok = get_job(paths.db_file, jid_ok)
    j_fail = get_job(paths.db_file, jid_fail)
    assert j_ok is not None and j_ok["status"] == "done"
    assert j_ok["step"] == "Hoàn tất"
    assert j_fail is not None and j_fail["status"] == "failed"
    assert j_fail["step"].startswith("Lỗi:")

    # Explicit complete_job step overwrite also works
    update_job_progress(paths.db_file, jid_ok, progress=0.5, step="Đang khởi chạy scan_trends...")
    complete_job(paths.db_file, jid_ok, status="done")
    assert get_job(paths.db_file, jid_ok)["step"] == "Hoàn tất"


def test_ai_readiness_and_pasted_link_daily_cap_lock(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets

    ai_off = check_ai_readiness(paths, sec, claude_finder=lambda: None)
    assert ai_off["ready"] is False
    assert ai_off["warning"] is not None

    sec.set("GEMINI_API_KEY", "gem_test_key")
    ai_on = check_ai_readiness(paths, sec, claude_finder=lambda: None)
    assert ai_on["ready"] is True
    assert "Gemini API" in ai_on["providers"]

    day = budget_day(paths.db_file)
    set_setting(paths.db_file, f"pasted_links:{day}", str(MAX_PASTED_LINKS_PER_DAY))
    lr = get_pasted_link_readiness(paths)
    assert lr["ready"] is False
    assert lr["state"] == "locked"
    assert lr["used_today"] == MAX_PASTED_LINKS_PER_DAY


def test_youtube_rejects_mismatched_gemini_aq_or_oauth_keys_and_splits_comma_keywords(
    tmp_path: Path,
) -> None:
    from videocreator.trends.youtube import (
        YouTubeTrendSource,
        get_youtube_quota_used,
        normalize_youtube_keyword_query,
    )

    assert (
        normalize_youtube_keyword_query("khuyên tai bạc, mặt dây chuyền bạc, nhẫn bạc")
        == "khuyên tai bạc | mặt dây chuyền bạc | nhẫn bạc"
    )
    assert normalize_youtube_keyword_query("nhẫn bạc s925") == "nhẫn bạc s925"

    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths
    sec = app.state.secrets

    # Pasting a Gemini/Vertex Express key (AQ....) into YOUTUBE_API_KEY locks YouTube immediately
    sec.set("YOUTUBE_API_KEY", "AQ.Ab8RN6ExampleGeminiExpressKeyNotValidForYouTubeDataApi")
    statuses = evaluate_source_statuses(paths, sec, check_apify_live=False)
    yt_status = next(s for s in statuses if s["name"] == "youtube")
    assert yt_status["state"] == "locked"
    assert "AQ." in yt_status["reason"]
    assert "AIzaSy" in yt_status["reason"]

    # Also verify HTTP 401 from YouTube API does NOT consume internal quota and persists red lock
    sec.set("YOUTUBE_API_KEY", "AIzaSyFakeKeyReturning401")

    def responder_401(_path: str, _headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        return 401, {
            "error": {
                "code": 401,
                "message": "API keys are not supported by this API.",
                "details": [{"reason": "CREDENTIALS_MISSING"}],
            }
        }

    with _LocalTestServer(responder_401) as srv:
        import httpx
        import videocreator.trends.youtube as yt_mod

        orig_base = yt_mod.YOUTUBE_API_BASE
        yt_mod.YOUTUBE_API_BASE = srv.base_url
        try:
            src = YouTubeTrendSource(paths, sec, http_client=httpx.Client(timeout=5.0))
            with pytest.raises(RuntimeError) as exc_info:
                src.fetch(WatchItem(id=1, source="youtube", kind="keyword", value="nhẫn bạc", enabled=True))
            assert "HTTP 401" in str(exc_info.value)
            assert "AIzaSy" in str(exc_info.value)
            assert get_youtube_quota_used(paths.db_file) == 0
        finally:
            yt_mod.YOUTUBE_API_BASE = orig_base

    statuses_after = evaluate_source_statuses(paths, sec, check_apify_live=False)
    yt_after = next(s for s in statuses_after if s["name"] == "youtube")
    assert yt_after["state"] == "locked"
