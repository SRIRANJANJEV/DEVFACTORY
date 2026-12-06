"""Subprocess helpers with timeouts and a scrubbed environment."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from devfactory.config import SECRET_ENV_NAMES

# Variables passed through to untrusted executions. Everything else (tokens, keys,
# cloud credentials, user profile secrets) is dropped.
_PASSTHROUGH = {
    "PATH",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "HOME",
    "USERPROFILE",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
}


def scrubbed_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in _PASSTHROUGH}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONHASHSEED"] = "0"
    env["NO_COLOR"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    if extra:
        env.update(extra)
    for name in SECRET_ENV_NAMES:
        env.pop(name, None)
    return env


@dataclass
class ProcResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_sec: float
    timed_out: bool = False
    cwd: str | None = None
    meta: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def tail(self, n: int = 4000) -> str:
        return (self.stdout + "\n" + self.stderr)[-n:]


def run(
    args: list[str],
    *,
    cwd: Path | str | None = None,
    timeout: float | None = 600,
    env: dict[str, str] | None = None,
    scrub: bool = True,
    input_text: str | None = None,
) -> ProcResult:
    """Run a command; never raises on non-zero exit or timeout."""
    full_env = scrubbed_env(env) if scrub else {**os.environ, **(env or {})}
    start = time.monotonic()
    try:
        cp = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            env=full_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            input=input_text,
        )
        return ProcResult(
            args, cp.returncode, cp.stdout, cp.stderr, time.monotonic() - start, cwd=str(cwd)
        )
    except subprocess.TimeoutExpired as e:
        return ProcResult(
            args,
            -1,
            (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
            (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or ""),
            time.monotonic() - start,
            timed_out=True,
            cwd=str(cwd),
        )
    except FileNotFoundError as e:
        return ProcResult(args, 127, "", str(e), time.monotonic() - start, cwd=str(cwd))


def which(name: str) -> str | None:
    return shutil.which(name)


def find_bash() -> str | None:
    """Locate a POSIX bash (Git Bash on Windows) for running task scripts natively."""
    if os.name != "nt":
        return shutil.which("bash")
    candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
    ]
    git = shutil.which("git")
    if git:
        gp = Path(git).resolve()
        for parent in gp.parents:
            cand = parent / "bin" / "bash.exe"
            if cand.is_file():
                candidates.insert(0, str(cand))
                break
    for c in candidates:
        if Path(c).is_file():
            return c
    found = shutil.which("bash")
    # Avoid the WSL launcher stub in System32.
    if found and "system32" not in found.lower():
        return found
    return None
