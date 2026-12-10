"""Real SQLite + FFmpeg + loopback HTTP tests for forced-private TikTok and YouTube upload failures (no mocks)."""
from __future__ import annotations

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, migrate, query_one
from videocreator.paths import get_paths
from videocreator.pipeline.export import normalize_to_master
from videocreator.posting import tiktok
from videocreator.posting.base import PermanentPostError
from videocreator.posting.youtube import YouTubePoster
from videocreator.secrets_store import SecretsStore

pytestmark = pytest.mark.local

SAMPLE_CLIP_1 = Path(__file__).resolve().parent / "samples" / "clip1_6s.mp4"


def _setup_tiktok_direct(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api_base: str):
    monkeypatch.setattr(tiktok, "TIKTOK_API_BASE", api_base)
    monkeypatch.setattr(tiktok, "MAX_POLLS", 2)
    monkeypatch.setattr(tiktok, "POLL_SLEEP_S", 0.0)

    paths = get_paths(tmp_path)
    migrate(paths.db_file)
    cfg = load_settings(paths.config_file)
    cfg.tiktok.mode = "direct"
    save_settings(paths.config_file, cfg)

    secrets = SecretsStore(paths.secrets_file)
    secrets.set("TT_TOK_U3", "tiktok-u3-secret-token")

    video_file = paths.media_dir / "output" / "video_tt_u3.mp4"
    video_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_CLIP_1, video_file)

    with get_conn(paths.db_file) as conn:
        conn.execute(
            "INSERT INTO videos (id, status, plan_json) VALUES (1, 'scheduled', '{}')"
        )
        conn.execute(
            """
            INSERT INTO accounts (id, platform, external_id, name, lang, secret_key, enabled)
            VALUES (1, 'tiktok', 'tt_u3_1', 'shop_bac_u3', 'vi', 'TT_TOK_U3', 1)
            """
        )
        conn.execute(
            """
            INSERT INTO posts (id, video_id, account_id, status, scheduled_at, remote_container_id)
            VALUES (1, 1, 1, 'publishing', '2026-12-10T03:00:00Z', NULL)
            """
        )

    acc = query_one(paths.db_file, "SELECT * FROM accounts WHERE id = 1")
    post = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
    assert acc is not None and post is not None
    return paths, secrets, video_file, acc, post


def test_tiktok_direct_refuses_when_public_is_not_offered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = {"init_calls": 0, "uploads": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
            return

        def _json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            state["uploads"] += 1
            self.send_response(201)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            url = urlparse(self.path)
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            if url.path == "/tiktok/post/publish/creator_info/query/":
                return self._json(
                    200,
                    {
                        "data": {
                            "privacy_level_options": [
                                "FOLLOWER_OF_CREATOR",
                                "SELF_ONLY",
                            ]
                        },
                        "error": {"code": "ok"},
                    },
                )
            if url.path == "/tiktok/post/publish/video/init/":
                state["init_calls"] += 1
                return self._json(
                    200,
                    {
                        "data": {
                            "publish_id": "tt_priv_1",
                            "upload_url": f"{base}/tiktok/upload",
                        },
                        "error": {"code": "ok"},
                    },
                )
            if url.path == "/tiktok/post/publish/status/fetch/":
                return self._json(
                    200,
                    {
                        "data": {
                            "status": "PUBLISH_COMPLETE",
                            "publicaly_available_post_id": ["112233"],
                        },
                        "error": {"code": "ok"},
                    },
                )
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        paths, secrets, video_file, acc, post = _setup_tiktok_direct(
            tmp_path, monkeypatch, f"{base_url}/tiktok"
        )
        poster = tiktok.TikTokPoster(paths, secrets)
        with pytest.raises(PermanentPostError) as exc_info:
            poster.publish(acc, None, video_file, "Caption thử nghiệm", post)

        msg = str(exc_info.value)
        assert "công khai" in msg
        assert "SELF_ONLY" in msg
        assert state["init_calls"] == 0
        assert state["uploads"] == 0
    finally:
        server.shutdown()
        server.server_close()


def test_tiktok_unaudited_error_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = {"init_status": 200}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
            return

        def _json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            url = urlparse(self.path)
            if url.path == "/tiktok/post/publish/creator_info/query/":
                return self._json(
                    200,
                    {
                        "data": {"privacy_level_options": ["PUBLIC_TO_EVERYONE"]},
                        "error": {"code": "ok"},
                    },
                )
            if url.path == "/tiktok/post/publish/video/init/":
                return self._json(
                    int(state["init_status"]),
                    {
                        "error": {
                            "code": "unaudited_client_can_only_post_to_private_accounts",
                            "message": "Unaudited clients can only post to a private account.",
                        }
                    },
                )
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        paths, secrets, video_file, acc, post = _setup_tiktok_direct(
            tmp_path, monkeypatch, f"{base_url}/tiktok"
        )
        poster = tiktok.TikTokPoster(paths, secrets)

        for http_status in (200, 403):
            state["init_status"] = http_status
            with pytest.raises(PermanentPostError) as exc_info:
                poster.publish(acc, None, video_file, "Caption thử nghiệm", post)
            msg = str(exc_info.value)
            assert "chưa được TikTok duyệt" in msg
            assert "unaudited_client_can_only_post_to_private_accounts" in msg
    finally:
        server.shutdown()
        server.server_close()


def _setup_youtube_probe_env(tmp_path: Path):
    paths = get_paths(tmp_path)
    migrate(paths.db_file)

    secrets = SecretsStore(paths.secrets_file)
    secrets.set("YT_TOK_U3", "yt-u3-access-token")

    master_rel = "output/video_yt_u3.mp4"
    master_abs = paths.media_dir / master_rel
    normalize_to_master(SAMPLE_CLIP_1, master_abs, preset="ultrafast")

    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO videos (id, status, output_path, plan_json)
            VALUES (1, 'scheduled', ?, '{"title": "Video kiểm tra YouTube"}')
            """,
            (master_rel,),
        )
        conn.execute(
            """
            INSERT INTO accounts (id, platform, external_id, name, lang, secret_key, enabled)
            VALUES (1, 'youtube', 'UC_U3_TEST', 'Kênh YT U3', 'vi', 'YT_TOK_U3', 1)
            """
        )

    acc = query_one(paths.db_file, "SELECT * FROM accounts WHERE id = 1")
    assert acc is not None
    return paths, secrets, master_abs, acc


def test_youtube_non_public_upload_is_not_reported_as_posted(tmp_path: Path) -> None:
    state = {"post_calls": 0, "put_calls": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
            return

        def _json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            state["post_calls"] += 1
            self.send_error(500)

        def do_PUT(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            state["put_calls"] += 1
            url = urlparse(self.path)
            if url.path == "/upload/session_1":
                return self._json(
                    200,
                    {"id": "yt_priv_1", "status": {"privacyStatus": "private"}},
                )
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        paths, secrets, master_abs, acc = _setup_youtube_probe_env(tmp_path)

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO posts (id, video_id, account_id, status, scheduled_at, remote_container_id)
                VALUES (1, 1, 1, 'publishing', '2026-12-10T03:00:00Z', ?)
                """,
                (f"{base}/upload/session_1",),
            )

        poster = YouTubePoster(paths, secrets)
        post1 = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
        assert post1 is not None

        with pytest.raises(PermanentPostError) as exc1:
            poster.publish(acc, "", master_abs, "Caption YouTube U3", post1)
        assert "yt_priv_1" in str(exc1.value)
        assert "private" in str(exc1.value)
        assert "studio.youtube.com/video/yt_priv_1" in str(exc1.value)
        assert "chưa được Google xác minh" not in str(exc1.value)

        post2 = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
        assert post2 is not None
        assert post2["remote_container_id"] == f"{base}/upload/session_1"

        with pytest.raises(PermanentPostError) as exc2:
            poster.publish(acc, "", master_abs, "Caption YouTube U3", post2)
        assert "yt_priv_1" in str(exc2.value)
        assert "private" in str(exc2.value)
        assert state["post_calls"] == 0
        assert state["put_calls"] == 2
    finally:
        server.shutdown()
        server.server_close()


def test_youtube_public_or_missing_status_still_posts(tmp_path: Path) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
            return

        def _json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            url = urlparse(self.path)
            if url.path == "/upload/public_1":
                return self._json(
                    200,
                    {"id": "yt_pub_1", "status": {"privacyStatus": "public"}},
                )
            if url.path == "/upload/nostatus_1":
                return self._json(200, {"id": "yt_nostat_1"})
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        paths, secrets, master_abs, acc = _setup_youtube_probe_env(tmp_path)

        with get_conn(paths.db_file) as conn:
            conn.execute(
                """
                INSERT INTO videos (id, status, output_path, plan_json)
                VALUES (2, 'scheduled', 'output/video_yt_u3.mp4', '{"title": "Video YouTube 2"}')
                """
            )
            conn.execute(
                """
                INSERT INTO posts (id, video_id, account_id, status, scheduled_at, remote_container_id)
                VALUES
                  (1, 1, 1, 'publishing', '2026-12-10T03:00:00Z', ?),
                  (2, 2, 1, 'publishing', '2026-12-10T04:00:00Z', ?)
                """,
                (f"{base}/upload/public_1", f"{base}/upload/nostatus_1"),
            )

        poster = YouTubePoster(paths, secrets)
        post_pub = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 1")
        post_nostat = query_one(paths.db_file, "SELECT * FROM posts WHERE id = 2")
        assert post_pub is not None and post_nostat is not None

        res_pub = poster.publish(acc, "", master_abs, "Caption public", post_pub)
        assert res_pub.status == "posted"
        assert res_pub.external_post_id == "yt_pub_1"

        res_nostat = poster.publish(acc, "", master_abs, "Caption no status", post_nostat)
        assert res_nostat.status == "posted"
        assert res_nostat.external_post_id == "yt_nostat_1"
    finally:
        server.shutdown()
        server.server_close()


def test_tiktok_non_object_error_body_is_permanent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(length)
            url = urlparse(self.path)
            if url.path == "/tiktok/post/publish/creator_info/query/":
                body = json.dumps({"error": "invalid_token"}).encode("utf-8")
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        paths, secrets, video_file, acc, post = _setup_tiktok_direct(
            tmp_path, monkeypatch, f"{base_url}/tiktok"
        )
        poster = tiktok.TikTokPoster(paths, secrets)
        with pytest.raises(PermanentPostError) as exc_info:
            poster.publish(acc, None, video_file, "Caption thử nghiệm", post)
        assert "401" in str(exc_info.value)
    finally:
        server.shutdown()
        server.server_close()
