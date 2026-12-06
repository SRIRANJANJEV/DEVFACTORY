"""Module 7 - write Harbor 0.25 task folders from per-language templates (R4, R5, R9, R11, R12, R16)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from devfactory import __version__
from devfactory.adapters.base import TEMPLATES, RepoAdapter
from devfactory.models.contracts import HASH40, BuildResult, RepoSnapshot, TaskSpec

REQUIRED = [
    "instruction.md",
    "task.toml",
    "environment/Dockerfile",
    "solution/solve.sh",
    "solution/solution.patch",
    "tests/test.sh",
    "tests/grader.py",
    "tests/fail_to_pass.json",
    "tests/pass_to_pass.json",
]


def render_instruction(spec: TaskSpec, snapshot: RepoSnapshot) -> str:
    """The only file the evaluated agent sees: what to build, never how."""
    lines = [
        f"# {spec.title}",
        "",
        f"You are working in the `{snapshot.repo_id}` repository (checked out at `/app`, "
        f"release {snapshot.release_tag}).",
        "",
        "## Context",
        "",
        spec.context.strip(),
        "",
        "## Task",
        "",
        spec.problem_statement.strip(),
        "",
        "## Requirements",
        "",
        *[f"- {r}" for r in spec.requirements],
        "",
        "## Acceptance criteria",
        "",
        *[f"- **{ac.id}:** {ac.text}" for ac in spec.acceptance_criteria],
    ]
    if spec.behaviour:
        lines += ["", "## Expected behaviour", "", *[f"- {b}" for b in spec.behaviour]]
    if spec.edge_cases:
        lines += ["", "## Edge cases", "", *[f"- {e}" for e in spec.edge_cases]]
    if spec.constraints or spec.compatibility:
        lines += ["", "## Constraints", "", *[f"- {c}" for c in [*spec.constraints, *spec.compatibility]]]
    lines += [
        "",
        "## Notes",
        "",
        "- Keep all existing behaviour and the existing test suite passing.",
        "- Your work is checked by automated tests that are not part of the repository.",
        "",
    ]
    return "\n".join(lines)


def _toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_task_toml(spec: TaskSpec, snapshot: RepoSnapshot, run_id: str, origin: str) -> str:
    criteria = ", ".join(_toml_str(ac.id) for ac in spec.acceptance_criteria)
    return f"""schema_version = "1.4"
# Only the agent's working tree crosses into the separate verifier container.
artifacts = ["/app"]

[task]
name = {_toml_str("visionx/" + spec.task_id)}
version = "1.0.0"
description = {_toml_str(spec.title)}
keywords = ["devfactory", {_toml_str(snapshot.language)}, {_toml_str(str(spec.kind))}]

[metadata]
repository = {_toml_str(snapshot.repo_url)}
base_commit = {_toml_str(snapshot.base_commit)}
base_tag = {_toml_str(snapshot.release_tag)}
license = {_toml_str(snapshot.license)}
language = {_toml_str(snapshot.language)}
test_runner = {_toml_str(snapshot.test_runner)}
task_kind = {_toml_str(str(spec.kind))}
criteria = [{criteria}]
generator = {_toml_str("devfactory " + __version__)}
origin = {_toml_str(origin)}
run_id = {_toml_str(run_id)}
certificate = {_toml_str(f"evidence/{spec.task_id}/certificate.json")}
category = "software_engineering"

[verifier]
timeout_sec = 900.0
environment_mode = "separate"
network_mode = "no-network"

[agent]
timeout_sec = 3600.0
user = "agent"

[environment]
build_timeout_sec = 1800.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
workdir = "/app"
"""


def write_task_dir(task_dir: Path, spec: TaskSpec, snapshot: RepoSnapshot, adapter: RepoAdapter,
                   build: BuildResult, run_id: str, origin: str = "pipeline") -> Path:
    if not HASH40.match(snapshot.base_commit):
        raise ValueError("base_commit must be 40 hex chars")
    if task_dir.exists():
        shutil.rmtree(task_dir)
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir()
    (task_dir / "tests" / "feature").mkdir(parents=True)

    _w(task_dir / "instruction.md", spec.instruction_md or render_instruction(spec, snapshot))
    _w(task_dir / "task.toml", render_task_toml(spec, snapshot, run_id, origin))
    _w(task_dir / "environment" / "Dockerfile", adapter.render_dockerfile(snapshot))

    tdir = adapter.template_dir()
    _w(task_dir / "solution" / "solve.sh", (tdir / "solve.sh").read_text(encoding="utf-8"))
    _w(task_dir / "solution" / "solution.patch", build.patch)

    _w(task_dir / "tests" / "test.sh", (tdir / "test.sh").read_text(encoding="utf-8"))
    _w(task_dir / "tests" / "grader.py", (TEMPLATES / "shared" / "grader.py").read_text(encoding="utf-8"))
    _w(task_dir / "tests" / "df_report.py", (tdir / "df_report.py").read_text(encoding="utf-8"))
    _w(task_dir / "tests" / "fail_to_pass.json", json.dumps(build.suite.fail_to_pass, indent=1) + "\n")
    _w(task_dir / "tests" / "pass_to_pass.json", json.dumps(build.suite.pass_to_pass, indent=1) + "\n")
    _w(task_dir / "tests" / "criteria_map.json", json.dumps(build.suite.criteria_map, indent=1) + "\n")
    _w(task_dir / "tests" / "base_commit", snapshot.base_commit + "\n")
    _w(task_dir / "tests" / "feature_glob", adapter.feature_glob(spec.task_id) + "\n")
    for rel, content in build.suite.feature_files.items():
        _w(task_dir / "tests" / "feature" / Path(rel).name, content)
    return task_dir


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def validate_task_dir(task_dir: Path, expected_commit: str | None = None) -> list[str]:
    """Schema check of a task folder. Returns a list of problems (empty = valid)."""
    import tomllib

    problems = [f"missing {r}" for r in REQUIRED if not (task_dir / r).is_file()]
    if problems:
        return problems
    try:
        cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        return [f"task.toml invalid: {e}"]
    meta = cfg.get("metadata", {})
    bc = meta.get("base_commit", "")
    if not HASH40.match(bc):
        problems.append("metadata.base_commit is not a 40-character hex hash")
    if expected_commit and bc != expected_commit:
        problems.append(f"base_commit {bc} != verified {expected_commit}")
    for key in ("repository", "license", "base_tag", "task_kind"):
        if not meta.get(key):
            problems.append(f"metadata.{key} missing")
    if meta.get("task_kind") not in {"feature", "behaviour_change"}:
        problems.append("task_kind must be feature or behaviour_change")
    if cfg.get("verifier", {}).get("network_mode") != "no-network":
        problems.append("verifier.network_mode must be no-network")
    f2p = json.loads((task_dir / "tests/fail_to_pass.json").read_text(encoding="utf-8"))
    p2p = json.loads((task_dir / "tests/pass_to_pass.json").read_text(encoding="utf-8"))
    if not f2p:
        problems.append("fail_to_pass.json is empty")
    if not p2p:
        problems.append("pass_to_pass.json is empty")
    if set(f2p) & set(p2p):
        problems.append("fail_to_pass and pass_to_pass overlap")
    docker = (task_dir / "environment/Dockerfile").read_text(encoding="utf-8")
    if bc and bc not in docker:
        problems.append("Dockerfile does not check out base_commit")
    if re.search(r"^\s*(COPY|ADD)\s", docker, re.M):
        problems.append("Dockerfile must not COPY/ADD files (nothing is applied to the base repo)")
    if re.search(r"git\s+apply|patch\s+-p", docker):
        problems.append("Dockerfile applies a patch to the base repository")
    extra = [p.name for p in (task_dir / "environment").iterdir() if p.name != "Dockerfile"]
    if extra:
        problems.append(f"environment/ contains extra files visible to the build: {extra}")
    return problems
