"""Run a packaged task's own ``solve.sh`` and ``test.sh`` natively (no Docker).

This reproduces Harbor's sequence - clean checkout at base, optional agent step, tests
copied in, ``test.sh``, reward file - with the *same* scripts that ship in the package.
Results are labelled ``executor="native-test.sh"`` and are never reported as Harbor runs.
"""

from __future__ import annotations

import itertools
import os
import time
from collections.abc import Callable
from pathlib import Path

from devfactory.core.context import RunContext
from devfactory.core.exceptions import ExecutionError, FailureClass
from devfactory.sandbox import workspace as ws
from devfactory.utils import proc

_counter = itertools.count(1)


def _bash() -> str:
    b = proc.find_bash()
    if not b:
        raise ExecutionError("bash not found (install Git for Windows or run on Linux)",
                             failure_class=FailureClass.ENVIRONMENT)
    return b


def run_task_natively(
    ctx: RunContext,
    task_dir: Path,
    agent: str,
    mutate: Callable[[Path], None] | None = None,
    label: str | None = None,
) -> dict:
    """agent: "nop" | "oracle" | "custom" (``mutate`` edits the checkout like an agent would)."""
    name = f"{label or agent}-{next(_counter)}"
    root = ctx.work_dir / "native_verify" / task_dir.name
    clone = ws.fresh_clone(ctx.pristine, ctx.snapshot.base_commit, root, name)
    logs = root / f"{name}-logs"
    ws.remove_tree(logs)
    logs.mkdir(parents=True)
    env = {
        "DF_APP_DIR": clone.as_posix(),
        "DF_TESTS_DIR": (task_dir / "tests").resolve().as_posix(),
        "DF_SOLUTION_DIR": (task_dir / "solution").resolve().as_posix(),
        "DF_LOG_DIR": logs.as_posix(),
        "DF_PYTHON": Path(ctx.env.python).as_posix(),
        "DF_PATHSEP": os.pathsep,
        "PYTHONPATH": str(clone / "src"),
    }
    start = time.monotonic()
    bash = _bash()
    agent_rc = None
    if agent == "oracle":
        r = proc.run([bash, (task_dir / "solution" / "solve.sh").as_posix()], cwd=clone, env=env, timeout=300)
        agent_rc = r.returncode
        (logs / "solve.log").write_text(r.stdout + r.stderr, encoding="utf-8")
    elif agent == "custom" and mutate is not None:
        mutate(clone)
    r = proc.run([bash, (task_dir / "tests" / "test.sh").as_posix()], cwd=clone, env=env,
                 timeout=ctx.settings.exec_timeout_sec)
    reward_file = logs / "reward.txt"
    reward = None
    if reward_file.is_file() and reward_file.read_text().strip():
        reward = float(reward_file.read_text().strip())
    detail_file = logs / "grader_detail.json"
    return {
        "agent": agent,
        "label": label or agent,
        "reward": reward,
        "test_exit_code": r.returncode,
        "agent_exit_code": agent_rc,
        "crashed": reward is None,
        "logs_dir": str(logs),
        "detail": detail_file.read_text(encoding="utf-8") if detail_file.is_file() else r.tail(1500),
        "duration_sec": round(time.monotonic() - start, 2),
        "workspace": str(clone),
    }
