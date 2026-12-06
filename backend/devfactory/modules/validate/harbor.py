"""Module 8 - Harbor 0.25.x validation: version gate, ``harbor lint``, nop and oracle runs.

A result is only ``passed`` when Harbor actually ran and wrote the expected reward.
When Docker is unavailable the run is recorded as a ``docker_failure`` - never as success.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path

from devfactory.core.exceptions import FailureClass
from devfactory.models.contracts import HarborResult
from devfactory.sandbox.runner import docker_available
from devfactory.utils import proc

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def harbor_executable() -> str | None:
    exe = Path(sys.executable).parent / ("harbor.exe" if sys.platform == "win32" else "harbor")
    if exe.is_file():
        return str(exe)
    return shutil.which("harbor")


def harbor_version() -> str | None:
    exe = harbor_executable()
    if not exe:
        return None
    r = proc.run([exe, "--version"], timeout=60, scrub=False, env={"PYTHONIOENCODING": "utf-8"})
    m = re.search(r"\d+\.\d+\.\d+\S*", r.stdout + r.stderr)
    return m.group(0) if m else None


def version_ok(version: str | None) -> bool:
    return bool(version and re.match(r"^0\.25\.", version))


def lint(task_dir: Path) -> dict:
    exe = harbor_executable()
    if not exe:
        return {"ran": False, "ok": False, "findings": [], "error": "harbor not installed"}
    r = proc.run([exe, "lint", str(task_dir), "--json"], timeout=120, scrub=False,
                 env={"PYTHONIOENCODING": "utf-8", "COLUMNS": "200"})
    out = r.stdout.strip()
    try:
        findings = json.loads(out[out.index("["):]) if "[" in out else []
    except ValueError:
        findings = []
    return {"ran": True, "ok": r.returncode == 0 and not findings, "exit_code": r.returncode,
            "findings": findings, "command": ["harbor", "lint", str(task_dir), "--json"],
            "output_tail": (r.stdout + r.stderr)[-2000:]}


def build_command(task_dir: Path, agent: str, jobs_dir: Path, job_name: str) -> list[str]:
    return ["harbor", "run", "--path", str(task_dir), "--agent", agent,
            "--jobs-dir", str(jobs_dir), "--job-name", job_name, "--n-concurrent", "1"]


def parse_job(job_dir: Path) -> tuple[float | None, str]:
    rewards = sorted(job_dir.rglob("verifier/reward.txt"))
    if rewards:
        text = rewards[0].read_text(encoding="utf-8").strip()
        try:
            return float(text), str(rewards[0])
        except ValueError:
            return None, f"unparseable reward {text!r}"
    rj = sorted(job_dir.rglob("verifier/reward.json"))
    if rj:
        data = json.loads(rj[0].read_text(encoding="utf-8"))
        if isinstance(data, dict) and "reward" in data:
            return float(data["reward"]), str(rj[0])
    exc = sorted(job_dir.rglob("exception.txt"))
    return None, exc[0].read_text(encoding="utf-8", errors="replace")[-1500:] if exc else "no reward file"


def run_agent(task_dir: Path, agent: str, jobs_dir: Path, task_id: str, retries: int = 2) -> HarborResult:
    version = harbor_version()
    job_name = f"{task_id}-{agent}"
    cmd = build_command(task_dir, agent, jobs_dir, job_name)
    base = dict(task_id=task_id, agent=agent, command=cmd, harbor_version=version,
                expected=EXPECTED[agent], executor="harbor")
    if not version_ok(version):
        return HarborResult(**base, job_dir=None, exit_code=None, reward=None, passed=False,
                            failure_class=str(FailureClass.HARBOR),
                            detail=f"Harbor 0.25.x required, found {version!r}")
    ok, info = docker_available()
    if not ok:
        return HarborResult(**base, job_dir=None, exit_code=None, reward=None, passed=False,
                            failure_class=str(FailureClass.DOCKER), detail=f"not executed: {info}")
    exe = harbor_executable()
    attempt_log = []
    for attempt in range(retries + 1):
        job_dir = jobs_dir / job_name
        if job_dir.exists():
            shutil.rmtree(job_dir)
        start = time.monotonic()
        r = proc.run([exe, *cmd[1:]], timeout=3600, scrub=False, env={"PYTHONIOENCODING": "utf-8"})
        reward, where = parse_job(job_dir)
        dur = time.monotonic() - start
        attempt_log.append({"attempt": attempt + 1, "exit_code": r.returncode, "reward": reward})
        if reward is not None:
            passed = abs(reward - EXPECTED[agent]) < 1e-9
            return HarborResult(**base, job_dir=str(job_dir), exit_code=r.returncode, reward=reward,
                                passed=passed, failure_class=None if passed else str(FailureClass.FUNCTIONAL),
                                detail=f"reward from {where}; attempts={attempt_log}", duration_sec=round(dur, 1))
    # null reward after retries = environment crash, logged as a failure case
    return HarborResult(**base, job_dir=str(jobs_dir / job_name), exit_code=r.returncode, reward=None,
                        passed=False, failure_class=str(FailureClass.ENVIRONMENT),
                        detail=f"no reward after {retries + 1} attempts: {where[-800:]}; {attempt_log}")
