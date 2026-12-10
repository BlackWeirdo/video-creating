"""Windows Job Object child-process lifecycle and stuck desktop instance recovery."""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from videocreator.desktop import JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
from videocreator.desktop.single_instance import SingleInstanceLock

_WINDOWS_JOB_HANDLE: Any = None


def kill_children_with_this_process() -> None:
    """Binds this process to a Windows Job Object with KILL_ON_JOB_CLOSE so child processes end with it."""
    global _WINDOWS_JOB_HANDLE
    if os.name != "nt" or _WINDOWS_JOB_HANDLE is not None:
        return
    try:
        from ctypes import wintypes

        class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", _IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: CreateJobObjectW failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: SetInformationJobObject failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            print(
                f"Warning: AssignProcessToJobObject failed (winerr={err}); child processes may outlive exit.",
                file=sys.stderr,
            )
            return

        _WINDOWS_JOB_HANDLE = job
    except Exception as exc:
        print(
            f"Warning: Could not attach Windows Job Object ({exc}); child processes may outlive exit.",
            file=sys.stderr,
        )


def pid_runs_this_python(pid: int) -> bool:
    """True only if `pid` is a python(w).exe from the same interpreter folder as this process."""
    if os.name != "nt" or pid <= 0:
        return False
    try:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return False
            image = Path(buf.value)
        finally:
            kernel32.CloseHandle(handle)
        # A venv's Scripts\python.exe is a launcher; the process that runs is the base interpreter.
        own_dirs = {
            Path(exe).resolve().parent
            for exe in (sys.executable, getattr(sys, "_base_executable", None))
            if exe
        }
        return (
            image.name.lower() in ("python.exe", "pythonw.exe")
            and image.resolve().parent in own_dirs
        )
    except Exception:
        return False


def reclaim_zombie_desktop_instance(
    instance_info_path: Path, lock: SingleInstanceLock
) -> bool:
    """If a previous desktop `pythonw.exe` lost its window (pywebview WinForms close hang)
    but still holds the mutex, terminate it and acquire the lock for a fresh desktop window."""
    if os.name != "nt" or not instance_info_path.is_file():
        return False
    try:
        saved = json.loads(instance_info_path.read_text(encoding="utf-8"))
        if str(saved.get("mode") or "desktop") != "desktop":
            return False
        old_pid = int(saved.get("pid") or 0)
    except (OSError, ValueError, TypeError):
        return False
    # A stale file may name a PID that now belongs to an unrelated program; never kill that.
    if old_pid <= 0 or old_pid == os.getpid() or not pid_runs_this_python(old_pid):
        return False
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["taskkill", "/PID", str(old_pid), "/T", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
        check=False,
    )
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if lock.acquire():
            instance_info_path.unlink(missing_ok=True)
            return True
        time.sleep(0.15)
    return False


__all__ = [
    "kill_children_with_this_process",
    "pid_runs_this_python",
    "reclaim_zombie_desktop_instance",
]
