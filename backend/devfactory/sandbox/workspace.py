"""Isolated per-task workspaces: a fresh local clone of the pristine checkout at the base commit.

The pristine checkout under ``repositories/`` is never modified; every task, mutant and probe
works in its own clone so all tasks start independently from the same verified commit.
"""

from __future__ import annotations

import shutil
import stat
from pathlib import Path

from devfactory.core.exceptions import ExecutionError
from devfactory.utils import proc
from devfactory.utils.paths import safe_id


def _rm_readonly(func, path, _exc):
    Path(path).chmod(stat.S_IWRITE)
    func(path)


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, onexc=_rm_readonly)


def git(args: list[str], cwd: Path, timeout: int = 300) -> proc.ProcResult:
    return proc.run(["git", "-c", "core.autocrlf=false", "-c", "advice.detachedHead=false", *args],
                    cwd=cwd, timeout=timeout)


def fresh_clone(pristine: Path, base_commit: str, dest_root: Path, name: str) -> Path:
    """Clone ``pristine`` into ``dest_root/name`` and check out ``base_commit`` (clean tree)."""
    safe_id(name)
    dest = dest_root / name
    remove_tree(dest)
    dest_root.mkdir(parents=True, exist_ok=True)
    r = proc.run(["git", "clone", "-q", "-c", "core.autocrlf=false", "--no-checkout",
                  str(pristine), str(dest)], timeout=300)
    if not r.ok:
        raise ExecutionError(f"git clone failed: {r.tail()}")
    r = git(["checkout", "-q", "--detach", base_commit], dest)
    if not r.ok:
        raise ExecutionError(f"git checkout {base_commit} failed: {r.tail()}")
    verify_clean(dest, base_commit)
    return dest


def head(path: Path) -> str:
    r = git(["rev-parse", "HEAD"], path)
    if not r.ok:
        raise ExecutionError(f"git rev-parse failed in {path}: {r.tail()}")
    return r.stdout.strip()


def verify_clean(path: Path, base_commit: str) -> None:
    h = head(path)
    if h != base_commit:
        raise ExecutionError(f"workspace HEAD {h} != base {base_commit}")
    st = git(["status", "--porcelain", "--untracked-files=all"], path)
    if st.stdout.strip():
        raise ExecutionError(f"workspace is not clean: {st.stdout[:500]}")


def reset_to_base(path: Path, base_commit: str) -> None:
    git(["reset", "-q", "--hard", base_commit], path)
    git(["clean", "-q", "-fdx"], path)


def diff(path: Path, exclude_tests: bool = False) -> str:
    git(["add", "-A", "-N"], path)
    args = ["diff", "--no-color", "--no-ext-diff", "--binary", "HEAD"]
    if exclude_tests:
        args += ["--", ".", ":(exclude)tests"]
    r = git(args, path)
    git(["reset", "-q"], path)
    return r.stdout


def apply_patch(path: Path, patch_text: str, patch_file: Path) -> proc.ProcResult:
    patch_file.parent.mkdir(parents=True, exist_ok=True)
    patch_file.write_text(patch_text, encoding="utf-8", newline="\n")
    check = git(["apply", "--check", "--whitespace=nowarn", str(patch_file)], path)
    if not check.ok:
        return check
    return git(["apply", "--whitespace=nowarn", str(patch_file)], path)


def changed_files(patch_text: str) -> list[str]:
    files = []
    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:].strip())
    return sorted(set(files))
