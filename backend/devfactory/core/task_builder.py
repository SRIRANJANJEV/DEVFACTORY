"""Shared inner-loop routine: verify -> draft package -> TaskProof -> (later) final package.

Used identically for the hand-built golden task and for LLM-generated candidates, so the
golden task proves the very code path the factory uses.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

from devfactory.core.context import RunContext
from devfactory.models.contracts import BuildResult, Certificate, TaskSpec
from devfactory.modules.build.verify import verify_candidate
from devfactory.modules.package.package import render_instruction, validate_task_dir, write_task_dir
from devfactory.modules.proof import pymutate
from devfactory.modules.proof.taskproof import certificate_markdown, certify


def touched_symbols(oracle_clone: Path, patch: str) -> list[str]:
    out: list[str] = []
    for rel, lines in sorted(pymutate.added_lines(patch).items()):
        if rel.endswith(".py") and not rel.startswith("tests/") and (oracle_clone / rel).is_file():
            module = rel.removeprefix("src/").removesuffix(".py").replace("/", ".")
            syms = pymutate.changed_symbols((oracle_clone / rel).read_text(encoding="utf-8"), lines, module)
            out += syms or [f"{module}:<module>"]
    return out


def patched_files(ctx: RunContext, task_id: str, build: BuildResult) -> dict[str, str]:
    oracle = ctx.work_dir / task_id / "oracle"
    return {f: (oracle / f).read_text(encoding="utf-8") for f in build.touched_files if (oracle / f).is_file()}


def build_and_certify(ctx: RunContext, spec: TaskSpec, feature_files: dict[str, str], patch: str,
                      variants: list[dict] | Callable[[BuildResult], list[dict]],
                      origin: str) -> tuple[BuildResult, Certificate, Path]:
    if not spec.instruction_md:
        spec.instruction_md = render_instruction(spec, ctx.snapshot)
    ctx.log(f"{spec.task_id}: verifying at base and with reference solution")
    build = verify_candidate(ctx, spec.task_id, feature_files, patch, [])
    build.touched_symbols = touched_symbols(ctx.work_dir / spec.task_id / "oracle", patch)
    ctx.write_json(f"candidates/{spec.task_id}/build.json", build)
    if callable(variants):
        ctx.log(f"{spec.task_id}: generating clause-violating variants")
        variants = variants(build)
    ctx.write_json(f"candidates/{spec.task_id}/variants.json", {"variants": variants})

    draft = ctx.run_dir / "drafts" / spec.task_id
    write_task_dir(draft, spec, ctx.snapshot, ctx.adapter, build, ctx.run_id, origin)
    problems = validate_task_dir(draft, ctx.snapshot.base_commit)
    if problems:
        from devfactory.core.exceptions import CandidateRejected, FailureClass

        raise CandidateRejected(f"package schema problems: {problems}", failure_class=FailureClass.TEST_GENERATION)
    ctx.log(f"{spec.task_id}: TaskProof")
    cert = certify(ctx, spec, build, draft, variants)
    ctx.write_json(f"candidates/{spec.task_id}/certificate.json", cert)
    (ctx.run_dir / "candidates" / spec.task_id / "certificate.md").write_text(
        certificate_markdown(cert), encoding="utf-8")
    return build, cert, draft


def publish_task(ctx: RunContext, task_id: str, draft: Path, cert: Certificate, extra_evidence: dict | None = None) -> Path:
    """Copy a certified draft to tasks/<id> and its evidence to evidence/<id>."""
    final = ctx.settings.tasks_dir / task_id
    if final.exists():
        shutil.rmtree(final)
    shutil.copytree(draft, final)
    ev = ctx.settings.evidence_dir / task_id
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "certificate.json").write_text(json.dumps(cert.model_dump(mode="json"), indent=2), encoding="utf-8")
    (ev / "certificate.md").write_text(certificate_markdown(cert), encoding="utf-8")
    mut = ev / "mutation"
    mut.mkdir(exist_ok=True)
    (mut / "mutation_report.json").write_text(
        json.dumps({"summary": cert.mutation, "mutants": [m.model_dump() for m in cert.mutants]}, indent=2),
        encoding="utf-8")
    probes = ev / "probes"
    probes.mkdir(exist_ok=True)
    (probes / "probes.json").write_text(json.dumps([p.model_dump() for p in cert.probes], indent=2),
                                        encoding="utf-8")
    for k, v in (extra_evidence or {}).items():
        (ev / k).write_text(v if isinstance(v, str) else json.dumps(v, indent=2), encoding="utf-8")
    return final
