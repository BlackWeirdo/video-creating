"""YouTube Data API v3 Resumable Upload & Statistics Reader (Phase 03, V2-YT-01)."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from videocreator.db import get_conn
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.pipeline.probe import probe_video
from videocreator.posting.base import (
    MetricsFetchError,
    PermanentPostError,
    PostResult,
    TransientPostError,
    check_preflight_or_raise,
    empty_metrics,
)
from videocreator.secrets_store import SecretsStore
from videocreator.tracking.disclosure import should_send_api_ad_flag, should_send_api_ai_flag

YOUTUBE_UPLOAD_INIT_URL = (
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
)
YOUTUBE_UPLOAD_INIT_WITH_AD_URL = (
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status,paidProductPlacementDetails"
)


def youtube_upload_init_url(*, is_paid_promotion: bool = False) -> str:
    """Returns the YouTube resumable upload init URL, including `paidProductPlacementDetails` in `part` when flagged."""
    return YOUTUBE_UPLOAD_INIT_WITH_AD_URL if is_paid_promotion else YOUTUBE_UPLOAD_INIT_URL
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
_RANGE_RE = re.compile(r"bytes=\d+-(\d+)")
_UPLOAD_CHUNK_BYTES = 256 * 1024


def _is_youtube_quota_403(resp: httpx.Response) -> bool:
    if resp.status_code != 403:
        return False
    low = (resp.text or "").lower()
    return "quotaexceeded" in low or "ratelimitexceeded" in low or "userratelimitexceeded" in low


def _iter_file_slice(path: Path, offset: int) -> Iterator[bytes]:
    with path.open("rb") as fh:
        if offset > 0:
            fh.seek(offset)
        while chunk := fh.read(_UPLOAD_CHUNK_BYTES):
            yield chunk


def _save_post_upload_session(db_file: Path, post_id: int, upload_url: str | None) -> None:
    if post_id <= 0 or not db_file.exists():
        return
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE posts SET remote_container_id = ? WHERE id = ?",
            (upload_url, int(post_id)),
        )


def _build_youtube_title(video_row: dict[str, Any], caption: str, *, is_short: bool) -> str:
    plan = loads_or(video_row.get("plan_json"), {})
    plan_title = str(plan.get("title") or "").strip() if isinstance(plan, dict) else ""
    first_line = next((ln.strip() for ln in caption.splitlines() if ln.strip()), "")
    base = plan_title or first_line or f"Video #{video_row.get('id', '')}".strip()
    if is_short and "#shorts" not in base.lower():
        if len(base) <= 91:
            base = f"{base} #Shorts"
        else:
            base = f"{base[:91].rstrip()} #Shorts"
    return base[:100]


def build_youtube_upload_metadata(
    title: str,
    description: str,
    *,
    is_ai_generated: bool = False,
    is_paid_promotion: bool = False,
) -> dict[str, Any]:
    """Builds the YouTube Data API v3 upload init metadata payload, adding AI and paid-placement flags when set."""
    status: dict[str, Any] = {
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
    }
    if is_ai_generated:
        status["containsSyntheticMedia"] = True
    payload: dict[str, Any] = {
        "snippet": {
            "title": title,
            "description": description[:5000],
            "categoryId": "22",
        },
        "status": status,
    }
    if is_paid_promotion:
        payload["paidProductPlacementDetails"] = {"hasPaidProductPlacement": True}
    return payload


class YouTubePoster:
    """Resumable upload poster + statistics reader for YouTube Data API v3."""

    platform = "youtube"

    def __init__(
        self,
        paths: AppPaths,
        secrets_store: SecretsStore | None = None,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.paths = paths
        self.secrets = secrets_store or SecretsStore(paths.secrets_file)
        self._http_client = http_client

    def publish(
        self,
        account: dict[str, Any],
        video_url: str,
        video_path: Path,
        caption: str,
        post: dict[str, Any],
    ) -> PostResult:
        del video_url  # YouTube receives raw binary via resumable PUT, not a staging URL.
        check_preflight_or_raise(self.paths.config_file, video_path, self.platform)

        secret_key = str(account.get("secret_key") or "")
        access_token = (self.secrets.get(secret_key) or "").strip() if secret_key else ""
        if not access_token:
            raise PermanentPostError(
                f"Thiếu access token YouTube cho tài khoản {account.get('name') or secret_key}"
            )

        info = probe_video(video_path)
        is_short = info.height > info.width and info.duration_s <= 60.5
        video_id = int(post.get("video_id") or 0)
        video_row = {"id": video_id, "plan_json": post.get("plan_json") or "{}"}
        if not video_row["plan_json"] or video_row["plan_json"] == "{}":
            from videocreator.db import query_one

            db_v = query_one(self.paths.db_file, "SELECT id, plan_json FROM videos WHERE id = ?", (video_id,))
            if db_v is not None:
                video_row = db_v

        title = _build_youtube_title(video_row, caption, is_short=is_short)
        desc = caption.strip()
        if is_short and "#shorts" not in desc.lower():
            desc = f"{desc}\n\n#Shorts".strip()

        file_size = video_path.stat().st_size
        post_id = int(post.get("id") or 0)
        is_ai_generated = should_send_api_ai_flag(self.paths, video_id)
        is_paid_promotion = should_send_api_ad_flag(self.paths, video_id) is not None
        metadata = build_youtube_upload_metadata(
            title,
            desc,
            is_ai_generated=is_ai_generated,
            is_paid_promotion=is_paid_promotion,
        )

        own_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=120.0)
        use_mock_bytes = isinstance(getattr(client, "_transport", None), httpx.MockTransport)

        def _finish_from_response(resp: httpx.Response) -> PostResult:
            data = resp.json() or {}
            yt_id = str(data.get("id") or "").strip()
            if not yt_id:
                raise TransientPostError(f"YouTube không trả về video id: {resp.text[:250]}")
            privacy = str((data.get("status") or {}).get("privacyStatus") or "").strip().lower()
            if privacy and privacy != "public":
                raise PermanentPostError(
                    f"YouTube đã nhận video {yt_id} nhưng để ở chế độ '{privacy}', người xem không thấy. "
                    "Thường do project Google Cloud dùng để đăng chưa được Google xác minh: video đăng qua API "
                    "của project chưa xác minh bị khóa ở chế độ riêng tư. "
                    f"Kiểm tra trong YouTube Studio: https://studio.youtube.com/video/{yt_id}/edit"
                )
            permalink = (
                f"https://www.youtube.com/shorts/{yt_id}"
                if is_short
                else f"https://www.youtube.com/watch?v={yt_id}"
            )
            return PostResult(status="posted", external_post_id=yt_id, permalink=permalink)

        try:
            upload_url = ""
            upload_offset = 0
            saved_session = str(post.get("remote_container_id") or "").strip()
            if saved_session.startswith(("http://", "https://")):
                probe_resp = client.put(
                    saved_session,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Length": "0",
                        "Content-Range": f"bytes */{file_size}",
                    },
                )
                if probe_resp.status_code in (200, 201):
                    return _finish_from_response(probe_resp)
                if probe_resp.status_code == 308:
                    upload_url = saved_session
                    rng = probe_resp.headers.get("Range") or probe_resp.headers.get("range") or ""
                    m = _RANGE_RE.search(rng)
                    if m:
                        upload_offset = min(file_size, int(m.group(1)) + 1)
                elif probe_resp.status_code in (404, 410):
                    _save_post_upload_session(self.paths.db_file, post_id, None)
                elif _is_youtube_quota_403(probe_resp) or probe_resp.status_code == 429 or probe_resp.status_code >= 500:
                    raise TransientPostError(
                        f"YouTube resume probe tạm lỗi HTTP {probe_resp.status_code}: {probe_resp.text[:250]}"
                    )
                elif probe_resp.status_code in (401, 403):
                    raise PermanentPostError(
                        f"YouTube từ chối resume (HTTP {probe_resp.status_code}): {probe_resp.text[:300]}"
                    )

            if not upload_url:
                init_resp = client.post(
                    youtube_upload_init_url(is_paid_promotion=is_paid_promotion),
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json; charset=UTF-8",
                        "X-Upload-Content-Length": str(file_size),
                        "X-Upload-Content-Type": "video/mp4",
                    },
                    content=json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
                )
                if _is_youtube_quota_403(init_resp):
                    raise TransientPostError(
                        f"YouTube hết hạn mức tạm thời (HTTP 403 quota): {init_resp.text[:250]}"
                    )
                if init_resp.status_code in (401, 403):
                    raise PermanentPostError(
                        f"YouTube từ chối upload (HTTP {init_resp.status_code}): {init_resp.text[:300]}"
                    )
                if init_resp.status_code == 429 or init_resp.status_code >= 500:
                    raise TransientPostError(
                        f"YouTube tạm gián đoạn HTTP {init_resp.status_code}: {init_resp.text[:250]}"
                    )
                if init_resp.status_code >= 400:
                    raise PermanentPostError(
                        f"YouTube upload init lỗi HTTP {init_resp.status_code}: {init_resp.text[:300]}"
                    )

                upload_url = init_resp.headers.get("Location") or init_resp.headers.get("location") or ""
                if not upload_url:
                    raise TransientPostError("YouTube resumable upload không trả về header Location")
                _save_post_upload_session(self.paths.db_file, post_id, upload_url)

            remaining = max(0, file_size - upload_offset)
            put_headers: dict[str, str] = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(remaining),
            }
            if upload_offset > 0 and file_size > 0:
                put_headers["Content-Range"] = f"bytes {upload_offset}-{file_size - 1}/{file_size}"

            put_body: bytes | Iterator[bytes] = (
                video_path.read_bytes()[upload_offset:]
                if use_mock_bytes
                else _iter_file_slice(video_path, upload_offset)
            )
            put_resp = client.put(upload_url, headers=put_headers, content=put_body)
            if _is_youtube_quota_403(put_resp):
                raise TransientPostError(
                    f"YouTube upload PUT hết hạn mức tạm thời (HTTP 403): {put_resp.text[:250]}"
                )
            if put_resp.status_code in (401, 403):
                raise PermanentPostError(
                    f"YouTube upload PUT bị từ chối HTTP {put_resp.status_code}: {put_resp.text[:300]}"
                )
            if put_resp.status_code == 429 or put_resp.status_code >= 500:
                raise TransientPostError(
                    f"YouTube upload PUT tạm lỗi HTTP {put_resp.status_code}: {put_resp.text[:250]}"
                )
            if put_resp.status_code >= 400:
                raise PermanentPostError(
                    f"YouTube upload PUT lỗi HTTP {put_resp.status_code}: {put_resp.text[:300]}"
                )

            return _finish_from_response(put_resp)
        except (PermanentPostError, TransientPostError):
            raise
        except httpx.HTTPError as exc:
            raise TransientPostError(f"Lỗi mạng YouTube upload: {exc}") from exc
        finally:
            if own_client:
                client.close()

    def fetch_metrics(
        self, account: dict[str, Any], external_post_id: str
    ) -> dict[str, int | None]:
        secret_key = str(account.get("secret_key") or "")
        access_token = (self.secrets.get(secret_key) or "").strip() if secret_key else ""
        if not access_token:
            raise MetricsFetchError("Thiếu access token YouTube để đọc statistics")

        own_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=30.0)
        try:
            resp = client.get(
                YOUTUBE_VIDEOS_URL,
                params={"part": "statistics", "id": external_post_id},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code in (401, 429) or resp.status_code >= 500:
                raise MetricsFetchError(f"YouTube statistics HTTP {resp.status_code}")
            if resp.status_code >= 400:
                return empty_metrics()
            items = (resp.json() or {}).get("items") or []
            if not items:
                return empty_metrics()
            stats = items[0].get("statistics") or {}
            return {
                "views": int(stats["viewCount"]) if "viewCount" in stats else None,
                "likes": int(stats["likeCount"]) if "likeCount" in stats else None,
                "comments": int(stats["commentCount"]) if "commentCount" in stats else None,
                "shares": None,
            }
        except MetricsFetchError:
            raise
        except httpx.HTTPError as exc:
            raise MetricsFetchError(f"YouTube metrics HTTP error: {exc}") from exc
        finally:
            if own_client:
                client.close()
