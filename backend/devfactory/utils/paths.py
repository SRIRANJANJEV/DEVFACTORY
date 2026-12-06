"""Path-safety helpers: generated or user-supplied relative paths must stay inside a root."""

from __future__ import annotations

import re
import sys
from pathlib import Path, PurePosixPath

from devfactory.core.exceptions import SecurityError

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")


def _resource_base() -> Path:
    """Return the base directory for read-only application resources.

    In a frozen build (PyInstaller), resources are under sys._MEIPASS/app/.
    In development, this is the project root.
    """
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "app"
    return Path(__file__).resolve().parents[3]


def resource_path(*parts: str) -> Path:
    """Get the path to a bundled read-only resource.

    Works in both frozen builds and development.
    Example: resource_path("frontend", "dist", "index.html")
    """
    return _resource_base() / Path(*parts)


def safe_join(root: Path, relative: str) -> Path:
    """Join ``relative`` onto ``root`` and refuse anything that escapes it."""
    if not relative or "\x00" in relative:
        raise SecurityError(f"empty or invalid path: {relative!r}")
    pp = PurePosixPath(relative.replace("\\", "/"))
    if pp.is_absolute() or re.match(r"^[A-Za-z]:", relative) or ".." in pp.parts:
        raise SecurityError(f"path escapes workspace: {relative!r}")
    target = (root / Path(*pp.parts)).resolve()
    root_r = root.resolve()
    if target != root_r and root_r not in target.parents:
        raise SecurityError(f"path escapes workspace: {relative!r}")
    return target


def safe_id(value: str) -> str:
    """Validate identifiers used as directory names (run ids, task ids)."""
    if not _ID_RE.match(value or ""):
        raise SecurityError(f"invalid identifier: {value!r}")
    return value
