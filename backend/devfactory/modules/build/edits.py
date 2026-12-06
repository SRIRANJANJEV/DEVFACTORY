"""Apply search/replace edits (the format the LLM and variant files use) inside a workspace."""

from __future__ import annotations

from pathlib import Path

from devfactory.core.exceptions import CandidateRejected, FailureClass
from devfactory.models.contracts import FileEdit
from devfactory.utils.paths import safe_join

PROTECTED_PREFIXES = (".git/", ".github/")


def apply_edits(workspace: Path, edits: list[FileEdit], *, allow_tests: bool = False) -> list[str]:
    """Apply edits in order. ``search == ""`` means create or overwrite the whole file.

    Each non-empty ``search`` must occur exactly once in the current file content.
    """
    touched: list[str] = []
    for e in edits:
        rel = e.path.replace("\\", "/").removeprefix("./")
        if rel.startswith(PROTECTED_PREFIXES):
            raise CandidateRejected(f"edit targets protected path {rel}", failure_class=FailureClass.SECURITY)
        if not allow_tests and (rel.startswith("tests/") or "/tests/" in rel):
            raise CandidateRejected(f"solution may not modify tests: {rel}",
                                    failure_class=FailureClass.REFERENCE_SOLUTION)
        target = safe_join(workspace, rel)
        if e.search == "":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(e.replace, encoding="utf-8", newline="\n")
        else:
            if not target.is_file():
                raise CandidateRejected(f"edit target does not exist: {rel}",
                                        failure_class=FailureClass.REFERENCE_SOLUTION)
            text = target.read_text(encoding="utf-8")
            count = text.count(e.search)
            if count != 1:
                raise CandidateRejected(
                    f"search block must occur exactly once in {rel} (found {count})",
                    failure_class=FailureClass.REFERENCE_SOLUTION,
                )
            target.write_text(text.replace(e.search, e.replace, 1), encoding="utf-8", newline="\n")
        touched.append(rel)
    return sorted(set(touched))
