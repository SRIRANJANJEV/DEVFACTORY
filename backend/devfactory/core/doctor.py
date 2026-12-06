"""System readiness checks (real probes, no assumptions)."""

from __future__ import annotations

import os
import shutil
import sys

from devfactory.config import Settings
from devfactory.llm.prompt_registry import PromptRegistry
from devfactory.modules.validate import harbor
from devfactory.sandbox.runner import docker_available
from devfactory.utils import proc


def _c(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def run_doctor(s: Settings) -> dict:
    checks = []
    v = sys.version_info
    checks.append(_c("python", "ok" if (v.major, v.minor) >= (3, 12) else "fail", sys.version.split()[0]))
    git = proc.which("git")
    checks.append(_c("git", "ok" if git else "fail", proc.run(["git", "--version"]).stdout.strip() if git else "not found"))
    checks.append(_c("uv", "ok" if proc.which("uv") else "warn", "found" if proc.which("uv") else "not found (needed for native test envs)"))
    bash = proc.find_bash()
    checks.append(_c("bash", "ok" if bash else "fail", bash or "not found (needed to run task scripts natively)"))
    dok, dinfo = docker_available()
    checks.append(_c("docker", "ok" if dok else "warn", f"server {dinfo}" if dok else f"{dinfo} - Harbor runs will be recorded as not executed"))
    hv = harbor.harbor_version()
    checks.append(_c("harbor", "ok" if harbor.version_ok(hv) else "fail", f"{hv or 'not installed'} (need 0.25.x)"))
    try:
        s.ensure_dirs()
        probe = s.runs_dir / ".write_probe"
        probe.write_text("ok")
        probe.unlink()
        checks.append(_c("workspace", "ok", f"writable: {s.root}"))
    except OSError as e:
        checks.append(_c("workspace", "fail", str(e)))
    free_gb = shutil.disk_usage(s.root).free / 1e9
    checks.append(_c("disk", "ok" if free_gb > 10 else "warn", f"{free_gb:.1f} GB free"))
    try:
        versions = PromptRegistry(s.prompts_dir).versions()
        checks.append(_c("prompts", "ok" if versions else "fail", ", ".join(f"{k}@{v}" for k, v in versions.items())))
    except Exception as e:  # pragma: no cover
        checks.append(_c("prompts", "fail", str(e)))
    cassettes = sum(1 for _ in s.cassettes_dir.rglob("*.json")) if s.cassettes_dir.is_dir() else 0
    checks.append(_c("cassettes", "ok" if cassettes else "warn",
                     f"{cassettes} recorded LLM responses" + ("" if cassettes else " - replay needs a recorded run first")))
    key = s.api_key_present()
    base_url = "ANTHROPIC_BASE_URL is set but ignored (provider pins api.anthropic.com; override with DEVFACTORY_ANTHROPIC_BASE_URL)" if os.environ.get("ANTHROPIC_BASE_URL") else ""
    checks.append(_c("llm provider", "ok" if key else "warn",
                     f"{s.llm_provider}/{s.llm_model}: {'credentials configured' if key else 'no API key in env/.env (ant auth login profiles are also accepted by the SDK)'} {base_url}".strip()))
    from devfactory.llm.providers.ollama_provider import detect_ollama

    ol = detect_ollama(1.5)
    checks.append(_c("ollama", "ok" if ol["reachable"] and ol["models"] else "warn",
                     f"{len(ol['models'])} local models at {ol['host']}: " + ", ".join(m["name"] for m in ol["models"][:6])
                     if ol["reachable"] else ol["error"]))
    checks.append(_c("click tooling", "ok" if (s.workspace_dir / "envs").exists() or proc.which("uv") else "warn",
                     "native pytest env is created on first acquire"))
    hard_fail = any(c["status"] == "fail" for c in checks)
    ready = []
    if not hard_fail:
        ready.append("golden")
        if cassettes:
            ready.append("replay")
        if key:
            ready.append("live (anthropic)")
        if ol["reachable"] and ol["models"]:
            ready.append("live (ollama)")
        if dok:
            ready.append("harbor")
    return {"ok": not hard_fail, "checks": checks, "ready_for": ready}
