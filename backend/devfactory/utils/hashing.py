"""Stable hashing for cassettes, fingerprints and determinism checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_json(obj) -> str:
    return sha256_text(canonical_json(obj))


_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", ".venv"}


def tree_hash(root: Path, *, normalize_newlines: bool = True) -> str:
    """Hash a directory's relative paths and contents (order independent of filesystem)."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*"), key=lambda x: x.relative_to(root).as_posix()):
        if any(part in _SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        data = p.read_bytes()
        if normalize_newlines:
            data = data.replace(b"\r\n", b"\n")
        h.update(rel.encode())
        h.update(b"\0")
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()
