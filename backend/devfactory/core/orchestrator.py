"""Module 7 - two-loop factory orchestrator.

setup:  acquire -> intel -> manifest
inner:  discover -> spec -> tests -> solution -> verify -> variants -> TaskProof   (per candidate,
        up to ``max_repairs`` repairs, rejected candidates recorded with reasons)
select: cross-pass diversity matrix over certified survivors -> distinct set of ``target``
outer:  publish -> harbor lint -> harbor nop/oracle -> replace failures with next distinct survivor
report: compliance.json, RUN_SUMMARY.md, failure cases, provenance - written in every outcome.

Every stage records status/timestamps/outputs; on resume a stage is skipped only if its
recorded outputs still exist on disk.
"""

from __future__ import annotations

import json
import secrets
import threading
import traceback
from datetime import UTC, datetime
from pathlib import Path

from devfactory import __version__
from devfactory.adapters import get_adapter
from devfactory.config import LLMMode, Settings
from devfactory.core.context import RunContext
from devfactory.core.exceptions import (
    BudgetExhausted,
    CandidateRejected,
    CassetteMissError,
    ConfigurationError,
    DevFactoryError,
    FailureClass,
    LLMError,
    RunCancelled,
)
from devfactory.core.task_builder import build_and_certify, patched_files, publish_task
from devfactory.database.db import Database
from devfactory.llm.base import TokenBudget
from devfactory.llm.prompt_registry import PromptRegistry
from devfactory.llm.recorder import CassetteStore, LLMClient
from devfactory.models.contracts import (
    BuildResult,
    Candidate,
    Certificate,
    HarborResult,
    RepoIntel,
    RepoSnapshot,
    RunConfig,
    RunManifest,
    StageStatus,
    TaskSpec,
    utcnow,
)
from devfactory.modules.acquire.acquire import acquire, validate_repo_url
from devfactory.modules.build import generate
from devfactory.modules.build.edits import apply_edits
from devfactory.modules.discover.discover import filter_candidates, mine_candidates
from devfactory.modules.package.package import render_instruction
from devfactory.modules.proof import diversity
from devfactory.modules.report.compliance import run_compliance
from devfactory.modules.report.reports import models_table, tool_versions, write_evidence
from devfactory.modules.spec.leaklint import instruction_leaks
from devfactory.modules.validate import harbor
from devfactory.sandbox import workspace as ws

STAGES = ["acquire", "intel", "factory", "select", "package", "validate", "report"]


def new_run_id(prefix: str = "run") -> str:
    return f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


class Orchestrator:
    def __init__(self, settings: Settings, db: Database | None = None):
        self.settings = settings
        settings.ensure_dirs()
        self.db = db or Database(settings.db_path)
        self.prompts = PromptRegistry(settings.prompts_dir)
        self._threads: dict[str, threading.Thread] = {}
        self._contexts: dict[str, RunContext] = {}

    # ------------------------------------------------------------------ lifecycle
    def create_run(self, config: RunConfig, mode: str = "factory") -> str:
        validate_repo_url(config.repo_url)
        if mode == "factory" and config.llm_mode in ("live", "record"):
            from devfactory.llm.providers.anthropic_provider import make_provider

            make_provider(config.llm_provider, config.llm_model, 60)  # fail fast on bad provider name
        run_id = new_run_id("golden" if mode == "golden" else config.llm_mode)
        self.db.create_run(run_id, config.repo_url, {**config.model_dump(), "mode": mode})
        (self.settings.runs_dir / run_id).mkdir(parents=True, exist_ok=True)
        for s in STAGES:
            self.db.upsert_stage(run_id, s, status=StageStatus.PENDING)
        return run_id

    def context(self, run_id: str) -> RunContext:
        if run_id not in self._contexts:
            self._contexts[run_id] = RunContext(run_id=run_id, settings=self.settings, db=self.db,
                                                run_dir=self.settings.runs_dir / run_id)
        return self._contexts[run_id]

    def start_background(self, run_id: str) -> None:
        if run_id in self._threads and self._threads[run_id].is_alive():
            raise ConfigurationError(f"run {run_id} is already executing")
        t = threading.Thread(target=self.execute, args=(run_id,), name=f"run-{run_id}", daemon=True)
        self._threads[run_id] = t
        t.start()

    def cancel(self, run_id: str) -> None:
        self.context(run_id).cancel_event.set()
        self.db.add_event(run_id, "warning", "control", "cancel requested")

    def pause(self, run_id: str) -> None:
        self.context(run_id).pause_event.set()
        self.db.update_run(run_id, status="paused")
        self.db.add_event(run_id, "info", "control", "pause requested (takes effect at the next checkpoint)")

    def resume(self, run_id: str) -> None:
        ctx = self.context(run_id)
        ctx.pause_event.clear()
        alive = run_id in self._threads and self._threads[run_id].is_alive()
        self.db.add_event(run_id, "info", "control", "resume requested")
        if alive:
            self.db.update_run(run_id, status="running")
        else:
            self.start_background(run_id)

    def is_alive(self, run_id: str) -> bool:
        return run_id in self._threads and self._threads[run_id].is_alive()

    # ------------------------------------------------------------------ stage helper
    def _stage(self, ctx: RunContext, name: str, fn, outputs_key: str | None = None):
        rec = next((s for s in self.db.stages(ctx.run_id) if s["name"] == name), None)
        if rec and rec["status"] == StageStatus.COMPLETED and rec["outputs_json"]:
            outs = json.loads(rec["outputs_json"])
            if all(Path(p).exists() for p in outs.get("files", [])):
                ctx.stage = name
                ctx.emit("stage", f"{name}: already completed, outputs verified - skipping", data={"resumed": True})
                return outs
            ctx.emit("stage", f"{name}: recorded as completed but outputs missing - re-running", level="warning")
        ctx.check_cancel()
        ctx.stage = name
        attempts = (rec or {}).get("attempts", 0) + 1
        self.db.upsert_stage(ctx.run_id, name, status=StageStatus.RUNNING, started_at=utcnow(), attempts=attempts,
                             error_json=None)
        self.db.update_run(ctx.run_id, current_stage=name, status="running")
        ctx.emit("stage", f"{name}: started")
        try:
            outs = fn() or {}
        except Exception as e:
            err = e.to_dict() if isinstance(e, DevFactoryError) else {
                "error": type(e).__name__, "message": str(e), "failure_class": str(FailureClass.ENVIRONMENT)}
            err["traceback"] = traceback.format_exc()[-3000:]
            status = StageStatus.CANCELLED if isinstance(e, RunCancelled) else StageStatus.FAILED
            self.db.upsert_stage(ctx.run_id, name, status=status, finished_at=utcnow(), error_json=err)
            ctx.emit("stage", f"{name}: {status} - {err['message']}", level="error", data=err)
            raise
        self.db.upsert_stage(ctx.run_id, name, status=StageStatus.COMPLETED, finished_at=utcnow(), outputs_json=outs)
        ctx.emit("stage", f"{name}: completed", data={k: v for k, v in outs.items() if k != "files"})
        return outs

    # ------------------------------------------------------------------ main entry
    def execute(self, run_id: str) -> dict:
        run = self.db.get_run(run_id)
        if run is None:
            raise ConfigurationError(f"unknown run {run_id}")
        cfg_all = json.loads(run["config_json"])
        mode = cfg_all.pop("mode", "factory")
        config = RunConfig.model_validate(cfg_all)
        ctx = self.context(run_id)
        ctx.cancel_event.clear()
        self.settings.exec_timeout_sec = config.exec_timeout_sec
        self.db.update_run(run_id, status="running", error_json=None)
        state: dict = {"selected": [], "certs": {}, "harbor": [], "outcome": "running"}
        try:
            self._setup(ctx, config)
            if mode == "golden":
                self._stage(ctx, "factory", lambda: self._golden_loop(ctx, state))
            else:
                self._stage(ctx, "factory", lambda: self._factory_loop(ctx, config, state))
            self._stage(ctx, "select", lambda: self._select(ctx, config, state))
            self._stage(ctx, "package", lambda: self._package(ctx, state))
            self._stage(ctx, "validate", lambda: self._validate(ctx, config, state))
            n = len(state["selected"])
            state["outcome"] = ("success" if n >= config.target else
                                f"partial: {n}/{config.target} certified distinct tasks")
            if mode == "golden":
                state["outcome"] = f"golden task {'certified' if n else 'rejected'}"
            status = "completed"
        except RunCancelled:
            state["outcome"], status = "cancelled", "cancelled"
        except BudgetExhausted as e:
            state["outcome"], status = f"budget exhausted: {e}", "completed"
        except CassetteMissError as e:
            state["outcome"], status = f"replay cassette miss: {e}", "failed"
            self.db.update_run(run_id, error_json=e.to_dict())
        except Exception as e:  # report is still written
            state["outcome"], status = f"failed: {e}", "failed"
            self.db.update_run(run_id, error_json=e.to_dict() if isinstance(e, DevFactoryError)
                               else {"error": type(e).__name__, "message": str(e)})
        try:
            ctx.cancel_event.clear()
            self._stage(ctx, "report", lambda: self._report(ctx, state))
        except Exception as e:  # pragma: no cover - last resort
            ctx.emit("report", f"report generation failed: {e}", level="error")
        summary = {"outcome": state["outcome"], "selected": state["selected"],
                   "certified": [k for k, c in state["certs"].items() if c.get("overall") == "certified"]}
        self.db.update_run(run_id, status=status, summary_json=summary, current_stage=None)
        ctx.stage = None
        ctx.emit("run", f"run {status}: {state['outcome']}", level="info" if status == "completed" else "error")
        return summary

    # ------------------------------------------------------------------ setup
    def _setup(self, ctx: RunContext, config: RunConfig) -> None:
        def do_acquire():
            snap, env = acquire(config.repo_url, self.settings, ctx.run_dir, config.release_tag, log=ctx.log)
            ctx.write_json("repo_snapshot.json", snap)
            ctx.write_json("test_env.json", {"kind": env.kind, "python": env.python, "info": env.info})
            self.db.execute(
                "INSERT OR REPLACE INTO repositories(id, url, release_tag, base_commit, license, language,"
                " snapshot_path, intel_path, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (snap.repo_id, snap.repo_url, snap.release_tag, snap.base_commit, snap.license, snap.language,
                 str(ctx.run_dir / "repo_snapshot.json"), None, utcnow()))
            self.db.update_run(ctx.run_id, base_commit=snap.base_commit)
            return {"files": [str(ctx.run_dir / "repo_snapshot.json")], "base_commit": snap.base_commit,
                    "release_tag": snap.release_tag, "baseline_passed": snap.baseline.passed if snap.baseline else None}

        self._stage(ctx, "acquire", do_acquire)
        ctx.snapshot = RepoSnapshot.model_validate(ctx.read_json("repo_snapshot.json"))
        env_json = ctx.read_json("test_env.json")
        from devfactory.adapters.base import TestEnv

        ctx.env = TestEnv(kind=env_json["kind"], python=env_json["python"], info=env_json["info"])
        ctx.adapter = get_adapter(ctx.snapshot.repo_id, self.settings.allow_experimental_adapters)
        if ws.head(ctx.pristine) != ctx.snapshot.base_commit:  # resumed run after another run moved HEAD
            ws.git(["checkout", "-q", "--detach", ctx.snapshot.base_commit], ctx.pristine)
        ws.verify_clean(ctx.pristine, ctx.snapshot.base_commit)

        def do_intel():
            intel = ctx.adapter.analyze(ctx.snapshot)
            p = ctx.write_json("repo_intel.json", intel)
            self.db.execute("UPDATE repositories SET intel_path=? WHERE id=?", (str(p), ctx.snapshot.repo_id))
            manifest = RunManifest(
                run_id=ctx.run_id, config=RunConfig.model_validate(
                    {k: v for k, v in json.loads(self.db.get_run(ctx.run_id)["config_json"]).items() if k != "mode"}),
                devfactory_version=__version__, seed=self.settings.seed,
                llm={"provider": self.settings.llm_provider, "model": self.settings.llm_model,
                     "effort": self.settings.llm_effort},
                tool_versions=tool_versions(harbor.harbor_version(), ctx.env.info),
                prompt_versions=self.prompts.versions(), repo_snapshot_ref=str(ctx.run_dir / "repo_snapshot.json"))
            ctx.write_json("manifest.json", manifest)
            return {"files": [str(p), str(ctx.run_dir / "manifest.json")], "symbols": len(intel.symbols),
                    "seams": len(intel.seams), "test_files": len(intel.test_files)}

        self._stage(ctx, "intel", do_intel)

    # ------------------------------------------------------------------ inner loop (golden)
    def _golden_loop(self, ctx: RunContext, state: dict) -> dict:
        from devfactory.core.golden import run_golden

        spec, build, cert, draft = run_golden(ctx)
        cand = {"id": spec.candidate_id, "kind": str(spec.kind), "title": spec.title, "round": 1,
                "status": "certified" if cert.overall == "certified" else "rejected",
                "rejection_reason": "; ".join(cert.rejection_reasons) or None, "task_id": spec.task_id}
        self.db.upsert_candidate(ctx.run_id, cand)
        ctx.write_json(f"candidates/{spec.task_id}/spec.json", spec)
        state["certs"][spec.task_id] = cert.model_dump(mode="json")
        self._record_native_probes(ctx, cert)
        return {"files": [str(ctx.run_dir / "candidates" / spec.task_id / "certificate.json")],
                "certified": [spec.task_id] if cert.overall == "certified" else []}

    # ------------------------------------------------------------------ inner loop (factory)
    def _llm(self, ctx: RunContext, config: RunConfig) -> LLMClient:
        budget = TokenBudget(config.token_budget)

        def on_call(entry: dict) -> None:
            self.db.ledger(ctx.run_id, "llm_call", "devfactory", entry["prompt_id"], entry)
            ctx.emit("llm", f"{entry['prompt_id']} via {entry['model']} "
                            f"({'cassette' if entry['from_cassette'] else 'live'}; "
                            f"{entry['input_tokens']}+{entry['output_tokens']} tokens)")

        return LLMClient(LLMMode(config.llm_mode), config.llm_provider, config.llm_model,
                         CassetteStore(self.settings.cassettes_dir), budget, on_call=on_call)

    def _factory_loop(self, ctx: RunContext, config: RunConfig, state: dict) -> dict:
        llm = self._llm(ctx, config)
        intel = RepoIntel.model_validate(ctx.read_json("repo_intel.json"))
        effort = self.settings.llm_effort
        avoid: list[str] = []
        certified: dict[str, BuildResult] = {}
        for round_no in range(1, config.max_rounds + 1):
            ctx.check_cancel()
            ctx.emit("round", f"mining round {round_no}: asking for {config.pool} candidates")
            cands = mine_candidates(llm, self.prompts, ctx.snapshot, intel, config.pool, round_no, avoid, effort)
            cands = filter_candidates(cands, intel, ctx.snapshot, avoid)
            for c in cands:
                self.db.upsert_candidate(ctx.run_id, c.model_dump(mode="json"))
                ctx.emit("candidate", f"{c.id} {c.status}: {c.title}" + (f" ({c.rejection_reason})" if c.rejection_reason else ""),
                         data={"candidate": c.id})
            for c in [c for c in cands if c.status == "accepted"]:
                ctx.check_cancel()
                result = self._build_candidate(ctx, config, llm, c, intel, effort)
                avoid += c.affected_symbols
                if result:
                    build, cert = result
                    state["certs"][cert.task_id] = cert.model_dump(mode="json")
                    if cert.overall == "certified":
                        certified[cert.task_id] = build
            ctx.emit("round", f"round {round_no} done: {len(certified)} certified so far")
            if len(certified) >= config.target:
                d = diversity.compute(ctx, certified)
                scores = {k: state["certs"][k]["mutation"].get("score") or 0 for k in certified}
                if diversity.select_distinct(d, config.target, scores):
                    break
                ctx.emit("round", "no fully distinct set yet - mining again with survivors' symbols avoided",
                         level="warning")
            avoid = sorted(set(avoid) | {s.split(":")[-1].split(".")[0] for b in certified.values() for s in b.touched_symbols})
        return {"files": [], "certified": sorted(certified)}

    def _build_candidate(self, ctx, config, llm, cand: Candidate, intel: RepoIntel, effort: str):
        task_id = f"df-{ctx.run_id[-4:]}-{cand.id}"
        repairs = 0
        note_tests = note_solution = None
        spec: TaskSpec | None = None
        tests = edits = None
        related = sorted({t for m in cand.affected_modules for t in intel.source_to_tests.get(m, [])})[:3]
        self.db.upsert_candidate(ctx.run_id, {**cand.model_dump(mode="json"), "status": "building"})
        while True:
            try:
                if spec is None:
                    spec = generate.write_spec(llm, self.prompts, ctx.snapshot, cand, task_id, effort)
                    spec.instruction_md = render_instruction(spec, ctx.snapshot)
                    leaks = instruction_leaks(spec.instruction_md, "")
                    if leaks:
                        raise CandidateRejected(f"instruction leak: {leaks}", failure_class=FailureClass.SECURITY)
                    ctx.write_json(f"candidates/{task_id}/spec.json", spec)
                if tests is None:
                    tests = generate.write_tests(llm, self.prompts, ctx.snapshot, spec, related, effort, note_tests)
                if edits is None:
                    edits = generate.write_solution(llm, self.prompts, ctx.snapshot, spec, cand.affected_modules,
                                                    effort, note_solution)
                clone = ws.fresh_clone(ctx.pristine, ctx.snapshot.base_commit, ctx.work_dir / task_id, "gen")
                apply_edits(clone, edits)
                patch = ws.diff(clone)
                if not patch.strip():
                    raise CandidateRejected("solution produced an empty diff", failure_class=FailureClass.REFERENCE_SOLUTION)
                feature = {ctx.adapter.feature_test_relpath(task_id): tests}

                def variants_fn(build: BuildResult, spec=spec):
                    return generate.write_variants(llm, self.prompts, spec, patched_files(ctx, task_id, build), effort)

                build, cert, _draft = build_and_certify(ctx, spec, feature, patch, variants_fn, origin="pipeline")
                if cert.overall != "certified" and repairs < config.max_repairs:
                    repairs += 1
                    weak = [g.gate for g in cert.gates if not g.passed]
                    note_tests = (f"TaskProof gates failed: {cert.rejection_reasons}. Strengthen the tests so each "
                                  "criterion's tests detect wrong implementations; keep them faithful to the criteria.")
                    ctx.emit("repair", f"{task_id}: repair {repairs}/{config.max_repairs} after gates {weak}", level="warning")
                    tests = None
                    continue
                status = "certified" if cert.overall == "certified" else "rejected"
                self.db.upsert_candidate(ctx.run_id, {**cand.model_dump(mode="json"), "status": status,
                                                      "task_id": task_id,
                                                      "rejection_reason": "; ".join(cert.rejection_reasons) or None},
                                         failure_class=None if status == "certified" else "taskproof_gate",
                                         repairs=repairs)
                self._record_native_probes(ctx, cert)
                ctx.emit("candidate", f"{task_id} {status}: {cert.headline}", data={"task_id": task_id})
                return build, cert
            except CandidateRejected as e:
                fc = e.failure_class
                if repairs < config.max_repairs and fc in (FailureClass.REFERENCE_SOLUTION, FailureClass.TEST_GENERATION):
                    repairs += 1
                    if fc == FailureClass.REFERENCE_SOLUTION:
                        note_solution, edits = str(e)[:3000], None
                    else:
                        note_tests, tests = str(e)[:3000], None
                    ctx.emit("repair", f"{task_id}: repair {repairs}/{config.max_repairs} after {fc}: {str(e)[:200]}",
                             level="warning")
                    continue
                self._reject(ctx, cand, task_id, str(e), str(fc), repairs)
                return None
            except (LLMError, ConfigurationError) as e:
                if isinstance(e, CassetteMissError | ConfigurationError):
                    raise
                self._reject(ctx, cand, task_id, f"LLM failure: {e}", str(FailureClass.LLM_PROVIDER), repairs)
                return None

    def _reject(self, ctx, cand: Candidate, task_id: str, reason: str, fc: str, repairs: int) -> None:
        self.db.upsert_candidate(ctx.run_id, {**cand.model_dump(mode="json"), "status": "rejected",
                                              "rejection_reason": reason[:2000], "task_id": task_id},
                                 failure_class=fc, repairs=repairs)
        ctx.emit("candidate", f"{task_id} rejected ({fc}): {reason[:300]}", level="warning")

    def _record_native_probes(self, ctx: RunContext, cert: Certificate) -> None:
        for p in cert.probes:
            if p.name in ("nop", "oracle"):
                hr = HarborResult(task_id=cert.task_id, agent=p.name, command=["bash", "tests/test.sh"],
                                  harbor_version=None, job_dir=p.detail, exit_code=0 if p.reward is not None else None,
                                  reward=p.reward, expected=0.0 if p.name == "nop" else 1.0, passed=p.passed,
                                  executor="native-test.sh", detail="package's own solve.sh/test.sh run natively")
                self.db.add_harbor_result(ctx.run_id, hr.model_dump(mode="json"))

    # ------------------------------------------------------------------ selection
    def _load_builds(self, ctx: RunContext, state: dict) -> dict[str, BuildResult]:
        if not state["certs"]:
            for p in sorted((ctx.run_dir / "candidates").glob("*/certificate.json")):
                c = json.loads(p.read_text(encoding="utf-8"))
                state["certs"][c["task_id"]] = c
        builds = {}
        for tid, c in state["certs"].items():
            if c.get("overall") == "certified":
                b = ctx.read_json(f"candidates/{tid}/build.json")
                if b:
                    builds[tid] = BuildResult.model_validate(b)
        return builds

    def _select(self, ctx: RunContext, config: RunConfig, state: dict) -> dict:
        builds = self._load_builds(ctx, state)
        if not builds:
            state["selected"] = []
            ctx.emit("select", "no certified candidates to select from", level="warning")
            return {"files": [], "selected": []}
        d = diversity.compute(ctx, builds)
        scores = {k: state["certs"][k]["mutation"].get("score") or 0 for k in builds}
        target = min(config.target, len(builds))
        sel = None
        for k in range(target, 0, -1):
            sel = diversity.select_distinct(d, k, scores)
            if sel:
                break
        state["selected"] = sel or []
        state["diversity"] = d.to_dict()
        payload = {**d.to_dict(), "selected": state["selected"], "run_id": ctx.run_id}
        p = ctx.write_json("diversity_matrix.json", payload)
        ev = self.settings.evidence_dir / "diversity_matrix.json"
        ev.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        for tid in builds:
            c = state["certs"][tid]
            c["diversity"] = {"selected": tid in state["selected"], "matrix": "evidence/diversity_matrix.json"}
        return {"files": [str(p)], "selected": state["selected"]}

    # ------------------------------------------------------------------ outer loop
    def _package(self, ctx: RunContext, state: dict) -> dict:
        if not state.get("selected"):
            sel = ctx.read_json("diversity_matrix.json")
            state["selected"] = (sel or {}).get("selected", [])
            self._load_builds(ctx, state)
        keep = set(state["selected"])
        for stale in [p for p in self.settings.tasks_dir.iterdir() if p.is_dir() and p.name not in keep]:
            ctx.emit("package", f"removing stale task folder from a previous run: {stale.name}", level="warning")
            ws.remove_tree(stale)
        files = []
        for tid in state["selected"]:
            cert = Certificate.model_validate(state["certs"][tid])
            final = publish_task(ctx, tid, ctx.run_dir / "drafts" / tid, cert)
            lint = harbor.lint(final)
            (self.settings.evidence_dir / tid / "harbor_lint.json").write_text(json.dumps(lint, indent=2), encoding="utf-8")
            if lint.get("ran") and not lint.get("ok"):
                ctx.emit("package", f"{tid}: harbor lint findings {lint.get('findings')}", level="warning")
            files.append(str(final))
            self.db.upsert_task({"id": tid, "run_id": ctx.run_id, "candidate_id": cert.candidate_id,
                                 "title": json.loads((ctx.run_dir / "candidates" / tid / "spec.json").read_text(encoding="utf-8"))["title"]
                                 if (ctx.run_dir / "candidates" / tid / "spec.json").is_file() else tid,
                                 "kind": "feature", "status": "certified", "task_dir": str(final),
                                 "certificate_path": str(self.settings.evidence_dir / tid / "certificate.json"),
                                 "mutation_score": cert.mutation.get("score"),
                                 "origin": "pipeline" if ctx.run_id.split("-")[0] != "golden" else "golden-human-authored"})
            self.db.ledger(ctx.run_id, "artifact", "devfactory", f"tasks/{tid}", {"stage": "package"})
        return {"files": files, "published": state["selected"]}

    def _validate(self, ctx: RunContext, config: RunConfig, state: dict) -> dict:
        version = harbor.harbor_version()
        results: list[dict] = []
        if not config.run_harbor:
            ctx.emit("validate", "Harbor runs disabled for this run (run_harbor=false)", level="warning")
            return {"files": [], "harbor_version": version, "executed": False}
        for tid in list(state["selected"]):
            task_dir = self.settings.tasks_dir / tid
            for agent in ("nop", "oracle"):
                ctx.check_cancel()
                jobs = self.settings.evidence_dir / tid / f"harbor_{agent}"
                jobs.mkdir(parents=True, exist_ok=True)
                hr = harbor.run_agent(task_dir, agent, jobs, tid)
                (jobs / "harbor_result.json").write_text(hr.model_dump_json(indent=2), encoding="utf-8")
                self.db.add_harbor_result(ctx.run_id, hr.model_dump(mode="json"))
                results.append(hr.model_dump(mode="json"))
                lvl = "info" if hr.passed else "warning"
                ctx.emit("harbor", f"{tid} {agent}: reward={hr.reward} expected={hr.expected} "
                                   f"({hr.failure_class or 'ok'}) {hr.detail[:160]}", level=lvl)
            functional = [r for r in results if r["task_id"] == tid and r["failure_class"] == str(FailureClass.FUNCTIONAL)]
            if functional:
                ctx.emit("harbor", f"{tid} failed Harbor functionally - dropping and selecting a replacement", level="warning")
                state["selected"].remove(tid)
                self._replace(ctx, config, state, tid)
        state["harbor"] = results
        return {"files": [], "harbor_version": version, "executed": any(r["reward"] is not None for r in results)}

    def _replace(self, ctx, config, state, dropped: str) -> None:
        d = state.get("diversity")
        if not d:
            return
        ids = d["task_ids"]
        res = diversity.DiversityResult(ids, d["cross_pass"], d["symbol_overlap"])
        for cand in ids:
            if cand in state["selected"] or cand == dropped:
                continue
            trial = state["selected"] + [cand]
            idx = [ids.index(t) for t in trial]
            if all(diversity.pair_ok(res, i, j) for i in idx for j in idx if i < j):
                state["selected"].append(cand)
                ctx.emit("harbor", f"replacement {cand} keeps the set distinct")
                return

    # ------------------------------------------------------------------ report
    def _report(self, ctx: RunContext, state: dict) -> dict:
        snapshot = ctx.read_json("repo_snapshot.json")
        manifest = ctx.read_json("manifest.json") or {"config": json.loads(self.db.get_run(ctx.run_id)["config_json"])}
        if not state["certs"]:
            self._load_builds(ctx, state)
        if not state["selected"]:
            state["selected"] = (ctx.read_json("diversity_matrix.json") or {}).get("selected", [])
        harbor_rows = [json.loads(r["data_json"]) for r in
                       self.db.query("SELECT data_json FROM harbor_results WHERE run_id=? ORDER BY id", (ctx.run_id,))]
        task_dirs = [self.settings.tasks_dir / t for t in state["selected"] if (self.settings.tasks_dir / t).is_dir()]
        version = harbor.harbor_version()
        tools = tool_versions(version, ctx.env.info if ctx.env else None)
        _, models = models_table(self.db)
        # write models table first so R18 can see it
        write_evidence(self.settings.root, self.db, ctx.run_id, manifest, snapshot, state["selected"],
                       state["certs"], harbor_rows, [], tools, state["outcome"])
        rows = run_compliance(self.db, ctx.run_id, snapshot, task_dirs,
                              {t: state["certs"][t] for t in state["selected"] if t in state["certs"]},
                              harbor_rows, version, models, self.settings.root)
        out = write_evidence(self.settings.root, self.db, ctx.run_id, manifest, snapshot, state["selected"],
                             state["certs"], harbor_rows, rows, tools, state["outcome"])
        rep = self.settings.reports_dir / f"{ctx.run_id}.md"
        rep.write_text(out["summary"].read_text(encoding="utf-8"), encoding="utf-8")
        return {"files": [str(p) for p in out.values()] + [str(rep)], "compliance": {r["rule_id"]: r["status"] for r in rows}}
