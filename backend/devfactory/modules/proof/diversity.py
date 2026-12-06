"""Behavioural diversity (R8): cross-pass matrix and touched-symbol overlap, then set selection.

cross_pass[i][j] = share of task j's F2P tests that pass when only task i's reference solution
is applied. Off-diagonal 1.0 means task i already implements task j's behaviour -> not distinct.
Sharing utilities is fine; only behavioural subsumption and heavy symbol overlap disqualify.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from devfactory.core.context import RunContext
from devfactory.models.contracts import BuildResult
from devfactory.modules.build.verify import run_feature
from devfactory.sandbox import workspace as ws

MAX_SYMBOL_OVERLAP = 0.3


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class DiversityResult:
    task_ids: list[str]
    cross_pass: list[list[float]]
    symbol_overlap: list[list[float]]

    def to_dict(self) -> dict:
        return {"task_ids": self.task_ids, "cross_pass": self.cross_pass, "symbol_overlap": self.symbol_overlap,
                "max_symbol_overlap": MAX_SYMBOL_OVERLAP,
                "rule": "no off-diagonal cross-pass of 1.0 and pairwise symbol Jaccard <= 0.3"}


def compute(ctx: RunContext, builds: dict[str, BuildResult]) -> DiversityResult:
    ids = sorted(builds)
    n = len(ids)
    cross = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for i, ti in enumerate(ids):
        clone = ws.fresh_clone(ctx.pristine, ctx.snapshot.base_commit, ctx.work_dir / "diversity", ti)
        ap = ws.apply_patch(clone, builds[ti].patch, ctx.work_dir / "diversity" / f"{ti}.patch")
        if not ap.ok:
            continue
        for j, tj in enumerate(ids):
            if i == j:
                continue
            ctx.check_cancel()
            res = run_feature(ctx, clone, builds[tj].suite.feature_files, f"x_{ti}_{tj}",
                              ctx.work_dir / "reports" / "diversity" / f"{ti}__{tj}.json")
            f2p = builds[tj].suite.fail_to_pass
            cross[i][j] = round(sum(1 for t in f2p if res.outcomes.get(t) == "passed") / len(f2p), 4)
    sym = [[round(jaccard(set(builds[a].touched_symbols), set(builds[b].touched_symbols)), 4) if a != b else 1.0
            for b in ids] for a in ids]
    return DiversityResult(ids, cross, sym)


def pair_ok(d: DiversityResult, i: int, j: int) -> bool:
    return (d.cross_pass[i][j] < 1.0 and d.cross_pass[j][i] < 1.0
            and d.symbol_overlap[i][j] <= MAX_SYMBOL_OVERLAP)


def select_distinct(d: DiversityResult, target: int, scores: dict[str, float]) -> list[str] | None:
    """Best set of ``target`` tasks with every pair distinct; None if no such set exists."""
    n = len(d.task_ids)
    k = min(target, n)
    best, best_key = None, None
    for combo in itertools.combinations(range(n), k):
        if all(pair_ok(d, i, j) for i, j in itertools.combinations(combo, 2)):
            overlap = sum(d.symbol_overlap[i][j] for i, j in itertools.combinations(combo, 2))
            quality = sum(scores.get(d.task_ids[i], 0.0) for i in combo)
            key = (overlap, -quality, [d.task_ids[i] for i in combo])
            if best_key is None or key < best_key:
                best, best_key = [d.task_ids[i] for i in combo], key
    return best
