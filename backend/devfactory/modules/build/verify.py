"""Module 5 (execution half) - run feature and regression tests at base and with the oracle.

Derives the exact ``fail_to_pass`` / ``pass_to_pass`` test ids from real executions:
  * F2P = feature tests that pass with the oracle and do not pass at the base commit.
  * P2P = existing tests that pass at base AND with the oracle (in the same environment).
"""

from __future__ import annotations

import re
from pathlib import Path

from devfactory.core.context import RunContext
from devfactory.core.exceptions import CandidateRejected, FailureClass
from devfactory.models.contracts import BuildResult, RunResult, TestSuite
from devfactory.sandbox import workspace as ws

AC_NAME = re.compile(r"::test_ac(\d+)_")


def criteria_map_from_ids(test_ids: list[str]) -> dict[str, list[str]]:
    m: dict[str, list[str]] = {}
    for tid in test_ids:
        hit = AC_NAME.search(tid)
        if hit:
            m.setdefault(f"AC-{int(hit[1])}", []).append(tid)
    return {k: sorted(v) for k, v in sorted(m.items(), key=lambda kv: int(kv[0][3:]))}


def base_suite(ctx: RunContext) -> RunResult:
    """Existing suite at the base commit, run once per run in a fresh clone (cached)."""
    if ctx._base_suite is not None:
        return ctx._base_suite
    cached = ctx.read_json("build/base_suite.json")
    if cached:
        ctx._base_suite = RunResult.model_validate(cached)
        return ctx._base_suite
    clone = ws.fresh_clone(ctx.pristine, ctx.snapshot.base_commit, ctx.work_dir, "base-suite")
    res = ctx.adapter.run_tests(ctx.get_runner(), ctx.env, clone, None,
                                ctx.work_dir / "reports" / "base_suite.json", "base_suite")
    if res.crashed:
        raise CandidateRejected("base suite runner crashed", failure_class=FailureClass.ENVIRONMENT)
    ctx.write_json("build/base_suite.json", res)
    ctx._base_suite = res
    return res


def write_feature_files(clone: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        p = ws_safe(clone, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")


def ws_safe(clone: Path, rel: str) -> Path:
    from devfactory.utils.paths import safe_join

    return safe_join(clone, rel)


def run_feature(ctx: RunContext, clone: Path, feature_files: dict[str, str], label: str,
                out: Path) -> RunResult:
    write_feature_files(clone, feature_files)
    try:
        return ctx.adapter.run_tests(ctx.get_runner(), ctx.env, clone, sorted(feature_files), out, label)
    finally:
        for rel in feature_files:
            ws_safe(clone, rel).unlink(missing_ok=True)


def verify_candidate(ctx: RunContext, task_id: str, feature_files: dict[str, str], patch: str,
                     touched_symbols: list[str]) -> BuildResult:
    base = ctx.snapshot.base_commit
    reports = ctx.work_dir / "reports" / task_id
    base_res = base_suite(ctx)
    base_pass = {t for t, o in base_res.outcomes.items() if o == "passed"}

    # ---- feature tests at base (must not pass)
    base_clone = ws.fresh_clone(ctx.pristine, base, ctx.work_dir / task_id, "base")
    base_f2p = run_feature(ctx, base_clone, feature_files, "base_f2p", reports / "base_f2p.json")
    if base_f2p.crashed:
        raise CandidateRejected("feature runner crashed at base", failure_class=FailureClass.ENVIRONMENT)
    ws.verify_clean(base_clone, base)

    # ---- oracle
    oracle_clone = ws.fresh_clone(ctx.pristine, base, ctx.work_dir / task_id, "oracle")
    ap = ws.apply_patch(oracle_clone, patch, ctx.work_dir / task_id / "solution.patch")
    if not ap.ok:
        raise CandidateRejected(f"solution patch does not apply: {ap.tail(800)}",
                                failure_class=FailureClass.REFERENCE_SOLUTION)
    oracle_f2p = run_feature(ctx, oracle_clone, feature_files, "oracle_f2p", reports / "oracle_f2p.json")
    oracle_p2p = ctx.adapter.run_tests(ctx.get_runner(), ctx.env, oracle_clone, None,
                                       reports / "oracle_p2p.json", "oracle_p2p")
    if oracle_f2p.crashed or oracle_p2p.crashed:
        raise CandidateRejected("test runner crashed on oracle", failure_class=FailureClass.ENVIRONMENT)

    feature_ids = sorted(oracle_f2p.outcomes)
    if not feature_ids:
        raise CandidateRejected(
            f"no feature tests collected with oracle: {oracle_f2p.collect_errors or oracle_f2p.log_tail[-400:]}",
            failure_class=FailureClass.TEST_GENERATION)
    failing_with_oracle = [t for t in feature_ids if oracle_f2p.outcomes[t] != "passed"]
    if failing_with_oracle:
        raise CandidateRejected(
            f"{len(failing_with_oracle)} feature tests fail with the reference solution: {failing_with_oracle[:5]}",
            failure_class=FailureClass.REFERENCE_SOLUTION)
    passing_at_base = [t for t in feature_ids if base_f2p.outcomes.get(t) == "passed"]
    f2p = [t for t in feature_ids if t not in passing_at_base]
    if not f2p:
        raise CandidateRejected("every feature test already passes at base (feature exists?)",
                                failure_class=FailureClass.TEST_GENERATION)
    broken = sorted(t for t in base_pass if oracle_p2p.outcomes.get(t) != "passed")
    if broken:
        raise CandidateRejected(f"reference solution breaks {len(broken)} regression tests: {broken[:5]}",
                                failure_class=FailureClass.REFERENCE_SOLUTION)
    p2p = sorted(base_pass)

    # ---- flakiness: repeat the oracle feature run
    flake_runs = []
    for i in range(max(0, ctx.settings.flake_repeats - 1)):
        ctx.check_cancel()
        r = run_feature(ctx, oracle_clone, feature_files, f"flake_{i + 2}", reports / f"flake_{i + 2}.json")
        flake_runs.append(r.outcomes)
    unstable = sorted({t for run in flake_runs for t in f2p if run.get(t) != "passed"})
    flake = {"repeats": ctx.settings.flake_repeats, "unstable_tests": unstable, "stable": not unstable}
    if unstable:
        raise CandidateRejected(f"flaky feature tests: {unstable[:5]}", failure_class=FailureClass.TEST_GENERATION)

    suite = TestSuite(feature_files=feature_files, criteria_map=criteria_map_from_ids(f2p),
                      fail_to_pass=f2p, pass_to_pass=p2p)
    return BuildResult(
        task_id=task_id,
        patch=patch,
        touched_files=ws.changed_files(patch),
        touched_symbols=touched_symbols,
        suite=suite,
        base_f2p=base_f2p,
        base_p2p_ok=True,
        oracle_f2p=oracle_f2p,
        oracle_p2p=RunResult(label="oracle_p2p", outcomes={}, exit_code=oracle_p2p.exit_code,
                             duration_sec=oracle_p2p.duration_sec,
                             log_tail=f"{sum(1 for o in oracle_p2p.outcomes.values() if o == 'passed')} passed"),
        flake={**flake, "dropped_passing_at_base": passing_at_base},
    )
