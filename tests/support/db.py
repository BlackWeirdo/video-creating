"""Session-cached migrated SQLite template DB and fast AppPaths/TestClient builders."""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import migrate
from videocreator.paths import AppPaths, get_paths

_TEMPLATE_DB_PATH: Path | None = None
_FALLBACK_TEMP_DIR: tempfile.TemporaryDirectory[str] | None = None


def build_checkpointed_template_db(dest_db: Path) -> Path:
    """Runs all SQLite migrations once on `dest_db` and flushes WAL frames into the main DB file."""
    dest_db.parent.mkdir(parents=True, exist_ok=True)
    migrate(dest_db)
    conn = sqlite3.connect(str(dest_db), timeout=5.0)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        conn.close()
    for suffix in ("-wal", "-shm"):
        side = Path(f"{dest_db}{suffix}")
        if side.exists():
            side.unlink(missing_ok=True)
    return dest_db


def set_template_db_path(path: Path) -> None:
    """Registers the session-scoped pre-migrated template database path."""
    global _TEMPLATE_DB_PATH
    _TEMPLATE_DB_PATH = path


def get_template_db_path() -> Path:
    """Returns the session-scoped pre-migrated template database path, creating one lazily if needed."""
    global _TEMPLATE_DB_PATH, _FALLBACK_TEMP_DIR
    if _TEMPLATE_DB_PATH is not None and _TEMPLATE_DB_PATH.is_file():
        return _TEMPLATE_DB_PATH
    _FALLBACK_TEMP_DIR = tempfile.TemporaryDirectory(prefix="vc-tpl-db-")
    _TEMPLATE_DB_PATH = build_checkpointed_template_db(Path(_FALLBACK_TEMP_DIR.name) / "template.db")
    return _TEMPLATE_DB_PATH


def make_paths(data_dir: Path) -> AppPaths:
    """Creates `AppPaths` for `data_dir` with `app.db` pre-populated from the migrated session template."""
    paths = get_paths(data_dir)
    if not paths.db_file.exists():
        paths.db_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(get_template_db_path(), paths.db_file)
    return paths


def make_client(
    data_dir: Path,
    *,
    start_worker: bool = False,
) -> tuple[FastAPI, TestClient]:
    """Builds `(app, TestClient(app))` backed by a pre-migrated SQLite copy (`start_worker=False` by default)."""
    make_paths(data_dir)
    app = create_app(data_dir=data_dir, start_worker=start_worker)
    return app, TestClient(app)
