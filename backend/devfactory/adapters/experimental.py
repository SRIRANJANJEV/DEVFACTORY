"""zod (pnpm + vitest) and jsoncpp (CMake + CTest) adapters - EXPERIMENTAL.

These contain the result parsers and environment templates, and the parsers are unit-tested on
synthetic runner output, but neither adapter has been run end to end against its repository
(no Docker, pnpm or CMake on the development machine). The pipeline refuses them unless
``allow_experimental_adapters`` is set, so DEVFACTORY never claims support it has not shown.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from devfactory.adapters.base import RepoAdapter, TestEnv
from devfactory.core.exceptions import ConfigurationError
from devfactory.models.contracts import RepoIntel, RepoSnapshot, RunResult


def parse_vitest_json(text: str) -> dict[str, str]:
    """vitest --reporter=json -> {"file > suite > test": outcome}."""
    data = json.loads(text)
    out: dict[str, str] = {}
    for f in data.get("testResults", []):
        fname = Path(f.get("name", "")).as_posix()
        for a in f.get("assertionResults", []):
            tid = f"{fname} > {' > '.join([*a.get('ancestorTitles', []), a.get('title', '')])}"
            status = a.get("status")
            out[tid] = {"passed": "passed", "failed": "failed", "skipped": "skipped",
                        "pending": "skipped", "todo": "skipped"}.get(status, "failed")
    return out


def parse_ctest_junit(text: str) -> dict[str, str]:
    """ctest --output-junit -> {test name: outcome}."""
    root = ET.fromstring(text)
    out: dict[str, str] = {}
    for case in root.iter("testcase"):
        name = case.get("name", "")
        status = case.get("status", "")
        if case.find("failure") is not None or case.find("error") is not None or status == "fail":
            out[name] = "failed"
        elif case.find("skipped") is not None or status in {"notrun", "disabled"}:
            out[name] = "skipped"
        else:
            out[name] = "passed"
    return out


class _Experimental(RepoAdapter):
    support_level = "experimental"

    def dependencies(self, checkout: Path) -> dict[str, str]:
        return {}

    def ensure_native_env(self, checkout: Path, env_root: Path) -> TestEnv:
        raise ConfigurationError(f"{self.repo_id} adapter is experimental and has no native env")

    def run_tests(self, runner, env, workspace, targets, report_path, label, timeout=None) -> RunResult:
        raise ConfigurationError(f"{self.repo_id} adapter is experimental: test execution untested")

    def analyze(self, snapshot: RepoSnapshot) -> RepoIntel:
        raise ConfigurationError(f"{self.repo_id} adapter is experimental: no intel analyser")


class ZodAdapter(_Experimental):
    repo_id = "colinhacks/zod"
    language = "typescript"
    framework = "vitest"
    test_runner = "vitest"
    template_name = "node_vitest"
    default_base_image = "node:22-bookworm-slim"

    def test_requirements(self, checkout: Path) -> list[str]:
        return []

    def feature_test_relpath(self, task_id: str) -> str:
        return f"packages/zod/src/v4/classic/tests/df-{task_id}.test.ts"

    def feature_glob(self, task_id: str) -> str:
        return f"df-{task_id}.test.ts"


class JsonCppAdapter(_Experimental):
    repo_id = "open-source-parsers/jsoncpp"
    language = "cpp"
    framework = "ctest"
    test_runner = "ctest"
    template_name = "cpp_ctest"
    default_base_image = "gcc:14-bookworm"

    def test_requirements(self, checkout: Path) -> list[str]:
        return []

    def feature_test_relpath(self, task_id: str) -> str:
        return f"src/test_lib_json/df_{task_id}.cpp"

    def feature_glob(self, task_id: str) -> str:
        return f"df_{task_id}.cpp"
