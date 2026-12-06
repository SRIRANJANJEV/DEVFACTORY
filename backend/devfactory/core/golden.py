"""Stage 2 golden task: a hand-built task pushed through the factory's own verify/package/TaskProof path.

Its inputs (spec, feature tests, reference patch, clause variants) live in ``golden/<name>/``
and are human-authored; the ledger records them as ``human_authored`` so the R1 compliance
check can tell them apart from pipeline output.
"""

from __future__ import annotations

import json
from pathlib import Path

from devfactory.core.context import RunContext
from devfactory.core.task_builder import build_and_certify
from devfactory.models.contracts import Certificate, TaskSpec


def load_golden(root: Path, name: str) -> tuple[TaskSpec, str, str, list[dict]]:
    d = root / "golden" / name
    spec = TaskSpec.model_validate_json((d / "spec.json").read_text(encoding="utf-8"))
    tests = (d / "feature_test.py").read_text(encoding="utf-8")
    patch = (d / "solution.patch").read_text(encoding="utf-8")
    variants = json.loads((d / "variants.json").read_text(encoding="utf-8"))["variants"]
    return spec, tests, patch, variants


def run_golden(ctx: RunContext, name: str = "bytesize"):
    spec, tests, patch, variants = load_golden(ctx.settings.root, name)
    for f in ("spec.json", "feature_test.py", "solution.patch", "variants.json"):
        ctx.db.ledger(ctx.run_id, "human_authored", "VISION X", f"golden/{name}/{f}",
                      {"reason": "Stage 2 golden task: hand-built to validate the packaging and grading path"})
    feature = {ctx.adapter.feature_test_relpath(spec.task_id): tests}
    build, cert, draft = build_and_certify(ctx, spec, feature, patch, variants, origin="golden-human-authored")
    return spec, build, cert, draft


def summarize(cert: Certificate) -> str:
    return f"{cert.overall}: {cert.headline}"
