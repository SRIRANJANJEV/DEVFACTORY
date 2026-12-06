"""Module 4/5 (generation half) - spec, tests from criteria only, reference solution, clause variants."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from devfactory.core.exceptions import CandidateRejected, FailureClass, LLMError
from devfactory.llm.base import LLMRequest, extract_json, parse_model
from devfactory.llm.prompt_registry import PromptRegistry, wrap_untrusted
from devfactory.llm.recorder import LLMClient
from devfactory.models.contracts import (
    AcceptanceCriterion,
    Candidate,
    FileEdit,
    RepoSnapshot,
    TaskSpec,
)
from devfactory.modules.discover.discover import source_excerpt


class _SpecOut(BaseModel):
    title: str
    context: str
    problem_statement: str
    requirements: list[str]
    acceptance_criteria: list[AcceptanceCriterion]
    behaviour: list[str] = []
    constraints: list[str] = []
    edge_cases: list[str] = []
    compatibility: list[str] = []


class _EditsOut(BaseModel):
    edits: list[FileEdit]
    summary: str = ""


def _style_example(checkout: Path, related_tests: list[str], max_lines: int = 80) -> str:
    for rel in related_tests:
        p = checkout / rel
        if p.is_file():
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[:max_lines]
            return wrap_untrusted(rel, "\n".join(lines))
    return ""


def write_spec(llm: LLMClient, prompts: PromptRegistry, snap: RepoSnapshot, cand: Candidate,
               task_id: str, effort: str) -> TaskSpec:
    p = prompts.get("write_spec")
    user = (f"Repository {snap.repo_id} {snap.release_tag}. Task kind: {cand.kind}.\n"
            f"Candidate:\n{json.dumps(cand.model_dump(include={'title', 'problem_statement', 'target_behaviour', 'affected_modules', 'affected_symbols'}), indent=1)}\n\n"
            f"Relevant source:\n{source_excerpt(Path(snap.checkout_path), cand.affected_modules, 50_000)}")
    out = parse_model(llm.complete(LLMRequest("write_spec", p.version, p.system, user, effort=effort,
                                              params={"candidate": cand.id})).text, _SpecOut)
    ids = [a.id for a in out.acceptance_criteria]
    if not 3 <= len(ids) <= 7 or ids != [f"AC-{i}" for i in range(1, len(ids) + 1)]:
        raise CandidateRejected(f"spec has malformed criteria ids {ids}", failure_class=FailureClass.TEST_GENERATION)
    return TaskSpec(task_id=task_id, candidate_id=cand.id, kind=cand.kind, instruction_md="", **out.model_dump())


def write_tests(llm: LLMClient, prompts: PromptRegistry, snap: RepoSnapshot, spec: TaskSpec,
                related_tests: list[str], effort: str, repair_note: str | None = None) -> str:
    p = prompts.get("write_tests")
    criteria = "\n".join(f"{a.id}: {a.text}" for a in spec.acceptance_criteria)
    user = (f"Repository {snap.repo_id} {snap.release_tag}; framework {snap.test_runner}.\n"
            f"Task: {spec.title}\n{spec.problem_statement}\n\nRequirements:\n"
            + "\n".join(f"- {r}" for r in spec.requirements)
            + f"\n\nAcceptance criteria:\n{criteria}\n\nEdge cases:\n"
            + "\n".join(f"- {e}" for e in spec.edge_cases)
            + f"\n\nExisting test style example:\n{_style_example(Path(snap.checkout_path), related_tests)}")
    if repair_note:
        user += f"\n\nA previous attempt was rejected for this reason; fix it:\n{repair_note}"
    data = extract_json(llm.complete(LLMRequest("write_tests", p.version, p.system, user, effort=effort,
                                                params={"task": spec.task_id, "repair": bool(repair_note)})).text)
    test = data.get("test_file") if isinstance(data, dict) else None
    if not isinstance(test, str) or "def test_ac" not in test:
        raise LLMError("test generation returned no test_ac* tests")
    try:
        compile(test, "feature_test.py", "exec")
    except SyntaxError as e:
        raise CandidateRejected(f"generated tests do not compile: {e}", failure_class=FailureClass.TEST_GENERATION) from e
    return test


def write_solution(llm: LLMClient, prompts: PromptRegistry, snap: RepoSnapshot, spec: TaskSpec,
                   files: list[str], effort: str, repair_note: str | None = None,
                   prompt_id: str = "write_solution", instruction: str | None = None) -> list[FileEdit]:
    p = prompts.get(prompt_id)
    body = instruction or (
        f"Task: {spec.title}\n{spec.problem_statement}\n\nRequirements:\n"
        + "\n".join(f"- {r}" for r in spec.requirements)
        + "\n\nAcceptance criteria:\n" + "\n".join(f"{a.id}: {a.text}" for a in spec.acceptance_criteria)
        + "\n\nConstraints:\n" + "\n".join(f"- {c}" for c in spec.constraints))
    user = f"{body}\n\nCurrent source files:\n{source_excerpt(Path(snap.checkout_path), files, 80_000)}"
    if repair_note:
        user += f"\n\nA previous attempt failed verification; fix it:\n{repair_note}"
    out = parse_model(llm.complete(LLMRequest(prompt_id, p.version, p.system, user, effort=effort,
                                              params={"task": spec.task_id, "repair": bool(repair_note)})).text,
                      _EditsOut)
    if not out.edits:
        raise CandidateRejected("solution has no edits", failure_class=FailureClass.REFERENCE_SOLUTION)
    return out.edits


def write_variants(llm: LLMClient, prompts: PromptRegistry, spec: TaskSpec, patched_files: dict[str, str],
                   effort: str) -> list[dict]:
    p = prompts.get("clause_variants")
    files = "\n\n".join(wrap_untrusted(k, v) for k, v in patched_files.items())
    user = ("Acceptance criteria:\n" + "\n".join(f"{a.id}: {a.text}" for a in spec.acceptance_criteria)
            + f"\n\nReference solution (patched files):\n{files}")
    data = extract_json(llm.complete(LLMRequest("clause_variants", p.version, p.system, user, effort=effort,
                                                params={"task": spec.task_id})).text)
    variants = data.get("variants", []) if isinstance(data, dict) else []
    clean = []
    for v in variants:
        try:
            clean.append({"criterion": str(v["criterion"]), "description": str(v.get("description", "")),
                          "edits": [FileEdit(**e).model_dump() for e in v["edits"]]})
        except (KeyError, TypeError, ValueError):
            continue
    return clean
