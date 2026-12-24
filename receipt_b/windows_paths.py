"""Temporary per-process ASCII aliases for Paddle's Windows C++ filesystem APIs."""

import atexit
import ctypes
import os
import subprocess
import threading
from pathlib import Path

# The service workspace owns its models; installed wheels live in site-packages.
ROOT = Path.cwd().resolve()
_mapping = None
_mutex = threading.RLock()


def _query_drive(letter):
    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.QueryDosDeviceW(letter + ":", buffer, len(buffer)):
        return buffer.value
    return None


def _mapping_matches(letter):
    target = _query_drive(letter)
    return target is not None and target.removeprefix("\\??\\").casefold() == str(ROOT).casefold()


def _subst():
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "subst.exe")


def _cleanup():
    global _mapping
    with _mutex:
        if os.name == "nt" and _mapping and _mapping_matches(_mapping):
            # /D removes only this exact DOS alias; no files are removed or moved.
            subprocess.run([_subst(), _mapping + ":", "/D"], capture_output=True)
        _mapping = None


atexit.register(_cleanup)


def native_path(path):
    """Return the same local file through an ASCII drive when under this project."""
    global _mapping
    path = Path(path).resolve()
    if os.name != "nt" or str(path).isascii():
        return path.as_posix()
    try:
        relative = path.relative_to(ROOT)
    except ValueError as error:
        raise ValueError("Paddle native paths with non-ASCII characters must be inside this project, or use an ASCII model/data location.") from error
    with _mutex:
        if not _mapping or not _mapping_matches(_mapping):
            _mapping = None
            for letter in "ZYXWVUTSRQP":
                if _query_drive(letter) is not None:
                    continue
                result = subprocess.run([_subst(), letter + ":", str(ROOT)], capture_output=True)
                if result.returncode == 0 and _mapping_matches(letter):
                    _mapping = letter
                    break
            if not _mapping:
                raise RuntimeError("No free temporary drive letter P..Z is available for Paddle's native path compatibility.")
        suffix = relative.as_posix()
        return _mapping + ":/" + (suffix if suffix != "." else "")
