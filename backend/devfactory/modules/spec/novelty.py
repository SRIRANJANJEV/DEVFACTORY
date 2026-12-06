"""Cheap pre-build novelty screen (before tokens are spent on tests and patches).

The decisive novelty evidence is execution-based (feature tests must fail on upstream HEAD,
see proof.taskproof.novelty). This screen only rejects candidates whose proposed new public
names already exist in the base release or upstream default branch.
"""

from __future__ import annotations

import re
from pathlib import Path

from devfactory.sandbox import workspace as ws


def existing_names(pristine: Path, names: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for name in names:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{2,60}", name):
            continue
        found = []
        for ref in ("HEAD", "origin/HEAD"):
            r = ws.git(["grep", "-n", "-w", "-e", f"class {name}", "-e", f"def {name}", ref, "--", "src"],
                       pristine, timeout=60)
            if r.stdout.strip():
                found.append(ref)
        if found:
            hits[name] = found
    return hits
