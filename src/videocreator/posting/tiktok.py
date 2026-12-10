"""TikTok Content Posting API v2 adapter supporting `inbox` (draft) and `direct` modes (Phase 11)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import httpx

from videocreator.db import get_conn
from videocreator.paths import AppPaths
from videocreator.posting.base import (
    PendingPostError,
    PermanentPostError,
    PostResult,
    TransientPostError,
    check_preflight_or_raise,
    empty_metrics,
)
from videocreator.posting.tiktok_upload import check_tiktok_response, source_info, upload_chunks
from videocreator.secrets_store import SecretsStore
from videocreator.tracking.disclosure import should_send_api_ad_flag, should_send_api_ai_flag

TIKTOK_API_BASE = "https://open.tiktokapis.com/v2"
MAX_POLLS = 18
POLL_SLEEP_S = 5.0


def _post_tiktok(client: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
    try:
        return client.post(url, **kwargs)
    except httpx.RequestError as exc:
        raise TransientPostError(f"TikTok API network error: {exc}") from exc


def build_tiktok_direct_init_payload(
    *,
    caption: str,
    privacy_level: str,
    video_size: int,
    is_ai_generated: bool = False,
    ad_flag: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """Builds the TikTok Direct Post `/post/publish/video/init/` JSON body, adding AI and commercial-content flags."""
    post_info: dict[str, Any] = {
        "title": caption,
        "privacy_level": privacy_level,
        "disable_duet": False,
        "disable_comment": False,
        "disable_stitch": False,
    }
    if is_ai_generated:
        post_info["is_aigc"] = True
    if ad_flag is not None:
        if ad_flag.get("is_affiliate"):
            post_info["brand_content_toggle"] = True
        else:
            post_info["brand_organic_toggle"] = True
    return {
        "post_info": post_info,
        "source_info": source_info(video_size),
    }


class TikTokPoster:
    platform = "tiktok"

    def __init__(self, paths: AppPaths, secrets_store: SecretsStore) -> None:
        self.paths = paths
        self.secrets = secrets_store

    def _save_publish_id(self, post_id: int, publish_id: str) -> None:
        if post_id <= 0:
            return
        with get_conn(self.paths.db_file) as conn:
            conn.execute(
                "UPDATE posts SET remote_container_id = ? WHERE id = ?",
                (publish_id, post_id),
            )

    def publish(
        self,
        account: dict[str, Any],
        video_url: str | None,
        video_path: Path,
        caption: str,
        post: dict[str, Any],
    ) -> PostResult:
        settings = check_preflight_or_raise(self.paths.config_file, video_path, "tiktok")
        if not video_path.exists():
            raise PermanentPostError(f"TikTok video file not found: {video_path}")

        token = self.secrets.get(str(account["secret_key"]))
        if not token:
            raise PermanentPostError(
                f"Missing access token for TikTok account #{account['id']}"
            )

        mode = settings.tiktok.mode
        post_id = int(post.get("id") or 0)
        existing_publish_id = str(post.get("remote_container_id") or "").strip()

        with httpx.Client(timeout=120.0) as client:
            if mode == "inbox":
                if existing_publish_id:
                    return PostResult(
                        status="needs_user_action",
                        external_post_id=existing_publish_id,
                        permalink=None,
                    )
                return self._publish_inbox(
                    client,
                    token=token,
                    video_path=video_path,
                    post_id=post_id,
                )
            vid = int(post.get("video_id") or 0)
            is_ai_generated = should_send_api_ai_flag(self.paths, vid)
            ad_flag = should_send_api_ad_flag(self.paths, vid)
            return self._publish_direct(
                client,
                token=token,
                video_path=video_path,
                caption=caption[:2200],
                account_name=str(account.get("name") or "user"),
                post_id=post_id,
                existing_publish_id=existing_publish_id,
                is_ai_generated=is_ai_generated,
                ad_flag=ad_flag,
            )

    def _publish_inbox(
        self,
        client: httpx.Client,
        *,
        token: str,
        video_path: Path,
        post_id: int,
    ) -> PostResult:
        video_size = video_path.stat().st_size
        resp = _post_tiktok(
            client,
            f"{TIKTOK_API_BASE}/post/publish/inbox/video/init/",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={
                "source_info": source_info(video_size)
            },
        )
        check_tiktok_response(resp)
        data = (resp.json() or {}).get("data") or {}
        publish_id = str(data.get("publish_id") or "")
        upload_url = str(data.get("upload_url") or "")
        if not publish_id or not upload_url:
            raise PermanentPostError(f"TikTok inbox init missing publish_id/upload_url: {data}")

        upload_chunks(client, upload_url, video_path)
        self._save_publish_id(post_id, publish_id)
        return PostResult(
            status="needs_user_action",
            external_post_id=publish_id,
            permalink=None,
        )

    def _publish_direct(
        self,
        client: httpx.Client,
        *,
        token: str,
        video_path: Path,
        caption: str,
        account_name: str,
        post_id: int,
        existing_publish_id: str,
        is_ai_generated: bool = False,
        ad_flag: dict[str, bool] | None = None,
    ) -> PostResult:
        publish_id = existing_publish_id
        if not publish_id:
            video_size = video_path.stat().st_size
            # Query creator_info first per TikTok Direct Post guidelines
            r_info = _post_tiktok(
                client,
                f"{TIKTOK_API_BASE}/post/publish/creator_info/query/",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json={},
            )
            check_tiktok_response(r_info)
            info_data = (r_info.json() or {}).get("data") or {}
            privacy_options = info_data.get("privacy_level_options") or ["SELF_ONLY"]
            if "PUBLIC_TO_EVERYONE" not in privacy_options:
                raise PermanentPostError(
                    f"TikTok không cho đăng công khai lên tài khoản @{account_name} "
                    f"(chỉ cho phép: {', '.join(str(o) for o in privacy_options)}). "
                    "Tài khoản có thể đang để riêng tư, hoặc app TikTok dùng để đăng chưa được TikTok duyệt (audit). "
                    "Chưa đăng video này. Dùng chế độ gửi nháp (inbox) hoặc gói đăng tay."
                )
            privacy_level = "PUBLIC_TO_EVERYONE"

            r_init = _post_tiktok(
                client,
                f"{TIKTOK_API_BASE}/post/publish/video/init/",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json=build_tiktok_direct_init_payload(
                    caption=caption,
                    privacy_level=privacy_level,
                    video_size=video_size,
                    is_ai_generated=is_ai_generated,
                    ad_flag=ad_flag,
                ),
            )
            check_tiktok_response(r_init)
            init_data = (r_init.json() or {}).get("data") or {}
            publish_id = str(init_data.get("publish_id") or "")
            upload_url = str(init_data.get("upload_url") or "")
            if not publish_id or not upload_url:
                raise PermanentPostError(f"TikTok direct init missing publish_id/upload_url: {init_data}")

            upload_chunks(client, upload_url, video_path)
            self._save_publish_id(post_id, publish_id)

        for _ in range(MAX_POLLS):
            r_st = _post_tiktok(
                client,
                f"{TIKTOK_API_BASE}/post/publish/status/fetch/",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json={"publish_id": publish_id},
            )
            check_tiktok_response(r_st)
            st_data = (r_st.json() or {}).get("data") or {}
            status = str(st_data.get("status") or "").upper()
            if status == "PUBLISH_COMPLETE":
                pub_id = str(
                    (st_data.get("publicaly_available_post_id") or [publish_id])[0]
                )
                return PostResult(
                    status="posted",
                    external_post_id=pub_id,
                    permalink=f"https://www.tiktok.com/@{account_name}/video/{pub_id}",
                )
            if status == "SEND_TO_USER_INBOX":
                return PostResult(
                    status="needs_user_action",
                    external_post_id=publish_id,
                    permalink=None,
                )
            if status == "FAILED":
                fail_reason = st_data.get("fail_reason") or "TikTok publish failed"
                raise PermanentPostError(f"TikTok direct publish failed: {fail_reason}")
            time.sleep(POLL_SLEEP_S)

        raise PendingPostError(f"TikTok publish {publish_id} still processing after {MAX_POLLS} polls")

    def fetch_metrics(
        self, account: dict[str, Any], external_post_id: str
    ) -> dict[str, int | None]:
        return empty_metrics()
