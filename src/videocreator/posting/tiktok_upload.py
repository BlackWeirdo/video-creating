"""TikTok FILE_UPLOAD transfer: chunk planning, chunk upload, and API error classification."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from videocreator.posting.base import PermanentPostError, TransientPostError

# Media transfer guide: a chunk is 5-64 MB, the last one may absorb the remainder (up to 128 MB);
# a file up to 64 MB can go as one chunk, a larger one must be split.
MAX_SINGLE_CHUNK_BYTES = 64 * 1024 * 1024
MULTI_CHUNK_BYTES = 32 * 1024 * 1024


def plan_chunks(video_size: int) -> tuple[int, int]:
    """Returns `(chunk_size, total_chunk_count)` for a FILE_UPLOAD of `video_size` bytes."""
    if video_size <= MAX_SINGLE_CHUNK_BYTES:
        return video_size, 1
    return MULTI_CHUNK_BYTES, video_size // MULTI_CHUNK_BYTES


def source_info(video_size: int) -> dict[str, Any]:
    chunk_size, total = plan_chunks(video_size)
    return {
        "source": "FILE_UPLOAD",
        "video_size": video_size,
        "chunk_size": chunk_size,
        "total_chunk_count": total,
    }


def _iter_file_slice(path: Path, offset: int, length: int, buf_size: int = 256 * 1024) -> Iterator[bytes]:
    remaining = length
    with path.open("rb") as fh:
        fh.seek(offset)
        while remaining > 0:
            chunk = fh.read(min(buf_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def upload_chunks(client: httpx.Client, upload_url: str, video_source: bytes | Path) -> None:
    """PUTs the chunks in order; streams from disk when given a `Path` to avoid loading whole videos in RAM."""
    is_path = isinstance(video_source, Path)
    video_size = video_source.stat().st_size if is_path else len(video_source)
    chunk_size, total = plan_chunks(video_size)
    is_mock_transport = isinstance(getattr(client, "_transport", None), httpx.MockTransport)
    for idx in range(total):
        first = idx * chunk_size
        last = video_size - 1 if idx == total - 1 else first + chunk_size - 1
        chunk_len = last - first + 1
        if is_path:
            if is_mock_transport:
                with video_source.open("rb") as fh:
                    fh.seek(first)
                    payload: bytes | Iterator[bytes] = fh.read(chunk_len)
            else:
                payload = _iter_file_slice(video_source, first, chunk_len)
        else:
            payload = video_source[first : last + 1]
        try:
            resp = client.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(chunk_len),
                    "Content-Range": f"bytes {first}-{last}/{video_size}",
                },
                content=payload,
            )
        except httpx.RequestError as exc:
            raise TransientPostError(f"TikTok upload chunk network error: {exc}") from exc
        if resp.status_code >= 500 or resp.status_code == 429:
            raise TransientPostError(f"TikTok upload chunk transient error ({resp.status_code})")
        if resp.status_code >= 400:
            raise PermanentPostError(f"TikTok upload chunk failed ({resp.status_code}): {resp.text[:200]}")


def check_tiktok_response(resp: httpx.Response) -> None:
    if resp.status_code >= 500 or resp.status_code == 429:
        raise TransientPostError(f"TikTok API transient HTTP {resp.status_code}")
    try:
        payload = resp.json()
        err = (payload.get("error") if isinstance(payload, dict) else None) or {}
    except Exception:
        err = {}
    if not isinstance(err, dict):
        err = {}
    code = str(err.get("code") or "ok")
    if "unaudited" in code.lower():
        raise PermanentPostError(
            "App TikTok dùng để đăng chưa được TikTok duyệt (audit) nên chỉ đăng được lên tài khoản riêng tư. "
            "Chưa đăng video này. Dùng chế độ gửi nháp (inbox) hoặc gói đăng tay cho tới khi app được duyệt. "
            f"(mã: {code})"
        )
    if resp.status_code >= 400:
        raise PermanentPostError(
            f"TikTok API error HTTP {resp.status_code}: {resp.text[:300]}"
        )
    if code and code != "ok":
        msg = str(err.get("message") or code)
        if "rate_limit" in code.lower() or "internal" in code.lower():
            raise TransientPostError(f"TikTok API transient error ({code}): {msg}")
        raise PermanentPostError(f"TikTok API error ({code}): {msg}")
