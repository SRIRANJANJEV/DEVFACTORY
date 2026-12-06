"""Shared API dependencies: one orchestrator per process."""

from __future__ import annotations

from functools import lru_cache

from devfactory.config import get_settings
from devfactory.core.orchestrator import Orchestrator


@lru_cache(maxsize=1)
def orchestrator() -> Orchestrator:
    return Orchestrator(get_settings())


def recover_interrupted_runs() -> list[str]:
    """Runs left 'running' by a crashed process are marked interrupted (resumable), never 'completed'."""
    o = orchestrator()
    stale = o.db.query("SELECT id FROM runs WHERE status IN ('running','paused')")
    for r in stale:
        if not o.is_alive(r["id"]):
            o.db.update_run(r["id"], status="interrupted")
            o.db.add_event(r["id"], "warning", "recovery",
                           "server restarted while the run was active - resume it to continue from the last verified stage")
    return [r["id"] for r in stale]
