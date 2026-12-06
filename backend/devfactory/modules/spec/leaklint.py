"""leaklint - make sure the evaluated agent can learn nothing it should not (R12).

Checks the instruction against the solution patch and hidden tests, the Dockerfile against
copying solution/tests, and the whole package against secrets. The *enforcement* is
structural: Harbor copies ``tests/`` only at verification and ``solution/`` only for the
oracle agent, and the environment image is built from a Dockerfile that copies nothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from devfactory.utils.secrets_scan import scan_tree

MIN_LEAK_LINE = 24


def instruction_leaks(instruction: str, patch: str, feature_tests: dict[str, str] | None = None) -> list[str]:
    problems = []
    norm_instr = re.sub(r"\s+", " ", instruction)
    for line in patch.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        code = line[1:].strip()
        if len(code) < MIN_LEAK_LINE or code.startswith(("#", '"""', "'''")):
            continue
        if re.sub(r"\s+", " ", code) in norm_instr:
            problems.append(f"instruction contains solution line: {code[:60]!r}")
    if re.search(r"```(?:python|py|ts|typescript|cpp|c\+\+)?\s*\n(?:.*\n){8,}?```", instruction):
        problems.append("instruction contains a long code block (possible solution)")
    for content in (feature_tests or {}).values():
        for name in re.findall(r"def (test_\w+)", content):
            if name in instruction:
                problems.append(f"instruction names hidden test {name}")
    for word in ("fail_to_pass", "pass_to_pass", "solution.patch", "/solution", "/tests/"):
        if word in instruction:
            problems.append(f"instruction mentions private path/metadata {word!r}")
    return problems


def leaklint(task_dir: Path, patch: str) -> list[str]:
    problems: list[str] = []
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    feature = {p.name: p.read_text(encoding="utf-8") for p in (task_dir / "tests" / "feature").glob("*")}
    problems += instruction_leaks(instruction, patch, feature)
    docker = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    if re.search(r"^\s*(COPY|ADD)\b.*\b(solution|tests)\b", docker, re.M | re.I):
        problems.append("Dockerfile copies solution/ or tests/ into the agent image")
    for f in scan_tree(task_dir):
        problems.append(f"secret-like content: {f.path}:{f.line} ({f.kind})")
    toml = (task_dir / "task.toml").read_text(encoding="utf-8")
    if "solution.patch" in toml:
        problems.append("task.toml references the solution")
    for name in ("fail_to_pass.json", "pass_to_pass.json"):
        p = task_dir / "tests" / name
        if p.is_file() and not isinstance(json.loads(p.read_text(encoding="utf-8")), list):
            problems.append(f"{name} is not a JSON list")
    return problems
