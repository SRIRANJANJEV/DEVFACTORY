"""Module 9 - evidence: RUN_SUMMARY.md, failure cases, manual fixes, provenance, model/tool table."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import sys
from pathlib import Path

from devfactory import __version__
from devfactory.database.db import Database
from devfactory.models.contracts import utcnow
from devfactory.utils import proc
from devfactory.utils.hashing import sha256_bytes


def tool_versions(harbor_version: str | None, env_info: dict | None = None) -> dict[str, str]:
    git = proc.run(["git", "--version"], timeout=20).stdout.strip()
    uv = proc.run(["uv", "--version"], timeout=20).stdout.strip() if proc.which("uv") else "not installed"
    docker = proc.run(["docker", "--version"], timeout=20, scrub=False).stdout.strip() if proc.which("docker") else "not installed"
    try:
        import anthropic

        sdk = anthropic.__version__
    except ImportError:
        sdk = "not installed"
    return {
        "devfactory": __version__,
        "python (orchestrator)": sys.version.split()[0],
        "platform": platform.platform(),
        "harbor": harbor_version or "not installed",
        "git": git,
        "uv": uv,
        "docker": docker,
        "anthropic-sdk": sdk,
        "test environment": (env_info or {}).get("versions", "unknown"),
    }


def normalized_task_hash(task_dir: Path) -> str:
    """Hash a task folder ignoring per-run metadata (run_id), for determinism checks."""
    h = hashlib.sha256()
    for p in sorted(task_dir.rglob("*"), key=lambda x: x.relative_to(task_dir).as_posix()):
        if not p.is_file():
            continue
        data = p.read_bytes().replace(b"\r\n", b"\n")
        if p.name == "task.toml":
            data = re.sub(rb'^run_id = ".*"$', b'run_id = "<normalized>"', data, flags=re.M)
        h.update(p.relative_to(task_dir).as_posix().encode() + b"\0" + sha256_bytes(data).encode())
    return h.hexdigest()


def models_table(db: Database, run_id: str | None = None) -> tuple[str, list[str]]:
    rows = db.query("SELECT data_json FROM ledger WHERE kind='llm_call'" + (" AND run_id=?" if run_id else ""),
                    (run_id,) if run_id else ())
    usage: dict[tuple, dict] = {}
    for r in rows:
        d = json.loads(r["data_json"])
        k = (d.get("provider"), d.get("model"), d.get("prompt_id"), d.get("prompt_version"))
        u = usage.setdefault(k, {"calls": 0, "in": 0, "out": 0, "replayed": 0})
        u["calls"] += 1
        u["in"] += d.get("input_tokens", 0)
        u["out"] += d.get("output_tokens", 0)
        u["replayed"] += 1 if d.get("from_cassette") else 0
    lines = ["| Provider | Model (served) | Prompt | Version | Calls | Replayed | Input tokens | Output tokens |",
             "|---|---|---|---|---|---|---|---|"]
    for (prov, model, pid, ver), u in sorted(usage.items(), key=lambda kv: str(kv[0])):
        lines.append(f"| {prov} | {model} | {pid} | {ver} | {u['calls']} | {u['replayed']} | {u['in']} | {u['out']} |")
    if len(lines) == 2:
        lines.append("| - | no LLM calls recorded in the ledger | - | - | 0 | 0 | 0 | 0 |")
    return "\n".join(lines), sorted({m for (_, m, _, _) in usage})


def write_evidence(root: Path, db: Database, run_id: str, manifest: dict, snapshot: dict | None,
                   selected: list[str], certs: dict[str, dict], harbor: list[dict],
                   compliance: list[dict], tools: dict[str, str], outcome: str) -> dict[str, Path]:
    ev = root / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}

    cands = db.query("SELECT * FROM candidates WHERE run_id=? ORDER BY round, id", (run_id,))
    fc = ev / "failure_cases"
    fc.mkdir(exist_ok=True)
    for old in fc.glob("*.json"):
        old.unlink()
    rejected = [c for c in cands if c["status"] == "rejected"]
    for c in rejected:
        (fc / f"{run_id}__{c['id']}.json").write_text(json.dumps({
            "candidate": json.loads(c["data_json"]), "rejection_reason": c["rejection_reason"],
            "failure_class": c["failure_class"], "repairs": c["repairs"]}, indent=2), encoding="utf-8")
    for h in harbor:
        if not h.get("passed"):
            (fc / f"{run_id}__harbor_{h['task_id']}_{h['agent']}.json").write_text(json.dumps(h, indent=2), encoding="utf-8")

    reasons: dict[str, int] = {}
    for c in rejected:
        key = (c["failure_class"] or "gate") + ": " + (c["rejection_reason"] or "")[:60]
        reasons[key] = reasons.get(key, 0) + 1

    human = db.query("SELECT * FROM ledger WHERE kind IN ('human_edit','human_authored','human_signoff') ORDER BY id")
    mf = ["# Manual fixes and human inputs", "", f"Generated {utcnow()} from ledger rows of type human_*.", ""]
    if not human:
        mf.append("No manual fixes were recorded.")
    else:
        mf += ["| When | Kind | Actor | Subject | Reason |", "|---|---|---|---|---|"]
        for h in human:
            d = json.loads(h["data_json"] or "{}")
            mf.append(f"| {h['ts']} | {h['kind']} | {h['actor']} | {h['subject']} | {d.get('reason', '')} |")
    (ev / "manual_fixes.md").write_text("\n".join(mf) + "\n", encoding="utf-8")
    out["manual_fixes"] = ev / "manual_fixes.md"

    table, models = models_table(db)
    tool_lines = "\n".join(f"| {k} | {v} |" for k, v in tools.items())
    (ev / "models_and_tools.md").write_text(
        "# Models and tools used (generated from the ledger)\n\n## Language models\n\n" + table
        + "\n\n## Tools\n\n| Tool | Version |\n|---|---|\n" + tool_lines + "\n", encoding="utf-8")
    out["models_and_tools"] = ev / "models_and_tools.md"

    (ev / "compliance.json").write_text(json.dumps({"run_id": run_id, "generated_at": utcnow(), "rules": compliance},
                                                   indent=2), encoding="utf-8")
    out["compliance"] = ev / "compliance.json"

    llm_calls = db.query("SELECT data_json FROM ledger WHERE kind='llm_call' AND run_id=?", (run_id,))
    tokens = sum(json.loads(r["data_json"]).get("input_tokens", 0) + json.loads(r["data_json"]).get("output_tokens", 0)
                 for r in llm_calls)
    stages = db.stages(run_id)
    snap = snapshot or {}
    lines = [
        f"# DEVFACTORY run summary - {run_id}", "",
        f"*Outcome:* **{outcome}**  ", f"*Generated:* {utcnow()}  ",
        f"*Repository:* {snap.get('repo_url')} @ {snap.get('release_tag')} (`{snap.get('base_commit')}`), licence {snap.get('license')}  ",
        f"*LLM mode:* {manifest.get('config', {}).get('llm_mode')} - model {manifest.get('config', {}).get('llm_model')}, "
        f"{len(llm_calls)} calls, {tokens} tokens  ", "",
        "## Funnel", "",
        f"- Mined: {len(cands)} candidates",
        f"- Rejected: {len(rejected)}",
        f"- Certified by TaskProof: {sum(1 for c in certs.values() if c.get('overall') == 'certified')}",
        f"- Selected (distinct set): {len(selected)}",
        "", "### Rejection reasons", "",
        *([f"- {n} x {r}" for r, n in sorted(reasons.items(), key=lambda kv: -kv[1])] or ["- none"]),
        "", "## Selected tasks", "",
        "| Task | Mutation score | nop | partial | oracle (native test.sh) | Harbor nop | Harbor oracle |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in selected:
        c = certs.get(t, {})
        pr = {p["name"]: p["reward"] for p in c.get("probes", [])}
        hn = next((h for h in harbor if h["task_id"] == t and h["agent"] == "nop" and h.get("executor") == "harbor"), None)
        ho = next((h for h in harbor if h["task_id"] == t and h["agent"] == "oracle" and h.get("executor") == "harbor"), None)

        def fmt(h):
            if h is None:
                return "not run"
            return str(h["reward"]) if h.get("reward") is not None else f"not executed ({h.get('failure_class')})"

        lines.append(f"| {t} | {c.get('mutation', {}).get('score')} | {pr.get('nop')} | "
                     f"{pr.get('partial_implementation')} | {pr.get('oracle')} | {fmt(hn)} | {fmt(ho)} |")
    lines += ["", "## Compliance", "", "| Rule | Status | Note |", "|---|---|---|"]
    for r in compliance:
        lines.append(f"| {r['rule_id']} {r['description']} | {r['status']} | {r['failure_reason'][:120]} |")
    lines += ["", "## Stages", "", "| Stage | Status | Started | Finished |", "|---|---|---|---|"]
    for s in stages:
        status = "writing this report" if s["name"] == "report" and s["status"] == "running" else s["status"]
        lines.append(f"| {s['name']} | {status} | {s['started_at']} | {s['finished_at'] or '-'} |")
    lines += ["", "## Tool versions", "", *[f"- {k}: {v}" for k, v in tools.items()], ""]
    (ev / "RUN_SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    out["summary"] = ev / "RUN_SUMMARY.md"

    prov = {
        "run_id": run_id, "generated_at": utcnow(), "manifest": manifest, "snapshot": snapshot,
        "candidates": [{"id": c["id"], "status": c["status"], "reason": c["rejection_reason"],
                        "failure_class": c["failure_class"], "repairs": c["repairs"]} for c in cands],
        "selected": selected,
        "task_hashes": {t: normalized_task_hash(root / "tasks" / t) for t in selected if (root / "tasks" / t).is_dir()},
        "harbor": harbor,
        "ledger": db.query("SELECT ts, kind, actor, subject, data_json FROM ledger WHERE run_id=? ORDER BY id", (run_id,)),
    }
    (ev / "provenance.json").write_text(json.dumps(prov, indent=2, default=str), encoding="utf-8")
    out["provenance"] = ev / "provenance.json"

    shots = ["# Walkthrough shot list (generated from the actual run)", "",
             "1. `make doctor` - show Python, Harbor 0.25.x, Docker status.",
             f"2. `devfactory replay` - acquisition of {snap.get('repo_id')} {snap.get('release_tag')}; baseline "
             f"{(snap.get('baseline') or {}).get('passed')} passed.",
             f"3. Task Discovery page - {len(cands)} candidates, {len(rejected)} rejected with reasons.",
             "4. TaskProof page - mutation score, cheat probes, partial-credit probe for one task.",
             "5. Diversity matrix in the Evidence Centre.",
             "6. Harbor Validation page - nop/oracle results with exact commands.",
             "7. `make verify` re-runs Harbor on committed tasks/.", ""]
    (ev / "walkthrough_shotlist.md").write_text("\n".join(shots), encoding="utf-8")
    return out
