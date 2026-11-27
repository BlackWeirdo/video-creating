"""Real (no-mock) regression tests verifying security hardening, bug fixes, and stability upgrades."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import zipfile
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.autopilot.crud import create_autopilot_rule
from videocreator.autopilot.runner import run_autopilot_tick
from videocreator.autopilot.sources import parse_rss_or_atom_items
from videocreator.config import load_settings
from videocreator.db import get_conn, migrate, query_all, query_one
from videocreator.job_store import (
    claim_next_queued_job,
    requeue_gracefully_stopped_jobs,
)
from videocreator.jobs import enqueue_job
from videocreator.maintenance import run_nightly_backup_and_cleanup
from videocreator.muse_gateway.store import (
    claim_muse_task_for_import,
    create_muse_task,
    update_muse_task,
)
from videocreator.paths import find_ffmpeg_binary, get_paths
from videocreator.pipeline.asr import transcribe_media_segments
from videocreator.pipeline.editor import create_editor_project, render_editor_project
from videocreator.pipeline.ffmpeg import no_window_creationflags
from videocreator.posting import youtube as yt_mod
from videocreator.posting.base import TransientPostError
from videocreator.safe_paths import UnsafePathError
from videocreator.secrets_store import SecretsStore
from videocreator.transfer import export_config_bundle, import_config_bundle
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

CLIP = Path(__file__).resolve().parent / "samples" / "clip1_6s.mp4"


def test_dns_rebinding_host_header_blocked_on_all_methods_and_routes(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, bind_host="127.0.0.1", start_worker=False)
    with TestClient(app) as client:
        assert client.get("/health", headers={"Host": "127.0.0.1:8765"}).status_code == 200
        assert client.get("/api/v1/health", headers={"Host": "localhost:8765"}).status_code == 200

        # DNS rebinding Host must be blocked on GET, /health, AND POST (even if Origin matches Host)
        assert client.get("/health", headers={"Host": "evil.attacker.example:8765"}).status_code == 403
        assert (
            client.get("/api/v1/settings", headers={"Host": "evil.attacker.example:8765"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/queue/pause",
                headers={
                    "Host": "evil.attacker.example:8765",
                    "Origin": "http://evil.attacker.example:8765",
                },
            ).status_code
            == 403
        )


def test_per_launch_api_token_enforced_on_loopback(tmp_path: Path) -> None:
    token = "vc-test-launch-token-9f8e7d6c"
    app = create_app(
        data_dir=tmp_path,
        bind_host="127.0.0.1",
        start_worker=False,
        api_token=token,
    )
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/settings").status_code == 401
        assert client.get("/api/v1/settings", headers={"X-VC-Token": "wrong"}).status_code == 401
        assert client.get("/api/v1/settings", headers={"X-VC-Token": token}).status_code == 200


def test_app_state_registers_scheduler_and_tg_service(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    assert app.state.scheduler is not None
    assert app.state.tg_service is not None


def test_settings_blocks_gateway_entry_mutation_validates_urls_and_filters_usage_days(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths
    with TestClient(app) as client:
        r_rce = client.put(
            "/api/v1/settings",
            json={"muse_gateway": {"sidecar": {"gateway_entry": "C:/evil/pwn.js"}}},
        )
        assert r_rce.status_code == 403

        r_http = client.put(
            "/api/v1/settings",
            json={"ai": {"claude_base_url": "http://remote.example.com/v1"}},
        )
        assert r_http.status_code == 400

        r_ok = client.put(
            "/api/v1/settings",
            json={"ai": {"claude_base_url": "https://api.anthropic.com"}},
        )
        assert r_ok.status_code == 200

        from videocreator.ai.budget import budget_day

        today = budget_day(paths.db_file)
        old_day = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=15)).strftime("%Y-%m-%d")
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "INSERT INTO ai_usage (day, provider, model, kind, route, cost_usd) VALUES (?, 'gemini', 'flash', 'text', 'api', 1.25)",
                (old_day,),
            )
            conn.execute(
                "INSERT INTO ai_usage (day, provider, model, kind, route, cost_usd) VALUES (?, 'gemini', 'flash', 'text', 'api', 0.50)",
                (today,),
            )

        r_usage = client.get("/api/v1/ai/usage", params={"days": 3})
        assert r_usage.status_code == 200
        days_returned = [row["day"] for row in r_usage.json()["entries"]]
        assert today in days_returned
        assert old_day not in days_returned


def test_oauth_callback_error_redirects_cleanly_with_secrets_present(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    secrets = SecretsStore(app.state.paths.secrets_file)
    secrets.set("GOOGLE_CLIENT_SECRET", "super-secret-oauth-value-12345")
    with TestClient(app) as client:
        resp = client.get(
            "/oauth/youtube/callback",
            params={"code": "fake-code", "state": "nonexistent-state"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        loc = resp.headers.get("location", "")
        assert loc.startswith("/accounts?err=")
        assert "super-secret-oauth-value-12345" not in loc


def test_vcx_export_encrypts_config_and_db_and_validates_before_overwrite(tmp_path: Path) -> None:
    src_paths = get_paths(tmp_path / "src_data")
    migrate(src_paths.db_file)
    SecretsStore(src_paths.secrets_file).set("GEMINI_API_KEY", "AIza-test-vcx-key-123456")

    bundle = tmp_path / "backup.vcx"
    with pytest.raises(ValueError, match="8"):
        export_config_bundle(src_paths, "short", bundle)

    export_config_bundle(src_paths, "StrongPass123!", bundle)
    with zipfile.ZipFile(bundle, "r") as zf:
        names = set(zf.namelist())
        assert "config.toml.enc" in names
        assert "app.db.enc" in names
        assert "config.toml" not in names
        assert "app.db" not in names
        enc_meta = json.loads(zf.read("secrets.enc.json").decode("utf-8"))
        assert enc_meta["kdf_params"]["n"] == 2**16

    # Malformed config.toml inside archive must fail BEFORE overwriting live config.toml
    dst_paths = get_paths(tmp_path / "dst_data")
    migrate(dst_paths.db_file)
    original_cfg = '[schedule]\ntimezone = "Asia/Ho_Chi_Minh"\n'
    dst_paths.config_file.write_text(original_cfg, encoding="utf-8")

    bad_bundle = tmp_path / "bad_cfg.vcx"
    with zipfile.ZipFile(bundle, "r") as zin, zipfile.ZipFile(bad_bundle, "w") as zout:
        for item in zin.infolist():
            if item.filename == "config.toml.enc":
                continue
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("config.toml", "not valid toml = = = [[[")

    with pytest.raises(ValueError, match="config.toml"):
        import_config_bundle(dst_paths, bad_bundle, "StrongPass123!")
    assert dst_paths.config_file.read_text(encoding="utf-8") == original_cfg

    # Untrusted gateway_entry in imported config.toml must be stripped on import
    poison_bundle = tmp_path / "poison_cfg.vcx"
    with zipfile.ZipFile(bundle, "r") as zin, zipfile.ZipFile(poison_bundle, "w") as zout:
        for item in zin.infolist():
            if item.filename == "config.toml.enc":
                continue
            zout.writestr(item, zin.read(item.filename))
        zout.writestr(
            "config.toml",
            '[muse_gateway.sidecar]\ngateway_entry = "C:/evil/pwn.js"\n',
        )

    import_config_bundle(dst_paths, poison_bundle, "StrongPass123!")
    loaded = load_settings(dst_paths.config_file)
    assert loaded.muse_gateway.sidecar.gateway_entry == ""


def test_autopilot_muse_video_queues_once_and_counts_toward_daily_cap(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    ws_id = create_workspace(
        paths.db_file,
        name="Full AI Channel",
        niche="ai",
        content_policy="full_ai",
        approval_mode="autopilot",
    )
    rss_file = tmp_path / "muse_feed.xml"
    rss_file.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>AI Feed</title>
<item><guid>item-muse-1</guid><title>Cận cảnh chế tác bạc thủ công</title>
<description>Ánh đèn vàng ấm trên bàn thợ kim hoàn</description></item>
</channel></rss>""",
        encoding="utf-8",
    )
    rule = create_autopilot_rule(
        paths,
        workspace_id=ws_id,
        name="Muse Auto Daily",
        source_mode="muse_video",
        feed_url=str(rss_file),
        daily_cap=1,
        enabled=True,
    )
    rule_id = int(rule["id"])

    res1 = run_autopilot_tick(paths, rule_id=rule_id, force=True)
    assert res1[0]["status"] == "queued"
    assert res1[0]["muse_task_id"] is not None

    tasks = query_all(paths.db_file, "SELECT * FROM muse_tasks WHERE workspace_id = ?", (ws_id,))
    assert len(tasks) == 1
    runs = query_all(paths.db_file, "SELECT * FROM autopilot_runs WHERE rule_id = ?", (rule_id,))
    assert len(runs) == 1 and runs[0]["status"] == "queued"

    # Tick 2 hits daily_cap_reached because queued runs count toward daily_cap
    res2 = run_autopilot_tick(paths, rule_id=rule_id, force=True)
    assert res2[0]["status"] == "daily_cap_reached"

    # Raising daily_cap still does not re-queue the exact same source_key
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE autopilot_rules SET daily_cap = 5 WHERE id = ?", (rule_id,))
    res3 = run_autopilot_tick(paths, rule_id=rule_id, force=True)
    assert res3[0]["status"] == "no_new_items"
    assert len(query_all(paths.db_file, "SELECT id FROM muse_tasks WHERE workspace_id = ?", (ws_id,))) == 1


def test_rss_source_blocks_file_uri_non_xml_local_and_metadata_ip(tmp_path: Path) -> None:
    secret_txt = tmp_path / "secret.txt"
    secret_txt.write_text("top secret", encoding="utf-8")

    with pytest.raises(ValueError, match="file://"):
        parse_rss_or_atom_items(f"file:///{secret_txt.as_posix()}")
    with pytest.raises(ValueError, match=r"\.xml"):
        parse_rss_or_atom_items(str(secret_txt))
    with pytest.raises(ValueError, match="bị chặn"):
        parse_rss_or_atom_items("http://169.254.169.254/latest/meta-data/")


def test_youtube_resumable_upload_saves_session_and_resumes_without_duplicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    secrets = SecretsStore(paths.secrets_file)
    secrets.set("YT_TOK", "ya29.test-access-token")
    video = paths.media_dir / "output" / "yt_resume.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CLIP, video)

    with get_conn(paths.db_file) as conn:
        conn.execute("INSERT INTO videos (id, status, plan_json) VALUES (1, 'scheduled', '{}')")
        conn.execute(
            "INSERT INTO accounts (id, platform, external_id, name, lang, secret_key, enabled) "
            "VALUES (1, 'youtube', 'UC_TEST', 'YT', 'vi', 'YT_TOK', 1)"
        )
        conn.execute(
            "INSERT INTO posts (id, video_id, account_id, status, scheduled_at) "
            "VALUES (1, 1, 1, 'publishing', '2026-11-15T10:00:00Z')"
        )

    state: dict[str, Any] = {"inits": 0, "puts": 0, "probes": 0, "stored_bytes": 0, "drop_first": True}

    class YTHandler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            state["inits"] += 1
            host = self.headers.get("Host")
            self.send_response(200)
            self.send_header("Location", f"http://{host}/upload/session_42")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/upload/session_42":
                self.send_error(404)
                return
            content_range = self.headers.get("Content-Range", "")
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            if content_range.startswith("bytes */"):
                state["probes"] += 1
                payload = json.dumps({"id": "yt_video_999"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            state["puts"] += 1
            state["stored_bytes"] = len(body)
            if state["drop_first"]:
                state["drop_first"] = False
                self.close_connection = True
                return
            payload = json.dumps({"id": "yt_video_999"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), YTHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        monkeypatch.setattr(
            yt_mod,
            "YOUTUBE_UPLOAD_INIT_URL",
            f"{base}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        )
        poster = yt_mod.YouTubePoster(paths, secrets)

        account = query_one(paths.db_file, "SELECT * FROM accounts WHERE id = 1")
        post = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
        assert account is not None and post is not None

        # Attempt 1: upload succeeds on server, reply drops -> TransientPostError, session URL saved
        with pytest.raises(TransientPostError):
            poster.publish(account, "", video, "Test Video #shorts", post)

        saved_post = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
        assert saved_post is not None
        assert str(saved_post["remote_container_id"]).endswith("/upload/session_42")
        assert state["stored_bytes"] == video.stat().st_size

        # Attempt 2: probes saved session URL with `bytes */N` and finishes without re-initiating!
        result = poster.publish(account, "", video, "Test Video #shorts", saved_post)
        assert result.status == "posted"
        assert result.external_post_id == "yt_video_999"
        assert state["inits"] == 1
        assert state["probes"] == 1
        assert state["puts"] == 1
    finally:
        server.shutdown()


def test_editor_rejects_path_traversal_and_marks_video_failed(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    proj = create_editor_project(
        paths,
        workspace_id=1,
        title="Traversal Test",
        tracks={
            "video_clips": [{"source_path": "../../outside.mp4", "start_s": 0.0, "duration_s": 2.0}],
            "audio_clips": [],
            "subtitles": [],
        },
    )
    with pytest.raises((UnsafePathError, ValueError)):
        render_editor_project(paths, int(proj["id"]))

    stuck = query_all(paths.db_file, "SELECT id FROM videos WHERE status = 'rendering'")
    assert stuck == []


def test_asr_silencedetect_handles_many_silences_with_full_stderr(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    wav_path = tmp_path / "alternating_speech.wav"
    ffmpeg_bin = find_ffmpeg_binary("ffmpeg")
    # Build 10 alternating 0.7s tone + 0.5s silence segments = 12s audio
    expr = "if(lt(mod(t,1.2),0.7),0.5*sin(2*PI*440*t),0)"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{expr}':d=12.0:s=16000",
            str(wav_path),
        ],
        check=True,
        creationflags=no_window_creationflags(),
    )
    segments = transcribe_media_segments(paths, wav_path)
    assert len(segments) >= 8


def test_muse_atomic_claim_and_cancel_retry_status_guards(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    t_sub = create_muse_task(
        paths.db_file,
        workspace_id=1,
        kind="video",
        model="muse-video",
        purpose="direct",
        prompt="Test atomic claim",
    )
    update_muse_task(paths.db_file, int(t_sub["id"]), status="submitted", gateway_task_id="rm_1")
    assert claim_muse_task_for_import(paths.db_file, int(t_sub["id"])) is True
    assert claim_muse_task_for_import(paths.db_file, int(t_sub["id"])) is False

    t_done = create_muse_task(
        paths.db_file,
        workspace_id=1,
        kind="video",
        model="muse-video",
        purpose="direct",
        prompt="Already done",
    )
    update_muse_task(paths.db_file, int(t_done["id"]), status="succeeded")

    t_pend = create_muse_task(
        paths.db_file,
        workspace_id=1,
        kind="video",
        model="muse-video",
        purpose="direct",
        prompt="Pending cancel",
    )

    with TestClient(app) as client:
        assert client.post(f"/api/v1/muse/tasks/{t_done['id']}/cancel").status_code == 409
        assert client.post(f"/api/v1/muse/tasks/{t_done['id']}/retry").status_code == 409
        r_can = client.post(f"/api/v1/muse/tasks/{t_pend['id']}/cancel")
        assert r_can.status_code == 200
        assert r_can.json()["task"]["status"] == "cancelled"


def test_job_cancel_graceful_requeue_and_dedupe(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths = app.state.paths

    j1 = enqueue_job(paths.db_file, "render", 77, dedupe_active=True)
    j2 = enqueue_job(paths.db_file, "render", 77, dedupe_active=True)
    assert j1 == j2

    with TestClient(app) as client:
        r_cancel = client.post(f"/api/v1/jobs/{j1}/cancel")
        assert r_cancel.status_code == 200
        assert r_cancel.json()["job"]["status"] == "failed"
        assert client.post(f"/api/v1/jobs/{j1}/cancel").status_code == 409

    # Graceful shutdown requeue preserves retry budget (attempts decremented back to 0)
    j3 = enqueue_job(paths.db_file, "render", 88)
    claimed = claim_next_queued_job(paths.db_file, lane="compute")
    assert claimed is not None and int(claimed["id"]) == j3
    assert int(claimed["attempts"]) == 1

    requeued = requeue_gracefully_stopped_jobs(paths.db_file, [j3])
    assert requeued == 1
    row = query_one(paths.db_file, "SELECT status, attempts FROM jobs WHERE id = ?", (j3,))
    assert row is not None and row["status"] == "queued" and int(row["attempts"]) == 0


def test_maintenance_pruner_refuses_path_traversal(tmp_path: Path) -> None:
    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    outside_file = paths.data_dir / "precious_outside.txt"
    outside_file.write_text("do not delete", encoding="utf-8")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO videos (id, status, plan_json, output_path, created_at) "
            "VALUES (1, 'posted', '{}', '../precious_outside.txt', '2020-01-01T00:00:00Z')"
        )

    summary = run_nightly_backup_and_cleanup(paths, free_bytes_override=50 * 1024**3)
    assert summary["pruned_outputs"] == 0
    assert outside_file.exists()


def test_app_scheduler_respects_role_and_registers_all_background_jobs(tmp_path: Path) -> None:
    import asyncio
    from videocreator.config import save_settings
    from videocreator.scheduler import AppScheduler

    # 1. Client role must NOT start APScheduler
    client_paths = get_paths(tmp_path / "client_data")
    migrate(client_paths.db_file)
    cfg = load_settings(client_paths.config_file)
    cfg.role = "client"
    save_settings(client_paths.config_file, cfg)

    client_sched = AppScheduler(client_paths)
    client_sched.start()
    assert client_sched._scheduler is None

    # 2. Server role registers all 13 scheduled jobs and ticks cleanly against real SQLite
    server_paths = get_paths(tmp_path / "server_data")
    migrate(server_paths.db_file)
    server_sched = AppScheduler(server_paths)

    async def _exercise() -> list[str]:
        server_sched.start()
        assert server_sched._scheduler is not None and server_sched._scheduler.running
        # Idempotent second start
        server_sched.start()
        job_ids = sorted(j.id for j in server_sched._scheduler.get_jobs())
        await server_sched._tick_publish_due()
        await server_sched._tick_token_check()
        await server_sched._tick_inbox_and_deferred()
        await server_sched._tick_conductor()
        await server_sched._tick_campaign_digest()
        await server_sched._tick_bio_pages()
        server_sched.stop()
        assert server_sched._scheduler is None
        return job_ids

    registered = asyncio.run(_exercise())
    assert registered == [
        "autopilot_tick",
        "bio_pages_tick",
        "campaign_digest",
        "check_expiring_tokens",
        "collect_due_metrics",
        "conductor_tick",
        "daily_report",
        "daily_trend_scan",
        "inbox_and_deferred",
        "muse_dispatcher_tick",
        "nightly_backup_and_cleanup",
        "publish_due_posts",
        "weekly_report",
    ]

