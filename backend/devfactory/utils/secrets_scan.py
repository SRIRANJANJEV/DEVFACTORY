"""Scan generated artefacts for secret-looking strings before they are packaged (R16)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "openai_key": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "generic_assignment": re.compile(
        r"(?i)\b(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][A-Za-z0-9/+_\-]{16,}['\"]"
    ),
}

_FORBIDDEN_FILES = {".env", ".env.local", "credentials.json", "id_rsa", ".netrc"}


@dataclass
class SecretFinding:
    path: str
    kind: str
    line: int


def scan_text(text: str, path: str = "<text>") -> list[SecretFinding]:
    out: list[SecretFinding] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in PATTERNS.items():
            if pat.search(line):
                out.append(SecretFinding(path, kind, lineno))
    return out


def scan_tree(root: Path) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if p.name in _FORBIDDEN_FILES:
            findings.append(SecretFinding(rel, "forbidden_file", 0))
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(scan_text(text, rel))
    return findings
