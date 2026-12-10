"""Comment reply package: shared constants and domain exceptions (WP-4.5, D11-D13)."""
from __future__ import annotations

COMMENT_SUPPORTED_PLATFORMS: frozenset[str] = frozenset(
    {"youtube", "facebook", "instagram", "threads"}
)
COMMENT_STATUSES: tuple[str, ...] = ("new", "drafted", "sent", "dismissed", "failed")
COMMENT_FETCH_ERROR_PREFIX = "comment_fetch_error:"

YOUTUBE_COMMENT_THREADS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
YOUTUBE_COMMENTS_URL = "https://www.googleapis.com/youtube/v3/comments"

MAX_COMMENTS_PER_POST = 20
COMMENT_WINDOW_DAYS = 7
MAX_REPLY_TEXT_LEN = 1000
MAX_DRAFT_TEXT_LEN = 300


class CommentPermissionError(RuntimeError):
    """Raised when reading comments fails due to missing or expired OAuth/Graph permissions (HTTP 401/403)."""


class CommentSendError(RuntimeError):
    """Raised when sending a user-approved comment reply to a platform API fails."""


__all__ = [
    "COMMENT_FETCH_ERROR_PREFIX",
    "COMMENT_STATUSES",
    "COMMENT_SUPPORTED_PLATFORMS",
    "COMMENT_WINDOW_DAYS",
    "CommentPermissionError",
    "CommentSendError",
    "MAX_COMMENTS_PER_POST",
    "MAX_DRAFT_TEXT_LEN",
    "MAX_REPLY_TEXT_LEN",
    "YOUTUBE_COMMENTS_URL",
    "YOUTUBE_COMMENT_THREADS_URL",
]
