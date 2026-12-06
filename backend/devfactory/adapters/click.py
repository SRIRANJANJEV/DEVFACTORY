"""pallets/click adapter: Python, ``pip install -e .``, pytest. Support level: verified."""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

from devfactory.adapters.base import TEMPLATES, RepoAdapter, TestEnv, load_results_json
from devfactory.core.exceptions import ExecutionError, FailureClass
from devfactory.models.contracts import RepoIntel, RepoSnapshot, RunResult
from devfactory.sandbox.runner import Runner
from devfactory.utils import proc


def _locked_version(checkout: Path, package: str) -> str | None:
    lock = checkout / "uv.lock"
    if not lock.is_file():
        return None
    data = tomllib.loads(lock.read_text(encoding="utf-8"))
    for pkg in data.get("package", []):
        if pkg.get("name") == package:
            return pkg.get("version")
    return None


class PythonPytestAdapter(RepoAdapter):
    language = "python"
    framework = "pytest"
    test_runner = "pytest"
    template_name = "python_pytest"
    default_base_image = "python:3.12-slim-bookworm"
    src_dirs = ("src",)

    def dependencies(self, checkout: Path) -> dict[str, str]:
        py = tomllib.loads((checkout / "pyproject.toml").read_text(encoding="utf-8"))
        deps = {}
        for d in py.get("project", {}).get("dependencies", []):
            name = re.split(r"[<>=!~;\[ ]", d, maxsplit=1)[0]
            deps[name] = d
        deps["python"] = py.get("project", {}).get("requires-python", "")
        return deps

    def test_requirements(self, checkout: Path) -> list[str]:
        v = _locked_version(checkout, "pytest") or "8.3.5"
        return [f"pytest=={v}"]

    def ensure_native_env(self, checkout: Path, env_root: Path) -> TestEnv:
        env_dir = env_root / f"{self.repo_id.replace('/', '-')}-py312"
        py = env_dir / ("Scripts/python.exe" if (env_dir / "Scripts").exists() or _win() else "bin/python")
        # A venv whose base interpreter has disappeared still has Scripts/python.exe, so probe it.
        healthy = py.is_file() and proc.run([str(py), "-c", "import sys"], timeout=60).ok
        if not healthy:
            uv = proc.which("uv")
            if not uv:
                raise ExecutionError("uv is required to build the native test environment",
                                     failure_class=FailureClass.ENVIRONMENT)
            # Build from the interpreter running DEVFACTORY, so both environments share one base Python.
            r = proc.run([uv, "venv", "-q", "--clear", "--python", sys.executable, str(env_dir)],
                         timeout=600, scrub=False)
            if not r.ok:
                raise ExecutionError(f"uv venv failed: {r.tail()}")
            py = env_dir / ("Scripts/python.exe" if _win() else "bin/python")
        r = proc.run([proc.which("uv") or "uv", "pip", "install", "-q", "--python", str(py),
                      "-e", str(checkout), *self.test_requirements(checkout)], timeout=900, scrub=False)
        if not r.ok:
            raise ExecutionError(f"dependency install failed: {r.tail()}")
        ver = proc.run([str(py), "-c", "import sys,pytest;print(sys.version.split()[0], pytest.__version__)"])
        return TestEnv(kind="native", python=str(py), info={"versions": ver.stdout.strip()})

    def run_tests(self, runner: Runner, env: TestEnv, workspace: Path, targets, report_path: Path,
                  label: str, timeout=None, extra_args: list[str] | None = None) -> RunResult:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.unlink(missing_ok=True)
        plugin_dir = TEMPLATES / "python_pytest"
        sep = ";" if _win() and env.kind == "native" else ":"
        pythonpath = sep.join([str(plugin_dir), *(str(workspace / d) for d in self.src_dirs)])
        python = env.python if env.kind == "native" else "python"
        args = [python, "-m", "pytest", *(targets or ["tests"]), "-p", "df_report",
                "-p", "no:cacheprovider", "-q", "--tb=line", "--df-report", str(report_path), *(extra_args or [])]
        r = runner.run(args, cwd=workspace, env={"PYTHONPATH": pythonpath, "PYTHONHASHSEED": "0"},
                       timeout=timeout)
        res = load_results_json(report_path, label, r.returncode, r.tail(), r.duration_sec)
        if r.timed_out:
            res.crashed = True
            res.log_tail = "TIMEOUT\n" + res.log_tail
        return res

    def feature_test_relpath(self, task_id: str) -> str:
        return f"tests/{self.feature_glob(task_id)}"

    def feature_glob(self, task_id: str) -> str:
        stem = task_id.replace("-", "_")
        return f"test_{stem if stem.startswith('df_') else 'df_' + stem}.py"

    def analyze(self, snapshot: RepoSnapshot) -> RepoIntel:
        from devfactory.modules.intel.python_intel import analyze_python_repo

        return analyze_python_repo(snapshot, self.src_dirs)


class ClickAdapter(PythonPytestAdapter):
    repo_id = "pallets/click"
    support_level = "verified"


def _win() -> bool:
    import os

    return os.name == "nt"
