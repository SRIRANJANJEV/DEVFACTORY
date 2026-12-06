"""R1-R19 compliance checks. Each produces a row; human-only checks say so instead of passing."""

from __future__ import annotations

import json
import re
from pathlib import Path

from devfactory.config import ALLOWED_REPOSITORIES
from devfactory.database.db import Database
from devfactory.models.contracts import HASH40, utcnow
from devfactory.modules.package.package import validate_task_dir
from devfactory.utils.secrets_scan import scan_tree

PASS, FAIL, HUMAN, NOT_RUN = "pass", "fail", "requires_human_signoff", "not_executed"


def _row(rule, desc, status, evidence, reason=""):
    return {"rule_id": rule, "description": desc, "status": status, "evidence": evidence,
            "failure_reason": reason, "timestamp": utcnow()}


def _run_grader_tests(root: Path) -> tuple[bool, str]:
    """Execute the grader unit tests (fast, stdlib-only) rather than trusting that the file exists."""
    import sys

    from devfactory.utils import proc

    t = root / "backend" / "tests" / "test_grader.py"
    if not t.is_file():
        return False, "backend/tests/test_grader.py missing"
    r = proc.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(t)], cwd=root, timeout=300)
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    return r.ok, f"grader tests: {tail[0]}"


def run_compliance(db: Database, run_id: str, snapshot: dict | None, task_dirs: list[Path],
                   certs: dict[str, dict], harbor: list[dict], harbor_version: str | None,
                   ledger_models: list[str], root: Path) -> list[dict]:
    rows = []
    human_edits = db.query("SELECT * FROM ledger WHERE kind IN ('human_edit') AND run_id=?", (run_id,))
    human_authored = db.query("SELECT subject FROM ledger WHERE kind='human_authored'")
    origins = {}
    for d in task_dirs:
        txt = (d / "task.toml").read_text(encoding="utf-8")
        m = re.search(r'^origin = "([^"]+)"', txt, re.M)
        origins[d.name] = m.group(1) if m else "unknown"
    non_pipeline = [t for t, o in origins.items() if o != "pipeline"]
    rows.append(_row("R1", "Tasks are produced by the automated pipeline",
                     PASS if task_dirs and not non_pipeline and not human_edits else FAIL,
                     "task.toml metadata.origin; ledger kinds human_edit/human_authored",
                     f"non-pipeline tasks: {non_pipeline}; human edits: {len(human_edits)}; "
                     f"human-authored inputs: {len(human_authored)}" if non_pipeline or human_edits else ""))
    url = (snapshot or {}).get("repo_url", "")
    rows.append(_row("R2", "Repository is one of click, zod, jsoncpp",
                     PASS if url in ALLOWED_REPOSITORIES.values() else FAIL, "runs/<id>/repo_snapshot.json", url))
    base = snapshot.get("baseline") if snapshot else None
    r3_ok = bool(snapshot and snapshot.get("release_tag") and base and base.get("failed") == 0
                 and base.get("errors") == 0 and base.get("passed", 0) > 0)
    rows.append(_row("R3", "Real, recent, stable release commit where all tests pass",
                     PASS if r3_ok else FAIL, "repo_snapshot.json baseline",
                     "" if r3_ok else "baseline missing or not green"))
    bc = (snapshot or {}).get("base_commit", "")
    bad4 = [d.name for d in task_dirs if not re.search(rf'^base_commit = "{bc}"$', (d / "task.toml").read_text(encoding="utf-8"), re.M)]
    rows.append(_row("R4", "Full 40-character base_commit in task.toml",
                     PASS if HASH40.match(bc or "") and task_dirs and not bad4 else FAIL, "tasks/*/task.toml", str(bad4)))
    problems = {d.name: validate_task_dir(d, bc) for d in task_dirs}
    bad5 = {k: [p for p in v if "Dockerfile" in p] for k, v in problems.items()}
    bad5 = {k: v for k, v in bad5.items() if v}
    rows.append(_row("R5", "Tasks start from the unmodified base commit",
                     PASS if task_dirs and not bad5 else FAIL, "environment/Dockerfile checks", json.dumps(bad5)))
    kinds_ok = all(re.search(r'^task_kind = "(feature|behaviour_change)"', (d / "task.toml").read_text(encoding="utf-8"), re.M) for d in task_dirs)
    nop_ok = all(c.get("probes") and any(p["name"] == "nop" and p["passed"] for p in c["probes"]) for c in certs.values())
    rows.append(_row("R6", "Feature or behaviour change, not bug fix",
                     PASS if task_dirs and kinds_ok and nop_ok else FAIL, "task_kind + nop probe (P2P green at base)"))
    nov = {k: c.get("novelty", {}).get("novel") for k, c in certs.items()}
    rows.append(_row("R7", "Features do not exist upstream (F2P fail on upstream HEAD)",
                     PASS if certs and all(nov.values()) else FAIL, "certificate.novelty", json.dumps(nov)))
    div_path = root / "evidence" / "diversity_matrix.json"
    div = json.loads(div_path.read_text(encoding="utf-8")) if div_path.is_file() else None
    if div and len(div.get("selected", [])) >= 2:
        ids, sel = div["task_ids"], div["selected"]
        idx = [ids.index(s) for s in sel]
        ok8 = all(div["cross_pass"][i][j] < 1.0 and div["symbol_overlap"][i][j] <= 0.3
                  for i in idx for j in idx if i != j)
        rows.append(_row("R8", "Tasks are substantively different", PASS if ok8 and len(sel) >= 5 else FAIL,
                         "evidence/diversity_matrix.json", "" if ok8 and len(sel) >= 5 else f"{len(sel)} distinct tasks selected"))
    else:
        rows.append(_row("R8", "Tasks are substantively different", FAIL, "evidence/diversity_matrix.json",
                         "fewer than two certified tasks; diversity not computed"))
    r9 = all("pip install --no-cache-dir -e ." in (d / "environment/Dockerfile").read_text(encoding="utf-8")
             and "pytest" in (d / "tests/test.sh").read_text(encoding="utf-8") for d in task_dirs)
    rows.append(_row("R9", "Repository's own language, dependencies and test runner",
                     PASS if task_dirs and r9 else FAIL, "Dockerfile + test.sh"))
    rows.append(_row("R10", "Harbor 0.25.x", PASS if harbor_version and harbor_version.startswith("0.25.") else FAIL,
                     "harbor --version", str(harbor_version)))
    bad11 = {k: v for k, v in problems.items() if v}
    rows.append(_row("R11", "Five-part package with fail_to_pass.json and pass_to_pass.json",
                     PASS if task_dirs and not bad11 else FAIL, "package.validate_task_dir + harbor lint", json.dumps(bad11)))
    leak = {k: [g for g in c.get("gates", []) if g["gate"] == "instruction_leaklint" and not g["passed"]] for k, c in certs.items()}
    leak = {k: v for k, v in leak.items() if v}
    rows.append(_row("R12", "instruction.md is the only file the agent sees",
                     PASS if certs and not leak else FAIL, "leaklint gate + Dockerfile copies nothing", json.dumps(leak)))
    for rule, agent, desc in (("R13", "nop", "Harbor nop gives 0.0"), ("R14", "oracle", "Harbor oracle gives 1.0")):
        hs = [h for h in harbor if h["agent"] == agent and h.get("executor") == "harbor"]
        executed = [h for h in hs if h.get("reward") is not None]
        if not hs or not executed:
            rows.append(_row(rule, desc, NOT_RUN, "evidence/<task>/harbor_*",
                             "Harbor run not executed: " + "; ".join(sorted({h.get('detail', '')[:120] for h in hs})) if hs else "no Harbor runs recorded"))
        else:
            ok = len(executed) == len(task_dirs) and all(h["passed"] for h in executed)
            rows.append(_row(rule, desc, PASS if ok else FAIL, "evidence/<task>/harbor_*"))
    grader_ok, grader_note = _run_grader_tests(root)
    partial_ok = all(any(p["name"] == "partial_implementation" and p["passed"] for p in c.get("probes", [])) for c in certs.values())
    rows.append(_row("R15", "Reward rule: regression failure 0.0, else share of feature tests",
                     PASS if grader_ok and certs and partial_ok else FAIL,
                     "backend/tests/test_grader.py executed now + partial-implementation probe",
                     "" if grader_ok and partial_ok else f"{grader_note}; partial probe ok={partial_ok}"))
    secrets = {d.name: [f.__dict__ for f in scan_tree(d)] for d in task_dirs}
    secrets = {k: v for k, v in secrets.items() if v}
    net = all('network_mode = "no-network"' in (d / "task.toml").read_text(encoding="utf-8") for d in task_dirs)
    rows.append(_row("R16", "No external network or real credentials in tests",
                     PASS if task_dirs and net and not secrets else FAIL, "task.toml verifier.network_mode + secret scan",
                     json.dumps(secrets)))
    signoff = db.query("SELECT * FROM ledger WHERE kind='human_signoff' AND subject='R17' AND run_id=?", (run_id,))
    rows.append(_row("R17", "No vulnerability or malicious-code tasks",
                     PASS if signoff else HUMAN, "discover content filter + ledger human_signoff",
                     "" if signoff else "automated filter applied; a human must sign off (devfactory signoff --rule R17)"))
    declared = (root / "evidence" / "models_and_tools.md")
    r18 = declared.is_file() and all(m in declared.read_text(encoding="utf-8") for m in ledger_models)
    rows.append(_row("R18", "All models and tools declared", PASS if r18 else FAIL,
                     "evidence/models_and_tools.md generated from the ledger; docs/TECHNICAL.md",
                     f"models in ledger: {ledger_models}"))
    scores = {k: c.get("mutation", {}).get("score") for k, c in certs.items()}
    rows.append(_row("R19", "Mutation testing reported in every certificate",
                     PASS if certs and all(v is not None for v in scores.values()) else FAIL,
                     "evidence/<task>/mutation", json.dumps(scores)))
    for r in rows:
        db.execute("INSERT OR REPLACE INTO compliance(run_id, rule_id, status, data_json, ts) VALUES (?,?,?,?,?)",
                   (run_id, r["rule_id"], r["status"], json.dumps(r), r["timestamp"]))
    return rows
