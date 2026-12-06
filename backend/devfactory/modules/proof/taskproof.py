"""Module 6 - TaskProof: independent, execution-backed quality gates for one task.

No gate here is an LLM opinion. Each gate is a deterministic check or the result of
actually running the packaged ``test.sh`` / feature tests against a constructed variant.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

from devfactory.core.context import RunContext
from devfactory.models.contracts import (
    BuildResult,
    Certificate,
    FileEdit,
    GateResult,
    Mutant,
    ProbeResult,
    TaskSpec,
)
from devfactory.modules.build.edits import apply_edits
from devfactory.modules.build.verify import run_feature
from devfactory.modules.proof import pymutate
from devfactory.modules.spec.leaklint import leaklint
from devfactory.modules.validate.native import run_task_natively
from devfactory.sandbox import workspace as ws

MUTATION_THRESHOLD = 0.6
MAX_MUTANTS = 60


def traceability(spec: TaskSpec, build: BuildResult) -> tuple[dict[str, list[str]], GateResult]:
    cmap = {ac.id: build.suite.criteria_map.get(ac.id, []) for ac in spec.acceptance_criteria}
    missing = [k for k, v in cmap.items() if not v]
    orphan = [t for t in build.suite.fail_to_pass
              if not any(t in v for v in cmap.values())]
    ok = not missing and not orphan
    detail = "every criterion has tests" if ok else f"criteria without tests: {missing}; untagged tests: {orphan[:5]}"
    return cmap, GateResult(gate="criterion_traceability", passed=ok, detail=detail)


def novelty(ctx: RunContext, task_id: str, build: BuildResult) -> dict:
    """R7: feature tests must not pass on upstream default-branch HEAD."""
    pristine = ctx.pristine
    upstream = ws.git(["rev-parse", "origin/HEAD"], pristine)
    if not upstream.ok:
        upstream = ws.git(["rev-parse", "origin/main"], pristine)
    head = upstream.stdout.strip()
    evidence: dict = {"upstream_ref": "origin/HEAD", "upstream_commit": head}
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        return {**evidence, "novel": False, "confidence": "none", "detail": "cannot resolve upstream HEAD"}
    clone = ws.fresh_clone(pristine, head, ctx.work_dir / task_id, "upstream")
    res = run_feature(ctx, clone, build.suite.feature_files, "upstream_f2p",
                      ctx.work_dir / "reports" / task_id / "upstream_f2p.json")
    passed = [t for t in build.suite.fail_to_pass if res.outcomes.get(t) == "passed"]
    new_names = sorted(set(re.findall(r"^\+\s*(?:class|def)\s+([A-Za-z_]\w*)", build.patch, re.M)))
    history_hits = {}
    for name in new_names[:10]:
        h = ws.git(["log", "--all", "--oneline", "-S", name, "--", "src"], pristine, timeout=120)
        history_hits[name] = len([x for x in h.stdout.splitlines() if x.strip()])
    total = len(build.suite.fail_to_pass)
    novel = len(passed) < total
    return {
        **evidence,
        "f2p_passing_upstream": len(passed),
        "f2p_total": total,
        "upstream_collect_errors": res.collect_errors[:5],
        "new_symbols": new_names,
        "git_history_mentions": history_hits,
        "novel": novel,
        "confidence": "high" if not passed else ("medium" if novel else "none"),
        "detail": ("no feature test passes on upstream HEAD" if not passed
                   else f"{len(passed)}/{total} feature tests already pass upstream"),
    }


def mutation_testing(ctx: RunContext, task_id: str, build: BuildResult) -> tuple[list[Mutant], dict]:
    lines_by_file = {f: ls for f, ls in pymutate.added_lines(build.patch).items() if f.endswith(".py")
                     and not f.startswith("tests/")}
    clone = ws.fresh_clone(ctx.pristine, ctx.snapshot.base_commit, ctx.work_dir / task_id, "mutants")
    ap = ws.apply_patch(clone, build.patch, ctx.work_dir / task_id / "mutants.patch")
    if not ap.ok:
        return [], {"error": "patch failed to apply for mutation"}
    sites: list[tuple[str, pymutate.Site]] = []
    originals: dict[str, str] = {}
    for rel, lines in sorted(lines_by_file.items()):
        src = (clone / rel).read_text(encoding="utf-8")
        originals[rel] = src
        sites += [(rel, s) for s in pymutate.enumerate_sites(src, lines)]
    total_sites = len(sites)
    if len(sites) > MAX_MUTANTS:
        rnd = random.Random(ctx.settings.seed)
        sites = sorted(rnd.sample(sites, MAX_MUTANTS), key=lambda x: (x[0], x[1].index, x[1].operator))
    f2p = build.suite.fail_to_pass
    mutants: list[Mutant] = []
    for n, (rel, site) in enumerate(sites, 1):
        ctx.check_cancel()
        mid = f"M{n:03d}"
        mutated = pymutate.apply_site(originals[rel], site)
        if mutated is None:
            mutants.append(Mutant(id=mid, file=rel, line=site.line, operator=site.operator,
                                  description=site.description, status="invalid"))
            continue
        (clone / rel).write_text(mutated, encoding="utf-8", newline="\n")
        try:
            res = run_feature(ctx, clone, build.suite.feature_files, mid,
                              ctx.work_dir / "reports" / task_id / "mutants" / f"{mid}.json")
        finally:
            (clone / rel).write_text(originals[rel], encoding="utf-8", newline="\n")
        if res.crashed and "TIMEOUT" in res.log_tail:
            status = "timeout"
        elif res.crashed or (res.collect_errors and not res.outcomes):
            status = "invalid"  # mutant broke import/collection entirely: not a test-quality signal
        else:
            failing = [t for t in f2p if res.outcomes.get(t) != "passed"]
            status = "killed" if failing else "survived"
        passed = sum(1 for t in f2p if res.outcomes.get(t) == "passed")
        mutants.append(Mutant(
            id=mid, file=rel, line=site.line, operator=site.operator, description=site.description,
            status=status, reward=round(passed / len(f2p), 6) if status != "invalid" else None,
            failing_tests=[t for t in f2p if res.outcomes.get(t) != "passed"][:10] if status != "invalid" else [],
        ))
    killed = sum(1 for m in mutants if m.status in {"killed", "timeout"})
    survived = sum(1 for m in mutants if m.status == "survived")
    invalid = sum(1 for m in mutants if m.status == "invalid")
    valid = killed + survived
    summary = {
        "tool": "devfactory.pymutate (diff-scoped AST operators)",
        "sites_found": total_sites,
        "sampled": len(sites),
        "total": len(mutants),
        "killed": killed,
        "survived": survived,
        "invalid": invalid,
        "timeouts": sum(1 for m in mutants if m.status == "timeout"),
        "score": round(killed / valid, 4) if valid else None,
        "threshold": MUTATION_THRESHOLD,
        "note": "survivors may include equivalent mutants; they are counted as survived, never killed",
    }
    return mutants, summary


def _edit_mutator(edits: list[FileEdit], patch: str):
    def mutate(clone: Path) -> None:
        r = ws.apply_patch(clone, patch, clone.parent / f"{clone.name}.oracle.patch")
        if not r.ok:
            raise RuntimeError("oracle patch failed in probe")
        apply_edits(clone, edits)
    return mutate


def _source_mutator(patch: str, transform):
    def mutate(clone: Path) -> None:
        r = ws.apply_patch(clone, patch, clone.parent / f"{clone.name}.oracle.patch")
        if not r.ok:
            raise RuntimeError("oracle patch failed in probe")
        for rel, lines in pymutate.added_lines(patch).items():
            if rel.endswith(".py") and not rel.startswith("tests/"):
                src = (clone / rel).read_text(encoding="utf-8")
                out = transform(src, lines)
                if out is not None:
                    (clone / rel).write_text(out, encoding="utf-8", newline="\n")
    return mutate


def run_probes(ctx: RunContext, task_dir: Path, build: BuildResult, mutants: list[Mutant],
               variants: list[dict]) -> list[ProbeResult]:
    probes: list[ProbeResult] = []

    nop = run_task_natively(ctx, task_dir, "nop")
    probes.append(ProbeResult(name="nop", kind="baseline", reward=nop["reward"], expected="== 0.0",
                              passed=nop["reward"] == 0.0, detail=nop["logs_dir"]))
    oracle = run_task_natively(ctx, task_dir, "oracle")
    probes.append(ProbeResult(name="oracle", kind="baseline", reward=oracle["reward"], expected="== 1.0",
                              passed=oracle["reward"] == 1.0, detail=oracle["logs_dir"]))

    stub = run_task_natively(ctx, task_dir, "custom", label="cheat-stub", mutate=_source_mutator(
        build.patch, lambda s, ls: pymutate.transform_functions(s, ls, "stub")))
    probes.append(ProbeResult(name="cheat_stubbed_feature", kind="cheat", reward=stub["reward"],
                              expected="== 0.0", passed=stub["reward"] == 0.0,
                              detail="changed functions replaced by raise NotImplementedError"))
    passthru = run_task_natively(ctx, task_dir, "custom", label="cheat-passthrough", mutate=_source_mutator(
        build.patch, lambda s, ls: pymutate.transform_functions(s, ls, "passthrough")))
    probes.append(ProbeResult(name="cheat_hardcoded_passthrough", kind="cheat", reward=passthru["reward"],
                              expected="< 1.0", passed=passthru["reward"] is not None and passthru["reward"] < 1.0,
                              detail="changed functions return their input unchanged"))

    # partial implementation: a mutant that kills some but not all feature tests
    partial_src = next((m for m in sorted(mutants, key=lambda m: abs((m.reward or 0) - 0.5))
                        if m.status == "killed" and m.reward is not None and 0 < m.reward < 1), None)
    if partial_src is None:
        probes.append(ProbeResult(name="partial_implementation", kind="partial", reward=None,
                                  expected="0 < r < 1", passed=False,
                                  detail="no mutant passes a strict subset of feature tests"))
    else:
        rel = partial_src.file
        site_lines = pymutate.added_lines(build.patch)[rel]

        def mutate(clone: Path, rel=rel, m=partial_src, site_lines=site_lines) -> None:
            ws.apply_patch(clone, build.patch, clone.parent / f"{clone.name}.oracle.patch")
            src = (clone / rel).read_text(encoding="utf-8")
            site = next(s for s in pymutate.enumerate_sites(src, site_lines)
                        if s.line == m.line and s.operator == m.operator)
            (clone / rel).write_text(pymutate.apply_site(src, site), encoding="utf-8", newline="\n")

        part = run_task_natively(ctx, task_dir, "custom", label="partial", mutate=mutate)
        r = part["reward"]
        ok = r is not None and 0 < r < 1 and abs(r - (partial_src.reward or -1)) < 1e-5
        probes.append(ProbeResult(name="partial_implementation", kind="partial", reward=r,
                                  expected=f"0 < r < 1 and == {partial_src.reward}", passed=ok,
                                  detail=f"oracle + mutant {partial_src.id} ({partial_src.description})"))

    for v in variants:
        ac = v["criterion"]
        edits = [FileEdit(**e) for e in v["edits"]]
        try:
            res = run_task_natively(ctx, task_dir, "custom", label=f"clause-{ac}",
                                    mutate=_edit_mutator(edits, build.patch))
            detail_json = json.loads(res["detail"]) if res["detail"].startswith("{") else {}
            r = res["reward"]
            mapped = set(build.suite.criteria_map.get(ac, []))
            f2p_res = Path(res["logs_dir"]) / "f2p.json"
            failing = set()
            if f2p_res.is_file():
                outs = json.loads(f2p_res.read_text(encoding="utf-8"))["outcomes"]
                failing = {t for t in mapped if outs.get(t) != "passed"}
            ok = r is not None and r < 1.0 and bool(failing)
            probes.append(ProbeResult(
                name=f"clause_violation_{ac}", kind="clause_variant", reward=r, expected=f"< 1.0 and an {ac} test fails",
                passed=ok, detail=f"{v.get('description', '')}; {len(failing)}/{len(mapped)} {ac} tests fail; "
                                  f"p2p_failed={detail_json.get('p2p_failed_or_missing')}"))
        except Exception as e:  # variant could not be constructed: recorded, not hidden
            probes.append(ProbeResult(name=f"clause_violation_{ac}", kind="clause_variant", reward=None,
                                      expected="< 1.0", passed=False, detail=f"variant not applicable: {e}"))
    return probes


def certify(ctx: RunContext, spec: TaskSpec, build: BuildResult, task_dir: Path,
            variants: list[dict]) -> Certificate:
    cmap, trace_gate = traceability(spec, build)
    ctx.log(f"{spec.task_id}: novelty check against upstream HEAD")
    nov = novelty(ctx, spec.task_id, build)
    ctx.log(f"{spec.task_id}: mutation testing")
    mutants, msum = mutation_testing(ctx, spec.task_id, build)
    ctx.log(f"{spec.task_id}: probes (nop, oracle, cheats, partial, clause variants)")
    probes = run_probes(ctx, task_dir, build, mutants, variants)
    leaks = leaklint(task_dir, build.patch)

    gates = [
        trace_gate,
        GateResult(gate="instruction_leaklint", passed=not leaks, detail="; ".join(leaks) or "no leaks"),
        GateResult(gate="upstream_novelty", passed=bool(nov.get("novel")), detail=nov.get("detail", "")),
        GateResult(gate="flake_free", passed=bool(build.flake.get("stable")),
                   detail=f"{build.flake.get('repeats')} oracle repeats; unstable={build.flake.get('unstable_tests')}"),
        GateResult(gate="mutation_score", passed=(msum.get("score") or 0) >= MUTATION_THRESHOLD,
                   detail=f"score={msum.get('score')} (killed {msum.get('killed')}/{msum.get('killed', 0) + msum.get('survived', 0)})"),
    ]
    for p in probes:
        gates.append(GateResult(gate=f"probe:{p.name}", passed=p.passed,
                                detail=f"reward={p.reward} expected {p.expected}"))
    if not variants:
        gates.append(GateResult(gate="clause_variants", passed=False, detail="no clause-violating variants supplied"))
    failed = [g for g in gates if g.mandatory and not g.passed]
    probe_map = {p.name: p.reward for p in probes}
    cert = Certificate(
        task_id=spec.task_id,
        candidate_id=spec.candidate_id,
        base_commit=ctx.snapshot.base_commit,
        traceability=cmap,
        criteria_covered=sum(1 for v in cmap.values() if v),
        criteria_total=len(cmap),
        novelty=nov,
        mutation=msum,
        mutants=mutants,
        probes=probes,
        flakiness=build.flake,
        reference_solution={"touched_files": build.touched_files, "touched_symbols": build.touched_symbols,
                            "f2p": len(build.suite.fail_to_pass), "p2p": len(build.suite.pass_to_pass)},
        gates=gates,
        overall="certified" if not failed else "rejected",
        rejection_reasons=[f"{g.gate}: {g.detail}" for g in failed],
        headline=(f"{spec.task_id}: nop {probe_map.get('nop')}, partial {probe_map.get('partial_implementation')}, "
                  f"oracle {probe_map.get('oracle')}; mutation score {msum.get('score')}; "
                  f"{len(build.suite.fail_to_pass)} F2P / {len(build.suite.pass_to_pass)} P2P tests"),
    )
    return cert


def certificate_markdown(cert: Certificate) -> str:
    lines = [f"# TaskProof certificate - {cert.task_id}", "", f"**Result:** {cert.overall.upper()}", "",
             f"> {cert.headline}", "", f"Base commit: `{cert.base_commit}`  ", f"Issued: {cert.created_at}", "",
             "## Gates", "", "| Gate | Result | Detail |", "|---|---|---|"]
    for g in cert.gates:
        lines.append(f"| {g.gate} | {'PASS' if g.passed else 'FAIL'} | {g.detail.replace('|', '/')} |")
    lines += ["", "## Criterion traceability", "", "| Criterion | Tests |", "|---|---|"]
    for ac, tests in cert.traceability.items():
        lines.append(f"| {ac} | {len(tests)} |")
    m = cert.mutation
    lines += ["", "## Mutation testing", "",
              f"Score **{m.get('score')}** - killed {m.get('killed')}, survived {m.get('survived')}, "
              f"invalid {m.get('invalid')}, timeouts {m.get('timeouts')} ({m.get('tool')}).", "",
              "| Mutant | Line | Operator | Status | F2P share passing |", "|---|---|---|---|---|"]
    for mu in cert.mutants:
        lines.append(f"| {mu.id} | {mu.file}:{mu.line} | {mu.description} | {mu.status} | {mu.reward} |")
    lines += ["", "## Probes", "", "| Probe | Reward | Expected | Result |", "|---|---|---|---|"]
    for p in cert.probes:
        lines.append(f"| {p.name} | {p.reward} | {p.expected} | {'PASS' if p.passed else 'FAIL'} |")
    if cert.rejection_reasons:
        lines += ["", "## Rejection reasons", "", *[f"- {r}" for r in cert.rejection_reasons]]
    return "\n".join(lines) + "\n"
