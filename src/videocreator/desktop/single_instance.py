"""Single-instance OS mutex / flock guard per data directory (FR-OPS-08)."""
from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path

from videocreator.desktop import ERROR_ALREADY_EXISTS


class SingleInstanceLock:
    """Ensures only one Video Creator instance runs per data directory (FR-OPS-08)."""

    def __init__(self, lock_file: Path, mutex_name: str | None = None) -> None:
        self.lock_file = lock_file
        if mutex_name is None:
            digest = hashlib.sha256(str(lock_file.resolve()).lower().encode("utf-8")).hexdigest()[:16]
            self.mutex_name = f"Local\\VideoCreatorAppMutex_{digest}"
        else:
            self.mutex_name = mutex_name
        self._mutex_handle: int | None = None
        self._fd: int | None = None

    def acquire(self) -> bool:
        if os.name == "nt":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_bool
            handle = kernel32.CreateMutexW(None, False, self.mutex_name)
            if not handle:
                return False
            last_err = ctypes.get_last_error()  # type: ignore[attr-defined]
            if last_err == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(ctypes.c_void_p(handle))
                return False
            self._mutex_handle = int(handle)
            return True

        import fcntl

        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.lock_file), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if os.name == "nt" and self._mutex_handle is not None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_bool
            kernel32.CloseHandle(ctypes.c_void_p(self._mutex_handle))
            self._mutex_handle = None
        elif self._fd is not None:
            try:
                import fcntl

                fcntl.flock(self._fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(self._fd)
            self._fd = None


__all__ = ["SingleInstanceLock"]
