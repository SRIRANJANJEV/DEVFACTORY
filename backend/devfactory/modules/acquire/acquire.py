"""Module 1 - repository acquisition and verification (R2, R3, R4, R5)."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

from devfactory.adapters import get_adapter
from devfactory.adapters.base import TestEnv, detect_license
from devfactory.config import ALLOWED_REPOSITORIES, Settings
from devfactory.core.exceptions import (
    ConfigurationError,
    ExecutionError,
    FailureClass,
    SecurityError,
)
from devfactory.models.contracts import RepoSnapshot, TestRunSummary
from devfactory.sandbox.image_digest import resolve_digest
from devfactory.sandbox.runner import NativeRunner, ResourceLimits
from devfactory.sandbox.workspace import git
from devfactory.utils import proc

STABLE_TAG = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def validate_repo_url(url: str) -> str:
    """Return the allow-listed repo id for ``url`` or raise SecurityError."""
    if not isinstance(url, str) or len(url) > 200:
        raise SecurityError("repository URL missing or too long")
    u = urlparse(url.strip())
    if u.scheme != "https" or u.netloc.lower() != "github.com":
        raise SecurityError(f"only https://github.com URLs are accepted, got {url!r}")
    if u.username or u.password or u.query or u.fragment or u.port:
        raise SecurityError("repository URL must not contain credentials, query, fragment or port")
    path = u.path.strip("/").removesuffix(".git")
    if path.lower() not in {k.lower() for k in ALLOWED_REPOSITORIES}:
        raise SecurityError(f"{path!r} is not on the allow-list: {sorted(ALLOWED_REPOSITORIES)}")
    return next(k for k in ALLOWED_REPOSITORIES if k.lower() == path.lower())


def _version_key(tag: str) -> tuple[int, int, int]:
    m = STABLE_TAG.match(tag)
    assert m
    return int(m[1]), int(m[2]), int(m[3])


def pick_release_tag(checkout: Path, requested: str | None = None) -> str:
    tags = [t.strip() for t in git(["tag", "--list"], checkout).stdout.splitlines() if t.strip()]
    if requested:
        if requested not in tags:
            raise ConfigurationError(f"release tag {requested!r} not found")
        return requested
    stable = [t for t in tags if STABLE_TAG.match(t)]
    if not stable:
        raise ConfigurationError("no stable release tags found")
    return max(stable, key=_version_key)


def clone_or_update(repo_id: str, settings: Settings) -> Path:
    dest = settings.repositories_dir / repo_id.split("/")[1]
    url = ALLOWED_REPOSITORIES[repo_id] + ".git"
    if not (dest / ".git").is_dir():
        settings.repositories_dir.mkdir(parents=True, exist_ok=True)
        r = proc.run(["git", "clone", "-q", "-c", "core.autocrlf=false", url, str(dest)], timeout=900)
        if not r.ok:
            raise ExecutionError(f"clone failed: {r.tail()}", failure_class=FailureClass.ENVIRONMENT)
    else:
        git(["fetch", "-q", "--tags", "origin"], dest, timeout=600)
    remote = git(["remote", "get-url", "origin"], dest).stdout.strip().removesuffix(".git")
    if validate_repo_url(remote) != repo_id:
        raise SecurityError(f"pristine checkout remote {remote} does not match {repo_id}")
    return dest


def run_baseline(adapter, env: TestEnv, checkout: Path, settings: Settings, out_dir: Path) -> TestRunSummary:
    runner = NativeRunner([settings.root], ResourceLimits(timeout_sec=settings.exec_timeout_sec))
    report = out_dir / "baseline_results.json"
    res = adapter.run_tests(runner, env, checkout, None, report, "baseline")
    # running tests must not dirty the pristine checkout
    st = git(["status", "--porcelain", "--untracked-files=all"], checkout).stdout.strip()
    if st:
        raise ExecutionError(f"baseline run modified the pristine checkout: {st[:300]}")
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    for o in res.outcomes.values():
        if o == "passed":
            counts["passed"] += 1
        elif o in {"skipped", "xfailed"}:
            counts["skipped"] += 1
        elif o == "error":
            counts["errors"] += 1
        else:
            counts["failed"] += 1
    return TestRunSummary(runner=adapter.test_runner, command=["pytest", "tests"], exit_code=res.exit_code,
                          duration_sec=round(res.duration_sec, 2), report_path=str(report),
                          environment=env.kind, **counts)


def acquire(repo_url: str, settings: Settings, out_dir: Path, release_tag: str | None = None,
            run_tests: bool = True, log=print) -> tuple[RepoSnapshot, TestEnv]:
    repo_id = validate_repo_url(repo_url)
    adapter = get_adapter(repo_id, settings.allow_experimental_adapters)
    log(f"acquire: cloning/updating {repo_id}")
    checkout = clone_or_update(repo_id, settings)
    tag = pick_release_tag(checkout, release_tag)
    commit = git(["rev-list", "-n", "1", tag], checkout).stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ExecutionError(f"could not resolve {tag} to a full commit hash")
    r = git(["checkout", "-q", "--detach", commit], checkout)
    if not r.ok:
        raise ExecutionError(f"checkout failed: {r.tail()}")
    if git(["status", "--porcelain", "--untracked-files=all"], checkout).stdout.strip():
        raise ExecutionError("pristine checkout is not clean; refusing to use it")
    reachable = git(["tag", "--contains", commit], checkout).stdout.split()
    if tag not in reachable:
        raise ExecutionError(f"{commit} is not reachable from {tag}")
    tree = git(["rev-parse", f"{commit}^{{tree}}"], checkout).stdout.strip()
    lic, lic_file = detect_license(checkout)
    log(f"acquire: {tag} -> {commit} licence={lic}")

    env = adapter.ensure_native_env(checkout, settings.workspace_dir / "envs")
    baseline = None
    if run_tests:
        log("acquire: running baseline suite")
        baseline = run_baseline(adapter, env, checkout, settings, out_dir)
        if baseline.failed or baseline.errors or baseline.passed == 0:
            raise ExecutionError(
                f"baseline suite is not green at {tag}: {baseline.failed} failed, {baseline.errors} errors",
                failure_class=FailureClass.ENVIRONMENT,
            )
    snap = RepoSnapshot(
        repo_url=ALLOWED_REPOSITORIES[repo_id],
        repo_id=repo_id,
        release_tag=tag,
        base_commit=commit,
        license=lic,
        license_file=lic_file,
        language=adapter.language,
        framework=adapter.framework,
        test_runner=adapter.test_runner,
        dependencies=adapter.dependencies(checkout),
        baseline=baseline,
        clean_tree_fingerprint=tree,
        environment_image_digest=resolve_digest(adapter.default_base_image),
        checkout_path=str(checkout),
    )
    return snap, env
