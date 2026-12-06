"""Execution backends for untrusted repository and generated code.

* ``NativeRunner``  - subprocess with scrubbed env, timeout, confined to a workspace dir.
  Used when Docker is unavailable. It does NOT provide network or filesystem isolation;
  runs are labelled ``environment="native"`` everywhere so the evidence says so.
* ``DockerRunner``  - fresh ``docker run --rm`` per execution, ``--network none``, CPU,
  memory, PID limits, read-only root, no host Docker socket, only the workspace mounted.

The orchestrator itself keeps Docker privileges; task code never sees the socket.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from devfactory.core.exceptions import ExecutionError, FailureClass, SecurityError
from devfactory.utils import proc


@dataclass
class ResourceLimits:
    timeout_sec: int = 900
    cpus: float = 2.0
    memory_mb: int = 4096
    pids: int = 512
    network: bool = False
    tmpfs_mb: int = 512


class Runner:
    name = "base"
    environment = "unknown"

    def __init__(self, allowed_roots: list[Path], limits: ResourceLimits | None = None):
        self.allowed_roots = [p.resolve() for p in allowed_roots]
        self.limits = limits or ResourceLimits()

    def check_cwd(self, cwd: Path) -> Path:
        c = cwd.resolve()
        if not any(c == r or r in c.parents for r in self.allowed_roots):
            raise SecurityError(f"execution outside allowed workspace roots: {c}")
        return c

    def run(self, args: list[str], cwd: Path, env: dict[str, str] | None = None,
            timeout: int | None = None) -> proc.ProcResult:
        raise NotImplementedError


class NativeRunner(Runner):
    name = "native"
    environment = "native"

    def run(self, args, cwd, env=None, timeout=None):
        c = self.check_cwd(cwd)
        return proc.run(args, cwd=c, env=env, timeout=timeout or self.limits.timeout_sec, scrub=True)


class DockerRunner(Runner):
    name = "docker"
    environment = "docker"

    def __init__(self, image: str, allowed_roots, limits=None, container_workdir: str = "/app"):
        super().__init__(allowed_roots, limits)
        self.image = image
        self.container_workdir = container_workdir

    def command(self, args: list[str], cwd: Path, env: dict[str, str] | None = None,
                extra_mounts: dict[Path, str] | None = None) -> list[str]:
        c = self.check_cwd(cwd)
        lim = self.limits
        cmd = [
            "docker", "run", "--rm",
            "--network", "bridge" if lim.network else "none",
            f"--cpus={lim.cpus}",
            f"--memory={lim.memory_mb}m",
            f"--memory-swap={lim.memory_mb}m",
            f"--pids-limit={lim.pids}",
            "--read-only",
            "--tmpfs", f"/tmp:rw,size={lim.tmpfs_mb}m",
            "--security-opt", "no-new-privileges",
            "--cap-drop", "ALL",
            "-v", f"{c}:{self.container_workdir}",
            "-w", self.container_workdir,
        ]
        for host, target in (extra_mounts or {}).items():
            hp = self.check_cwd(host)
            if "docker.sock" in str(hp):
                raise SecurityError("refusing to mount the Docker socket into a task container")
            cmd += ["-v", f"{hp}:{target}:ro"]
        for k, v in (env or {}).items():
            cmd += ["-e", f"{k}={v}"]
        cmd.append(self.image)
        cmd.extend(args)
        return cmd

    def run(self, args, cwd, env=None, timeout=None):
        if not proc.which("docker"):
            raise ExecutionError("docker CLI not found", failure_class=FailureClass.DOCKER)
        cmd = self.command(args, cwd, env)
        return proc.run(cmd, timeout=timeout or self.limits.timeout_sec, scrub=False)


def docker_available() -> tuple[bool, str]:
    if not proc.which("docker"):
        return False, "docker CLI not found on PATH"
    r = proc.run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=20, scrub=False)
    if not r.ok:
        return False, f"docker daemon not reachable: {r.tail(300).strip()}"
    return True, r.stdout.strip()


def make_runner(kind: str, allowed_roots: list[Path], limits: ResourceLimits,
                image: str | None = None) -> Runner:
    if kind == "docker":
        if not image:
            raise ExecutionError("docker runner needs an image", failure_class=FailureClass.DOCKER)
        return DockerRunner(image, allowed_roots, limits)
    if kind == "native":
        return NativeRunner(allowed_roots, limits)
    raise ExecutionError(f"unknown runner {kind!r}", failure_class=FailureClass.CONFIGURATION)


def path_sep() -> str:
    return os.pathsep
