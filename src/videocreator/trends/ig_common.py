"""Shared Instagram Graph API account/token lookup base class for IG trend sources."""
from __future__ import annotations

from typing import Any

from videocreator.db import query_one
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore


class IGGraphSource:
    """Base class providing workspace Instagram Business account + secret token lookup."""

    def __init__(
        self,
        paths: AppPaths,
        secrets_store: SecretsStore | None = None,
        *,
        http_client: Any = None,
    ) -> None:
        self.paths = paths
        self.secrets = secrets_store or SecretsStore(paths.secrets_file)
        self._http_client = http_client

    def _get_ig_account_and_token(self) -> tuple[str, str] | None:
        row = query_one(
            self.paths.db_file,
            """
            SELECT external_id, secret_key
            FROM accounts
            WHERE platform = 'instagram' AND enabled = 1
            ORDER BY id ASC LIMIT 1
            """,
        )
        if row is None:
            return None
        tok = self.secrets.get(str(row["secret_key"]))
        if not tok:
            return None
        return str(row["external_id"]), tok

    def status(self) -> tuple[bool, str | None]:
        if self._get_ig_account_and_token() is None:
            return False, "chưa bật: chưa kết nối tài khoản Instagram Business"
        return True, None
