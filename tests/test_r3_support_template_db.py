"""Verification that `tests/support` copied template DB matches a fresh `migrate()` DB."""
from __future__ import annotations

from pathlib import Path

import pytest

from support.db import make_paths
from videocreator.db import get_conn, get_user_version, max_supported_migration_version, migrate

pytestmark = pytest.mark.local


def test_copied_template_db_matches_fresh_migration_schema_and_version(tmp_path: Path) -> None:
    fresh_db = tmp_path / "fresh" / "app.db"
    fresh_ver = migrate(fresh_db)
    latest_ver = max_supported_migration_version()
    assert fresh_ver == latest_ver

    copied_paths = make_paths(tmp_path / "copied")
    with get_conn(copied_paths.db_file) as c_copy, get_conn(fresh_db) as c_fresh:
        assert get_user_version(c_copy) == latest_ver
        copy_schema = [
            (r["type"], r["name"], r["tbl_name"], r["sql"])
            for r in c_copy.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            ).fetchall()
        ]
        fresh_schema = [
            (r["type"], r["name"], r["tbl_name"], r["sql"])
            for r in c_fresh.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            ).fetchall()
        ]
        assert copy_schema == fresh_schema

    # Subsequent migrate() on copied DB is a fast no-op preserving user_version
    assert migrate(copied_paths.db_file) == latest_ver
