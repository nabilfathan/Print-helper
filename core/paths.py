"""Path resolution and session_temp cleanup helpers (dev & PyInstaller compatible)."""

import os
import shutil
import sys
from typing import List, Optional, Tuple


def get_base_dir() -> str:
    """Return the writable application root directory."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_bundle_dir() -> str:
    """Return the bundled resource root (_MEIPASS when frozen, else project root)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return os.path.abspath(meipass)
    return get_base_dir()


def get_resource_path(rel_path: str) -> str:
    """Resolve a bundled read-only resource relative path."""
    return os.path.join(get_bundle_dir(), rel_path)


def get_sumatra_path() -> Optional[str]:
    """Locate SumatraPDF.exe in bundled or base bin/ directory."""
    candidates = [
        get_resource_path(os.path.join("bin", "SumatraPDF.exe")),
        os.path.join(get_base_dir(), "bin", "SumatraPDF.exe"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def get_session_temp_dir() -> str:
    """Return the session_temp directory path, creating it if needed."""
    temp_dir = os.path.join(get_base_dir(), "session_temp")
    os.makedirs(temp_dir, exist_ok=True)
    return temp_dir


def clear_session_temp(extra_files: Optional[List[str]] = None) -> Tuple[int, List[str]]:
    """Permanently delete everything inside session_temp/ and optional source files.

    Returns (removed_count, error_messages).
    """
    removed = 0
    errors: List[str] = []
    temp_dir = get_session_temp_dir()

    for entry in os.listdir(temp_dir):
        target = os.path.join(temp_dir, entry)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                for root_dir, _, files in os.walk(target):
                    removed += len(files)
                shutil.rmtree(target)
            else:
                os.remove(target)
                removed += 1
        except OSError as exc:
            errors.append(f"{target}: {exc}")

    if extra_files:
        seen = set()
        for fpath in extra_files:
            if not fpath:
                continue
            norm = os.path.abspath(fpath)
            if norm in seen or not os.path.isfile(norm):
                continue
            seen.add(norm)
            try:
                os.remove(norm)
                removed += 1
            except OSError as exc:
                errors.append(f"{norm}: {exc}")

    return removed, errors
