"""Real SQLite + FFmpeg + loopback HTTP tests for forced-private TikTok and YouTube upload failures (no mocks)."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from support.db import make_paths
from support.http import LoopbackRequest, loopback_server
from support.media import master_video, sample_clip
from videocreator.config import load_settings, save_settings
from videocreator.db import get_conn, query_one
from videocreator.posting import tiktok
from videocreator.posting.base import PermanentPostError
from videocreator.posting.youtube import YouTubePoster
from videocreator.secrets_store import SecretsStore

pytestmark = pytest.mark.local

SAMPLE_CLIP_1 = sample_clip("clip1")


def _setup_tiktok_direct(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api_base: str):
    monkeypatch.setattr(tiktok, "TIKTOK_API_BASE", api_base)
    monkeypatch.setattr(tiktok, "MAX_POLLS", 2)
    monkeypatch.setattr(tiktok, "POLL_SLEEP_S", 0.0)

    paths = make_paths(tmp_path)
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

    def _on_init(req: LoopbackRequest) -> dict[str, Any]:
        state["init_calls"] += 1
        return {
            "data": {"publish_id": "tt_priv_1", "upload_url": f"{req.base_url}/tiktok/upload"},
            "error": {"code": "ok"},
        }

    def _on_upload(_req: LoopbackRequest) -> tuple[int, bytes, dict[str, str]]:
        state["uploads"] += 1
        return (201, b"", {})

    routes = {
        ("PUT", "/tiktok/upload"): _on_upload,
        ("POST", "/tiktok/post/publish/creator_info/query/"): lambda _req: {
            "data": {"privacy_level_options": ["FOLLOWER_OF_CREATOR", "SELF_ONLY"]},
            "error": {"code": "ok"},
        },
        ("POST", "/tiktok/post/publish/video/init/"): _on_init,
        ("POST", "/tiktok/post/publish/status/fetch/"): lambda _req: {
            "data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": ["112233"]},
            "error": {"code": "ok"},
        },
    }

    with loopback_server(routes) as (base_url, _counts):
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


def test_tiktok_unaudited_error_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = {"init_status": 200}
    routes = {
        ("POST", "/tiktok/post/publish/creator_info/query/"): lambda _req: {
            "data": {"privacy_level_options": ["PUBLIC_TO_EVERYONE"]},
            "error": {"code": "ok"},
        },
        ("POST", "/tiktok/post/publish/video/init/"): lambda _req: (
            int(state["init_status"]),
            {
                "error": {
                    "code": "unaudited_client_can_only_post_to_private_accounts",
                    "message": "Unaudited clients can only post to a private account.",
                }
            },
        ),
    }

    with loopback_server(routes) as (base_url, _counts):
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


def _setup_youtube_probe_env(tmp_path: Path):
    paths = make_paths(tmp_path)

    secrets = SecretsStore(paths.secrets_file)
    secrets.set("YT_TOK_U3", "yt-u3-access-token")

    master_rel = "output/video_yt_u3.mp4"
    master_abs = master_video(paths.media_dir / master_rel)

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

    def _on_post(_req: LoopbackRequest) -> tuple[int, dict[str, Any]]:
        state["post_calls"] += 1
        return (500, {"error": "unexpected_post"})

    def _on_put(_req: LoopbackRequest) -> dict[str, Any]:
        state["put_calls"] += 1
        return {"id": "yt_priv_1", "status": {"privacyStatus": "private"}}

    routes = {
        ("POST", "/*"): _on_post,
        ("PUT", "/upload/session_1"): _on_put,
    }

    with loopback_server(routes) as (base, _counts):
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


def test_youtube_public_or_missing_status_still_posts(tmp_path: Path) -> None:
    routes = {
        ("PUT", "/upload/public_1"): lambda _req: {
            "id": "yt_pub_1",
            "status": {"privacyStatus": "public"},
        },
        ("PUT", "/upload/nostatus_1"): lambda _req: {"id": "yt_nostat_1"},
    }

    with loopback_server(routes) as (base, _counts):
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


def test_tiktok_non_object_error_body_is_permanent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    routes = {
        ("POST", "/tiktok/post/publish/creator_info/query/"): lambda _req: (
            401,
            {"error": "invalid_token"},
        ),
    }

    with loopback_server(routes) as (base_url, _counts):
        paths, secrets, video_file, acc, post = _setup_tiktok_direct(
            tmp_path, monkeypatch, f"{base_url}/tiktok"
        )
        poster = tiktok.TikTokPoster(paths, secrets)
        with pytest.raises(PermanentPostError) as exc_info:
            poster.publish(acc, None, video_file, "Caption thử nghiệm", post)
        assert "401" in str(exc_info.value)
