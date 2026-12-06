"""Repository adapter contract: everything language-specific lives behind this interface."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from devfactory.models.contracts import RepoIntel, RepoSnapshot, RunResult
from devfactory.sandbox.runner import Runner
from devfactory.utils.paths import resource_path

TEMPLATES = resource_path("backend", "devfactory", "templates")

LICENSE_SIGNATURES = [
    ("BSD-3-Clause", re.compile(r"Redistribution and use in source and binary forms.*Neither the name", re.S)),
    ("MIT", re.compile(r"Permission is hereby granted, free of charge", re.S)),
    ("Apache-2.0", re.compile(r"Apache License,?\s+Version 2\.0", re.S)),
]


def detect_license(checkout: Path) -> tuple[str, str | None]:
    """Read the licence from the repository instead of assuming it."""
    for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "LICENCE", "COPYING"):
        p = checkout / name
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace")
            if "Public Domain" in text and "MIT" in text:
                return "MIT OR Public-Domain", name  # jsoncpp dual licence
            for spdx, pat in LICENSE_SIGNATURES:
                if pat.search(text):
                    return spdx, name
            return "UNKNOWN (see " + name + ")", name
    return "UNKNOWN", None


@dataclass
class TestEnv:
    """A prepared native or container environment able to run the repo's tests."""

    kind: str  # native | docker
    python: str | None = None
    image: str | None = None
    info: dict = field(default_factory=dict)


class RepoAdapter(ABC):
    repo_id: str
    language: str
    framework: str
    test_runner: str
    support_level: str  # "verified" (tested end to end) or "experimental"
    template_name: str
    default_base_image: str

    # ---------- environment
    @abstractmethod
    def dependencies(self, checkout: Path) -> dict[str, str]: ...

    @abstractmethod
    def test_requirements(self, checkout: Path) -> list[str]: ...

    @abstractmethod
    def ensure_native_env(self, checkout: Path, env_root: Path) -> TestEnv: ...

    # ---------- tests
    @abstractmethod
    def run_tests(self, runner: Runner, env: TestEnv, workspace: Path, targets: list[str] | None,
                  report_path: Path, label: str, timeout: int | None = None) -> RunResult: ...

    @abstractmethod
    def feature_test_relpath(self, task_id: str) -> str: ...

    @abstractmethod
    def feature_glob(self, task_id: str) -> str: ...

    # ---------- intel / packaging
    @abstractmethod
    def analyze(self, snapshot: RepoSnapshot) -> RepoIntel: ...

    def template_dir(self) -> Path:
        return TEMPLATES / self.template_name

    def render_dockerfile(self, snapshot: RepoSnapshot, base_image: str | None = None) -> str:
        tmpl = (self.template_dir() / "Dockerfile.tmpl").read_text(encoding="utf-8")
        return tmpl.format(
            repo_id=self.repo_id,
            base_image=base_image or snapshot.environment_image_digest or self.default_base_image,
            repo_url=snapshot.repo_url,
            base_commit=snapshot.base_commit,
            test_requirements=" ".join(self.test_requirements(Path(snapshot.checkout_path))),
        )


def load_results_json(path: Path, label: str, exit_code: int, log_tail: str,
                      duration: float) -> RunResult:
    if not path.is_file():
        return RunResult(label=label, outcomes={}, exit_code=exit_code, crashed=True,
                         log_tail=log_tail[-4000:], duration_sec=duration)
    data = json.loads(path.read_text(encoding="utf-8"))
    return RunResult(
        label=label,
        outcomes=data.get("outcomes", {}),
        exit_code=exit_code,
        collect_errors=data.get("collect_errors", []),
        log_tail=log_tail[-4000:],
        duration_sec=duration,
    )
