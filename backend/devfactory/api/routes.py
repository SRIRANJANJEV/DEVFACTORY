"""REST endpoints. Every response is read from the database or from artefacts on disk."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from devfactory.api.deps import orchestrator
from devfactory.config import ALLOWED_REPOSITORIES
from devfactory.core.exceptions import SecurityError
from devfactory.models.contracts import RunConfig
from devfactory.utils.paths import safe_id, safe_join

system = APIRouter(prefix="/api/system", tags=["system"])
repos = APIRouter(prefix="/api/repositories", tags=["repositories"])
runs = APIRouter(prefix="/api/runs", tags=["runs"])
tasks = APIRouter(prefix="/api/tasks", tags=["tasks"])
reports = APIRouter(prefix="/api", tags=["reports"])


def _j(v, default=None):
    return json.loads(v) if isinstance(v, str) and v else default


def _run_row(r: dict) -> dict:
    return {**{k: v for k, v in r.items() if not k.endswith("_json")}, "config": _j(r.get("config_json"), {}),
            "summary": _j(r.get("summary_json")), "error": _j(r.get("error_json"))}


# ------------------------------------------------------------------------- system
@system.get("/health")
def health():
    o = orchestrator()
    o.db.one("SELECT 1 AS ok")
    return {"status": "ok", "database": str(o.settings.db_path)}


@system.get("/doctor")
def doctor():
    from devfactory.core.doctor import run_doctor

    return run_doctor(orchestrator().settings)


@system.get("/settings")
def settings():
    from devfactory.llm.prompt_registry import PromptRegistry

    s = orchestrator().settings
    return {**s.public_dict(), "prompt_versions": PromptRegistry(s.prompts_dir).versions()}


@system.get("/overview")
def overview():
    db = orchestrator().db
    runs_ = db.query("SELECT * FROM runs ORDER BY created_at DESC")
    cands = db.one("SELECT COUNT(*) n, SUM(status='rejected') rej, SUM(status='certified') cert FROM candidates") or {}
    tasks_ = db.query("SELECT * FROM tasks")
    harbor = db.query("SELECT * FROM harbor_results WHERE executor='harbor'")
    executed = [h for h in harbor if h["reward"] is not None]
    scores = [t["mutation_score"] for t in tasks_ if t["mutation_score"] is not None]
    recent = db.query("SELECT run_id, ts, level, stage, message FROM events ORDER BY id DESC LIMIT 15")
    return {
        "total_runs": len(runs_),
        "total_candidates": cands.get("n") or 0,
        "candidates_rejected": cands.get("rej") or 0,
        "candidates_certified": cands.get("cert") or 0,
        "tasks_generated": len(tasks_),
        "tasks_certified": sum(1 for t in tasks_ if t["status"] == "certified"),
        "harbor_runs": len(harbor),
        "harbor_executed": len(executed),
        "harbor_success_rate": (sum(h["passed"] for h in executed) / len(executed)) if executed else None,
        "average_mutation_score": (sum(scores) / len(scores)) if scores else None,
        "latest_run": _run_row(runs_[0]) if runs_ else None,
        "recent_activity": recent,
    }


# ------------------------------------------------------------------------- repositories
class RepoIn(BaseModel):
    url: str
    tag: str | None = None


@repos.post("/validate")
def validate_repo(body: RepoIn):
    from devfactory.adapters import ADAPTERS
    from devfactory.modules.acquire.acquire import validate_repo_url

    try:
        rid = validate_repo_url(body.url)
    except SecurityError as e:
        return {"valid": False, "reason": str(e)}
    return {"valid": True, "repo_id": rid, "adapter_support": ADAPTERS[rid]().support_level}


@repos.post("/acquire")
def acquire_repo(body: RepoIn):
    from devfactory.modules.acquire.acquire import acquire

    o = orchestrator()
    out = o.settings.runs_dir / "acquire"
    snap, _env = acquire(body.url, o.settings, out, body.tag)
    out.mkdir(parents=True, exist_ok=True)
    p = out / "repo_snapshot.json"
    p.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    o.db.execute("INSERT OR REPLACE INTO repositories(id, url, release_tag, base_commit, license, language, snapshot_path,"
                 " intel_path, updated_at) VALUES (?,?,?,?,?,?,?,(SELECT intel_path FROM repositories WHERE id=?),datetime('now'))",
                 (snap.repo_id, snap.repo_url, snap.release_tag, snap.base_commit, snap.license, snap.language, str(p), snap.repo_id))
    return snap.model_dump(mode="json")


@repos.get("")
def list_repos():
    db = orchestrator().db
    rows = {r["id"]: r for r in db.query("SELECT * FROM repositories")}
    out = []
    for rid, url in ALLOWED_REPOSITORIES.items():
        from devfactory.adapters import ADAPTERS

        r = rows.get(rid, {})
        out.append({"id": rid, "url": url, "support_level": ADAPTERS[rid]().support_level, **r})
    return out


@repos.get("/{repo_id:path}/intelligence")
def intelligence(repo_id: str):
    db = orchestrator().db
    r = db.one("SELECT * FROM repositories WHERE id=?", (repo_id,))
    if not r or not r.get("intel_path") or not Path(r["intel_path"]).is_file():
        raise HTTPException(404, f"no repository intelligence for {repo_id} yet - start a run first")
    intel = json.loads(Path(r["intel_path"]).read_text(encoding="utf-8"))
    snap = json.loads(Path(r["snapshot_path"]).read_text(encoding="utf-8")) if r.get("snapshot_path") else None
    return {"snapshot": snap, "intel": intel}


# ------------------------------------------------------------------------- runs
class RunIn(RunConfig):
    mode: str = "factory"


@runs.post("", status_code=201)
def create_run(body: RunIn):
    o = orchestrator()
    if body.mode not in ("factory", "golden"):
        raise HTTPException(422, "mode must be factory or golden")
    active = [r for r in o.db.query("SELECT id FROM runs WHERE status='running'") if o.is_alive(r["id"])]
    if active:
        raise HTTPException(409, f"run {active[0]['id']} is still active; one run at a time keeps execution budgets predictable")
    run_id = o.create_run(RunConfig.model_validate(body.model_dump(exclude={"mode"})), mode=body.mode)
    o.start_background(run_id)
    return _run_row(o.db.get_run(run_id))


@runs.get("")
def list_runs(limit: int = Query(50, le=200), offset: int = 0, status: str | None = None):
    db = orchestrator().db
    q, p = "SELECT * FROM runs", []
    if status:
        q += " WHERE status=?"
        p.append(status)
    q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    rows = db.query(q, (*p, limit, offset))
    total = db.one("SELECT COUNT(*) n FROM runs" + (" WHERE status=?" if status else ""), tuple(p))["n"]
    return {"items": [_run_row(r) for r in rows], "total": total}


def _get_run(run_id: str) -> dict:
    safe_id(run_id)
    r = orchestrator().db.get_run(run_id)
    if not r:
        raise HTTPException(404, f"run {run_id} not found")
    return r


@runs.get("/{run_id}")
def get_run(run_id: str):
    o = orchestrator()
    r = _get_run(run_id)
    return {**_run_row(r), "alive": o.is_alive(run_id),
            "stages": [{**s, "outputs": _j(s.pop("outputs_json")), "error": _j(s.pop("error_json")),
                        "inputs": _j(s.pop("inputs_json"))} for s in o.db.stages(run_id)]}


@runs.post("/{run_id}/pause")
def pause(run_id: str):
    _get_run(run_id)
    orchestrator().pause(run_id)
    return {"ok": True}


@runs.post("/{run_id}/resume")
def resume(run_id: str):
    r = _get_run(run_id)
    if r["status"] in ("completed",):
        raise HTTPException(409, "run already completed")
    orchestrator().resume(run_id)
    return {"ok": True}


@runs.post("/{run_id}/cancel")
def cancel(run_id: str):
    _get_run(run_id)
    orchestrator().cancel(run_id)
    return {"ok": True}


@runs.get("/{run_id}/candidates")
def candidates(run_id: str):
    _get_run(run_id)
    rows = orchestrator().db.query("SELECT * FROM candidates WHERE run_id=? ORDER BY round, id", (run_id,))
    return [{**{k: v for k, v in r.items() if k != "data_json"}, "data": _j(r["data_json"], {})} for r in rows]


@runs.get("/{run_id}/tasks")
def run_tasks(run_id: str):
    _get_run(run_id)
    return orchestrator().db.query("SELECT * FROM tasks WHERE run_id=?", (run_id,))


@runs.get("/{run_id}/events")
def events(run_id: str, after: int = 0, limit: int = Query(500, le=2000)):
    _get_run(run_id)
    return [{**e, "data": _j(e.pop("data_json"))} for e in orchestrator().db.events(run_id, after, limit)]


@runs.get("/{run_id}/stream")
async def stream(run_id: str, request: Request, after: int = 0):
    """Server-sent events; clients reconnect with ?after=<last id> so a refresh loses nothing."""
    _get_run(run_id)
    o = orchestrator()

    async def gen():
        last = after
        idle = 0
        while not await request.is_disconnected():
            rows = o.db.events(run_id, last, 200)
            for e in rows:
                last = e["id"]
                e["data"] = _j(e.pop("data_json"))
                yield f"id: {last}\nevent: run_event\ndata: {json.dumps(e)}\n\n"
            if not rows:
                idle += 1
                if idle % 15 == 0:
                    yield ": keep-alive\n\n"
                run = o.db.get_run(run_id)
                if run and run["status"] not in ("running", "pending", "paused") and not o.is_alive(run_id):
                    yield f"event: run_finished\ndata: {json.dumps({'status': run['status']})}\n\n"
                    return
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@runs.get("/{run_id}/diversity")
def run_diversity(run_id: str):
    _get_run(run_id)
    p = orchestrator().settings.runs_dir / run_id / "diversity_matrix.json"
    if not p.is_file():
        raise HTTPException(404, "diversity matrix not computed for this run")
    return json.loads(p.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------- tasks
def _cert_path(task_id: str) -> Path:
    safe_id(task_id)
    o = orchestrator()
    p = o.settings.evidence_dir / task_id / "certificate.json"
    if p.is_file():
        return p
    row = o.db.one("SELECT run_id FROM candidates WHERE json_extract(data_json,'$.task_id')=?", (task_id,))
    if row:
        q = o.settings.runs_dir / row["run_id"] / "candidates" / task_id / "certificate.json"
        if q.is_file():
            return q
    raise HTTPException(404, f"no certificate for {task_id}")


@tasks.get("")
def list_tasks():
    db = orchestrator().db
    return db.query("SELECT * FROM tasks ORDER BY updated_at DESC")


@tasks.get("/{task_id}")
def get_task(task_id: str):
    safe_id(task_id)
    o = orchestrator()
    row = o.db.one("SELECT * FROM tasks WHERE id=?", (task_id,))
    tdir = o.settings.tasks_dir / task_id
    files = sorted(p.relative_to(tdir).as_posix() for p in tdir.rglob("*") if p.is_file()) if tdir.is_dir() else []
    instruction = (tdir / "instruction.md").read_text(encoding="utf-8") if (tdir / "instruction.md").is_file() else None
    toml = (tdir / "task.toml").read_text(encoding="utf-8") if (tdir / "task.toml").is_file() else None
    return {"task": row, "files": files, "instruction": instruction, "task_toml": toml}


@tasks.get("/{task_id}/file")
def task_file(task_id: str, path: str):
    safe_id(task_id)
    base = orchestrator().settings.tasks_dir / task_id
    p = safe_join(base, path)
    if not p.is_file():
        raise HTTPException(404, "file not found")
    return {"path": path, "content": p.read_text(encoding="utf-8", errors="replace")[:400_000]}


@tasks.get("/{task_id}/certificate")
def certificate(task_id: str):
    return json.loads(_cert_path(task_id).read_text(encoding="utf-8"))


@tasks.get("/{task_id}/proof")
def proof(task_id: str):
    cert = json.loads(_cert_path(task_id).read_text(encoding="utf-8"))
    return {k: cert.get(k) for k in ("task_id", "traceability", "criteria_covered", "criteria_total", "mutation",
                                     "mutants", "probes", "flakiness", "novelty", "diversity", "gates", "overall",
                                     "rejection_reasons", "headline")}


_validations: dict[str, threading.Thread] = {}


@tasks.post("/{task_id}/validate", status_code=202)
def validate_task(task_id: str, bg: BackgroundTasks):
    safe_id(task_id)
    o = orchestrator()
    tdir = o.settings.tasks_dir / task_id
    if not (tdir / "task.toml").is_file():
        raise HTTPException(404, "task package not found")
    if task_id in _validations and _validations[task_id].is_alive():
        raise HTTPException(409, "validation already running")

    def work():
        from devfactory.modules.validate import harbor

        run = o.db.one("SELECT run_id FROM tasks WHERE id=?", (task_id,))
        for agent in ("nop", "oracle"):
            jobs = o.settings.evidence_dir / task_id / f"harbor_{agent}"
            jobs.mkdir(parents=True, exist_ok=True)
            hr = harbor.run_agent(tdir, agent, jobs, task_id)
            (jobs / "harbor_result.json").write_text(hr.model_dump_json(indent=2), encoding="utf-8")
            o.db.add_harbor_result(run["run_id"] if run else None, hr.model_dump(mode="json"))

    t = threading.Thread(target=work, daemon=True)
    _validations[task_id] = t
    t.start()
    return {"accepted": True}


@tasks.get("/{task_id}/harbor-results")
def harbor_results(task_id: str):
    safe_id(task_id)
    rows = orchestrator().db.query("SELECT * FROM harbor_results WHERE task_id=? ORDER BY id DESC", (task_id,))
    return [{**{k: v for k, v in r.items() if k != "data_json"}, "data": _j(r["data_json"])} for r in rows]


# ------------------------------------------------------------------------- reports / evidence
@reports.get("/reports")
def list_reports():
    s = orchestrator().settings
    return sorted(({"id": p.stem, "path": p.name, "size": p.stat().st_size} for p in s.reports_dir.glob("*.md")),
                  key=lambda r: r["id"], reverse=True)


@reports.get("/reports/{report_id}")
def get_report(report_id: str):
    safe_id(report_id)
    p = orchestrator().settings.reports_dir / f"{report_id}.md"
    if not p.is_file():
        raise HTTPException(404, "report not found")
    return {"id": report_id, "markdown": p.read_text(encoding="utf-8")}


@reports.get("/compliance")
def compliance():
    p = orchestrator().settings.evidence_dir / "compliance.json"
    if not p.is_file():
        raise HTTPException(404, "no compliance report yet")
    return json.loads(p.read_text(encoding="utf-8"))


@reports.get("/evidence")
def evidence_tree():
    root = orchestrator().settings.evidence_dir
    return [{"path": p.relative_to(root).as_posix(), "size": p.stat().st_size}
            for p in sorted(root.rglob("*")) if p.is_file()]


@reports.get("/evidence/file")
def evidence_file(path: str, download: bool = False):
    root = orchestrator().settings.evidence_dir
    p = safe_join(root, path)
    if not p.is_file():
        raise HTTPException(404, "evidence file not found")
    if download:
        return FileResponse(p, filename=p.name)
    return {"path": path, "content": p.read_text(encoding="utf-8", errors="replace")[:600_000]}


@reports.get("/evidence/{task_id}")
def evidence_for_task(task_id: str):
    safe_id(task_id)
    root = orchestrator().settings.evidence_dir / task_id
    if not root.is_dir():
        raise HTTPException(404, "no evidence for this task")
    return [{"path": p.relative_to(root.parent).as_posix(), "size": p.stat().st_size}
            for p in sorted(root.rglob("*")) if p.is_file()]


# ------------------------------------------------------------------------- LLM providers
@system.get("/providers")
def providers():
    """Which LLM providers can be used right now. Never returns key material."""
    from devfactory.llm.providers.ollama_provider import detect_ollama

    s = orchestrator().settings
    return {
        "anthropic": {"configured": s.api_key_present(), "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
                      "needs_key": True},
        "ollama": {**detect_ollama(), "needs_key": False},
    }


class KeyIn(BaseModel):
    provider: str = "anthropic"
    api_key: str


_KEY_VARS = {"anthropic": "ANTHROPIC_API_KEY"}


def _write_env_var(name: str, value: str | None) -> None:
    import re as _re

    env = orchestrator().settings.root / ".env"
    lines = env.read_text(encoding="utf-8-sig").splitlines() if env.is_file() else []
    lines = [ln for ln in lines if not _re.match(rf"^\s*{name}\s*=", ln)]
    if value:
        lines.append(f"{name}={value}")
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")


@system.post("/api-key")
def save_api_key(body: KeyIn):
    var = _KEY_VARS.get(body.provider)
    if not var:
        raise HTTPException(422, f"provider {body.provider!r} does not use an API key")
    key = body.api_key.strip()
    if not (20 <= len(key) <= 400) or any(c.isspace() for c in key) or "=" in key:
        raise HTTPException(422, "that does not look like an API key")
    _write_env_var(var, key)
    return {"saved": True, "provider": body.provider, "configured": orchestrator().settings.api_key_present()}


@system.delete("/api-key/{provider}")
def delete_api_key(provider: str):
    var = _KEY_VARS.get(provider)
    if not var:
        raise HTTPException(422, f"provider {provider!r} does not use an API key")
    _write_env_var(var, None)
    return {"saved": False, "configured": orchestrator().settings.api_key_present()}
