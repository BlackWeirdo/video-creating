"""Encrypted configuration, database, and secrets export/import (.vcx bundle, Phase 08)."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import tempfile
import tomllib
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import ValidationError

from videocreator.config import Settings, load_settings, save_settings
from videocreator.db import get_user_version, max_supported_migration_version, migrate
from videocreator.job_store import recover_interrupted_jobs, set_queue_paused
from videocreator.muse_gateway.admin import (
    export_muse_gateway_backup,
    restore_muse_gateway_backup,
)
from videocreator.muse_gateway.errors import MuseGatewayError
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.studio.session import recover_stuck_studio_sessions


logger = logging.getLogger("videocreator.transfer")

MUSE_VCX_BACKUP_KEY = "__MUSE_GATEWAY_BACKUP_JSON__"
MIN_VCX_PASSWORD_LEN = 8
SCRYPT_N_DEFAULT = 2**16
SCRYPT_R_DEFAULT = 8
SCRYPT_P_DEFAULT = 1
SCRYPT_N_LEGACY = 2**14


class ExportPasswordError(ValueError):
    """Raised when the export/import password is missing or invalid."""


def _derive_fernet_key(
    password: str,
    salt: bytes,
    *,
    n: int = SCRYPT_N_DEFAULT,
    r: int = SCRYPT_R_DEFAULT,
    p: int = SCRYPT_P_DEFAULT,
) -> bytes:
    if n < 2**14 or n > 2**20 or (n & (n - 1)) != 0 or r < 1 or r > 32 or p < 1 or p > 16:
        raise ValueError("Invalid scrypt KDF parameters in .vcx bundle")
    mem_needed = 128 * r * n
    raw_key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=max(64 * 1024 * 1024, mem_needed * 2),
        dklen=32,
    )
    return base64.urlsafe_b64encode(raw_key)


def export_config_bundle(
    paths: AppPaths,
    password: str,
    dest_vcx: Path,
    *,
    secrets_store: SecretsStore | None = None,
) -> Path:
    """Creates a password-encrypted `.vcx` archive containing encrypted `config.toml`, `app.db`, and secrets."""
    clean_pw = password.strip()
    if len(clean_pw) < MIN_VCX_PASSWORD_LEN:
        raise ExportPasswordError(f"Password must be at least {MIN_VCX_PASSWORD_LEN} characters")

    sec = secrets_store or SecretsStore(paths.secrets_file)
    secret_map: dict[str, str] = {}
    for k in sec.list_keys():
        val = sec.get(k)
        if val is not None:
            secret_map[k] = val

    cur_settings = load_settings(paths.config_file)
    if (
        cur_settings.muse_gateway.include_in_vcx_backup
        and cur_settings.muse_gateway.mode == "local_sidecar"
    ):
        try:
            gw_bkp = export_muse_gateway_backup(paths)
            if gw_bkp.get("files"):
                secret_map[MUSE_VCX_BACKUP_KEY] = json.dumps(gw_bkp, ensure_ascii=False)
        except (MuseGatewayError, PermissionError) as exc:
            logger.warning("Skipping Muse Gateway state in .vcx export: %s", exc)

    salt = os.urandom(16)
    fernet = Fernet(
        _derive_fernet_key(
            clean_pw, salt, n=SCRYPT_N_DEFAULT, r=SCRYPT_R_DEFAULT, p=SCRYPT_P_DEFAULT
        )
    )
    plaintext_bytes = json.dumps(secret_map, ensure_ascii=False).encode("utf-8")
    ciphertext = fernet.encrypt(plaintext_bytes)
    secrets_bundle = {
        "kdf": "scrypt",
        "kdf_params": {"n": SCRYPT_N_DEFAULT, "r": SCRYPT_R_DEFAULT, "p": SCRYPT_P_DEFAULT},
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
    }

    dest_vcx.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="vc-export-"))
    try:
        db_snapshot = tmp_dir / "app.db"
        if paths.db_file.exists():
            src_conn = sqlite3.connect(str(paths.db_file))
            dst_conn = sqlite3.connect(str(db_snapshot))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
                src_conn.close()

        if not paths.config_file.exists():
            save_settings(paths.config_file, load_settings(paths.config_file))

        with zipfile.ZipFile(dest_vcx, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("config.toml.enc", fernet.encrypt(paths.config_file.read_bytes()))
            if db_snapshot.exists():
                zf.writestr("app.db.enc", fernet.encrypt(db_snapshot.read_bytes()))
            zf.writestr("secrets.enc.json", json.dumps(secrets_bundle, indent=2))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return dest_vcx


MAX_VCX_TOTAL_BYTES = 512 * 1024 * 1024  # 512 MB ceiling for config + SQLite DB
MAX_SECRETS_MEMBER_BYTES = 4 * 1024 * 1024
ALLOWED_VCX_MEMBERS = frozenset(
    {"secrets.enc.json", "config.toml", "app.db", "config.toml.enc", "app.db.enc"}
)


def import_config_bundle(
    paths: AppPaths,
    source_vcx: Path,
    password: str,
    *,
    as_server: bool = False,
    secrets_store: SecretsStore | None = None,
) -> None:
    """Verifies password and validates config/DB schema BEFORE replacing `config.toml`, `app.db`, and secrets.

    Defaults `settings.role = 'client'` unless `as_server=True` (FR-OPS-03).
    """
    if not source_vcx.exists():
        raise FileNotFoundError(f"Export bundle not found: {source_vcx}")
    clean_pw = password.strip()
    if not clean_pw:
        raise ExportPasswordError("Password is required to import configuration")

    tmp_dir = Path(tempfile.mkdtemp(prefix="vc-import-"))
    try:
        try:
            with zipfile.ZipFile(source_vcx, "r") as zf:
                infos = zf.infolist()
                names = {info.filename for info in infos}
                if "secrets.enc.json" not in names:
                    raise ValueError("Archive is missing secrets.enc.json")
                unexpected = names - ALLOWED_VCX_MEMBERS
                if unexpected:
                    raise ValueError(f"Archive contains unexpected entries: {sorted(unexpected)}")
                total_uncompressed = sum(max(0, info.file_size) for info in infos)
                if total_uncompressed > MAX_VCX_TOTAL_BYTES:
                    raise ValueError("Archive exceeds maximum allowed size")
                sec_info = zf.getinfo("secrets.enc.json")
                if sec_info.file_size > MAX_SECRETS_MEMBER_BYTES:
                    raise ValueError("secrets.enc.json is unexpectedly large")

                # Verify password BEFORE extracting app.db or config.toml to disk
                try:
                    bundle_meta = json.loads(zf.read("secrets.enc.json").decode("utf-8"))
                    if not isinstance(bundle_meta, dict):
                        raise ValueError("Invalid secrets.enc.json structure")
                    salt = base64.b64decode(bundle_meta["salt_b64"])
                    ciphertext = base64.b64decode(bundle_meta["ciphertext_b64"])
                    kdf_params = bundle_meta.get("kdf_params")
                    if isinstance(kdf_params, dict):
                        kdf_n = int(kdf_params.get("n", SCRYPT_N_LEGACY))
                        kdf_r = int(kdf_params.get("r", SCRYPT_R_DEFAULT))
                        kdf_p = int(kdf_params.get("p", SCRYPT_P_DEFAULT))
                    else:
                        kdf_n, kdf_r, kdf_p = SCRYPT_N_LEGACY, SCRYPT_R_DEFAULT, SCRYPT_P_DEFAULT
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise ValueError("Malformed secrets.enc.json metadata in .vcx archive") from exc

                fernet = Fernet(_derive_fernet_key(clean_pw, salt, n=kdf_n, r=kdf_r, p=kdf_p))
                try:
                    decrypted_bytes = fernet.decrypt(ciphertext)
                except InvalidToken as exc:
                    raise ExportPasswordError("Sai mật khẩu giải mã file cấu hình (.vcx)") from exc

                secret_map: dict[str, str] = json.loads(decrypted_bytes.decode("utf-8"))
                if not isinstance(secret_map, dict):
                    raise ValueError("Decrypted secrets payload must be a JSON object")

                if "config.toml.enc" in names:
                    try:
                        (tmp_dir / "config.toml").write_bytes(
                            fernet.decrypt(zf.read("config.toml.enc"))
                        )
                    except InvalidToken as exc:
                        raise ExportPasswordError("Sai mật khẩu giải mã config.toml trong .vcx") from exc
                elif "config.toml" in names:
                    zf.extract("config.toml", path=tmp_dir)

                if "app.db.enc" in names:
                    try:
                        (tmp_dir / "app.db").write_bytes(fernet.decrypt(zf.read("app.db.enc")))
                    except InvalidToken as exc:
                        raise ExportPasswordError("Sai mật khẩu giải mã app.db trong .vcx") from exc
                elif "app.db" in names:
                    zf.extract("app.db", path=tmp_dir)
        except zipfile.BadZipFile as exc:
            raise ValueError("Invalid .vcx archive file") from exc

        # Validate imported config.toml BEFORE overwriting live config.toml, app.db, or secrets
        extracted_cfg = tmp_dir / "config.toml"
        validated_settings: Settings | None = None
        if extracted_cfg.exists():
            try:
                with extracted_cfg.open("rb") as cfg_fh:
                    raw_cfg = tomllib.load(cfg_fh)
                validated_settings = Settings.model_validate(raw_cfg)
            except (tomllib.TOMLDecodeError, ValidationError, OSError) as exc:
                raise ValueError(f"Tệp config.toml trong bản sao lưu .vcx không hợp lệ: {exc}") from exc
            # Reset untrusted local executable paths from imported bundles
            validated_settings.muse_gateway.sidecar.gateway_entry = ""

        # Validate archive DB schema version BEFORE overwriting config.toml, app.db, or secrets
        extracted_db = tmp_dir / "app.db"
        if extracted_db.exists():
            max_ver = max_supported_migration_version()
            probe_conn = sqlite3.connect(str(extracted_db))
            try:
                src_ver = get_user_version(probe_conn)
            finally:
                probe_conn.close()
            if src_ver > max_ver:
                raise ValueError(
                    f"Bản sao lưu .vcx thuộc phiên bản mới hơn (user_version={src_ver} > {max_ver}), không thể khôi phục."
                )

        # Password, config & schema verified! Pause queue during swap, then replace config.toml, app.db, and secrets
        if paths.db_file.exists():
            try:
                set_queue_paused(paths.db_file, True)
            except sqlite3.Error as exc:
                logger.debug("Could not mark pre-restore DB paused: %s", exc)

        settings = validated_settings if validated_settings is not None else load_settings(paths.config_file)
        settings.role = "server" if as_server else "client"
        save_settings(paths.config_file, settings)

        if extracted_db.exists():
            src_conn = sqlite3.connect(str(extracted_db))
            dst_conn = sqlite3.connect(str(paths.db_file))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
                src_conn.close()
            migrate(paths.db_file)
            recover_interrupted_jobs(paths.db_file)
            recover_stuck_studio_sessions(paths.db_file)
            from videocreator.api.v1.routes_system import clear_nav_counts_cache

            clear_nav_counts_cache()

        raw_muse_bkp = secret_map.pop(MUSE_VCX_BACKUP_KEY, None)
        sec = secrets_store or SecretsStore(paths.secrets_file)
        sec.replace_all({str(k): str(v) for k, v in secret_map.items()})
        if raw_muse_bkp and settings.muse_gateway.mode == "local_sidecar":
            try:
                restore_muse_gateway_backup(paths, json.loads(raw_muse_bkp))
            except (MuseGatewayError, PermissionError, ValueError) as exc:
                logger.warning("Could not restore Muse Gateway backup from .vcx: %s", exc)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
