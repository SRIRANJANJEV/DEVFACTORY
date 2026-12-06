"""``devfactory`` command-line interface (works without the frontend)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys

from devfactory import TAGLINE, __version__
from devfactory.config import get_settings
from devfactory.core.exceptions import DevFactoryError

CLICK = "https://github.com/pallets/click"


def _orch():
    from devfactory.core.orchestrator import Orchestrator

    return Orchestrator(get_settings())


def cmd_doctor(args) -> int:
    from devfactory.core.doctor import run_doctor

    report = run_doctor(get_settings())
    width = max(len(c["name"]) for c in report["checks"])
    for c in report["checks"]:
        mark = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}[c["status"]]
        print(f"[{mark}] {c['name']:<{width}}  {c['detail']}")
    print(f"\nready for: {', '.join(report['ready_for']) or 'nothing'}")
    return 0 if report["ok"] else 1


def _run(mode: str, args, llm_mode: str | None = None) -> int:
    from devfactory.models.contracts import RunConfig

    o = _orch()
    if getattr(args, "resume", None):
        run_id = args.resume
    else:
        cfg = RunConfig(repo_url=args.repo, target=args.target, pool=args.pool, max_rounds=args.max_rounds,
                        max_repairs=args.max_repairs, llm_mode=llm_mode or "replay", llm_model=args.model,
                        token_budget=args.token_budget, release_tag=args.tag, run_harbor=not args.no_harbor)
        run_id = o.create_run(cfg, mode=mode)
    print(f"run {run_id} started ({mode}, llm={llm_mode or 'n/a'})")
    last = 0
    import threading

    t = threading.Thread(target=o.execute, args=(run_id,), daemon=True)
    t.start()
    while t.is_alive():
        t.join(1.0)
        for e in o.db.events(run_id, last):
            last = e["id"]
            print(f"  [{e['level']:<7}] {e['stage'] or '-':<9} {e['message']}")
    for e in o.db.events(run_id, last):
        print(f"  [{e['level']:<7}] {e['stage'] or '-':<9} {e['message']}")
    run = o.db.get_run(run_id)
    print(f"\nrun {run_id}: {run['status']}  {run['summary_json']}")
    print("evidence: evidence/RUN_SUMMARY.md, evidence/compliance.json")
    return 0 if run["status"] == "completed" else 1


def cmd_acquire(args) -> int:
    from devfactory.modules.acquire.acquire import acquire

    s = get_settings()
    s.ensure_dirs()
    out = s.runs_dir / "acquire"
    snap, env = acquire(args.repo, s, out, args.tag, run_tests=not args.skip_tests)
    out.mkdir(parents=True, exist_ok=True)
    (out / "repo_snapshot.json").write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    print(snap.model_dump_json(indent=2))
    return 0


def cmd_analyze(args) -> int:
    o = _orch()
    ctx = o.context(args.run_id)
    intel = ctx.read_json("repo_intel.json")
    if not intel:
        print(f"run {args.run_id} has no repo_intel.json yet", file=sys.stderr)
        return 1
    print(intel["architecture_summary"])
    print(f"symbols={len(intel['symbols'])} seams={len(intel['seams'])} tests={sum(intel['test_inventory'].values())}")
    return 0


def cmd_verify(args) -> int:
    """Re-run Harbor nop + oracle on the committed tasks/ only."""
    from devfactory.modules.validate import harbor

    s = get_settings()
    tasks = sorted(p for p in s.tasks_dir.iterdir() if (p / "task.toml").is_file()) if s.tasks_dir.is_dir() else []
    if not tasks:
        print("no tasks in tasks/")
        return 1
    print(f"harbor version: {harbor.harbor_version()}")
    ok = True
    for t in tasks:
        lint = harbor.lint(t)
        print(f"{t.name}: harbor lint {'ok' if lint.get('ok') else lint.get('findings') or lint.get('error')}")
        for agent in ("nop", "oracle"):
            jobs = s.evidence_dir / t.name / f"harbor_{agent}"
            jobs.mkdir(parents=True, exist_ok=True)
            hr = harbor.run_agent(t, agent, jobs, t.name)
            (jobs / "harbor_result.json").write_text(hr.model_dump_json(indent=2), encoding="utf-8")
            print(f"  {agent:<6} reward={hr.reward} expected={hr.expected} "
                  f"{'PASS' if hr.passed else 'FAIL'} {hr.failure_class or ''} {hr.detail[:120]}")
            ok &= hr.passed
    return 0 if ok else 1


def cmd_report(args) -> int:
    o = _orch()
    run = o.db.get_run(args.run_id)
    if not run:
        print(f"unknown run {args.run_id}", file=sys.stderr)
        return 1
    ctx = o.context(args.run_id)
    from devfactory.adapters.base import TestEnv

    env = ctx.read_json("test_env.json")
    if env:
        ctx.env = TestEnv(**env)
    state = {"selected": [], "certs": {}, "harbor": [], "outcome": (json.loads(run["summary_json"] or "{}")).get("outcome", run["status"])}
    out = o._report(ctx, state)
    print(json.dumps(out["compliance"], indent=1))
    print("wrote", *out["files"], sep="\n  ")
    return 0


def cmd_runs(args) -> int:
    o = _orch()
    for r in o.db.query("SELECT id, status, current_stage, created_at, summary_json FROM runs ORDER BY created_at DESC LIMIT 30"):
        print(f"{r['id']:<34} {r['status']:<10} {r['current_stage'] or '':<9} {r['created_at']}  {(r['summary_json'] or '')[:80]}")
    return 0


def cmd_signoff(args) -> int:
    o = _orch()
    o.db.ledger(args.run_id, "human_signoff", args.by, args.rule, {"reason": args.note})
    print(f"recorded human sign-off for {args.rule} on {args.run_id} by {args.by}")
    return 0


def cmd_repeat(args) -> int:
    """Run replay twice and compare normalised task-folder hashes."""
    from devfactory.modules.report.reports import normalized_task_hash

    s = get_settings()
    hashes = []
    for i in (1, 2):
        rc = _run("factory", args, "replay")
        snap = {p.name: normalized_task_hash(p) for p in sorted(s.tasks_dir.iterdir()) if p.is_dir()}
        hashes.append(snap)
        print(f"replay #{i}: exit={rc} tasks={len(snap)}")
    same = hashes[0] == hashes[1] and bool(hashes[0])
    out = s.evidence_dir / "determinism.json"
    out.write_text(json.dumps({"identical": same, "run1": hashes[0], "run2": hashes[1]}, indent=2), encoding="utf-8")
    print(f"determinism: {'IDENTICAL' if same else 'DIFFERENT'} -> {out}")
    return 0 if same else 1


def cmd_serve(args) -> int:
    import uvicorn

    uvicorn.run("devfactory.api.main:app", host=args.host, port=args.port, reload=False)
    return 0


def cmd_clean_workspace(args) -> int:
    s = get_settings()
    target = s.workspace_dir / "runs"
    if target.exists():
        shutil.rmtree(target)
    print(f"removed {target}")
    return 0


def _common(p: argparse.ArgumentParser) -> None:
    s = get_settings()
    p.add_argument("--repo", default=CLICK)
    p.add_argument("--target", type=int, default=s.default_target)
    p.add_argument("--pool", type=int, default=s.default_pool)
    p.add_argument("--max-rounds", type=int, default=s.max_rounds)
    p.add_argument("--max-repairs", type=int, default=s.max_repairs)
    p.add_argument("--model", default=s.llm_model)
    p.add_argument("--token-budget", type=int, default=s.token_budget)
    p.add_argument("--tag", default=None, help="release tag (default: latest stable)")
    p.add_argument("--no-harbor", action="store_true", help="skip Harbor nop/oracle runs")
    p.add_argument("--resume", default=None, metavar="RUN_ID", help="resume an existing run")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="devfactory", description=f"DEVFACTORY {__version__} - {TAGLINE}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check Python, Docker, Harbor 0.25.x, disk, provider config").set_defaults(fn=cmd_doctor)
    p = sub.add_parser("acquire", help="clone, pick release commit, run baseline")
    p.add_argument("--repo", default=CLICK)
    p.add_argument("--tag", default=None)
    p.add_argument("--skip-tests", action="store_true")
    p.set_defaults(fn=cmd_acquire)
    p = sub.add_parser("analyze", help="print repository intelligence of a run")
    p.add_argument("--run-id", required=True)
    p.set_defaults(fn=cmd_analyze)
    for name, mode, llm, help_ in (
        ("replay", "factory", "replay", "full pipeline from recorded LLM cassettes (no API key)"),
        ("live", "factory", "record", "full pipeline with live LLM calls, recording cassettes"),
        ("generate", "factory", "record", "alias of live"),
        ("golden", "golden", None, "run the hand-built golden task through verify/package/TaskProof/Harbor"),
    ):
        p = sub.add_parser(name, help=help_)
        _common(p)
        if name in ("live", "generate"):
            p.add_argument("--no-record", action="store_true", help="live calls without writing cassettes")
        p.set_defaults(fn=lambda a, m=mode, lm=llm: _run(m, a, ("live" if getattr(a, "no_record", False) else lm) if lm else None))
    sub.add_parser("verify", help="re-run Harbor nop + oracle on committed tasks/").set_defaults(fn=cmd_verify)
    p = sub.add_parser("report", help="regenerate evidence for a run")
    p.add_argument("--run-id", required=True)
    p.set_defaults(fn=cmd_report)
    sub.add_parser("runs", help="list runs").set_defaults(fn=cmd_runs)
    p = sub.add_parser("signoff", help="record a human sign-off (e.g. R17)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--rule", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_signoff)
    p = sub.add_parser("repeat", help="replay twice and compare task hashes")
    _common(p)
    p.set_defaults(fn=cmd_repeat)
    p = sub.add_parser("serve", help="start the API server (serves the built frontend too)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=cmd_serve)
    sub.add_parser("clean-workspace", help="delete per-run scratch clones").set_defaults(fn=cmd_clean_workspace)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except DevFactoryError as e:
        print(f"error [{e.failure_class}]: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
