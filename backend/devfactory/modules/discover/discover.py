"""Module 3 - feature discovery: LLM proposes candidates, deterministic filters dispose (R6, R17)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, ValidationError

from devfactory.llm.base import LLMRequest, extract_json
from devfactory.llm.prompt_registry import PromptRegistry, wrap_untrusted
from devfactory.llm.recorder import LLMClient
from devfactory.models.contracts import Candidate, RepoIntel, RepoSnapshot
from devfactory.modules.spec.novelty import existing_names

BANNED = re.compile(
    r"\b(exploit|vulnerab\w*|malware|backdoor|keylog\w*|ransom\w*|credential (?:theft|steal\w*)|"
    r"bypass (?:auth\w*|security)|privilege escalation|bug ?fix|fix (?:a|the) bug|crash fix|regression fix|"
    r"https?://|network request|download|socket)\b",
    re.I,
)


class _RawCandidate(BaseModel):
    title: str
    kind: str
    problem_statement: str
    target_behaviour: str
    affected_modules: list[str]
    affected_symbols: list[str]
    dependencies: list[str] = []
    complexity: str = "medium"
    feasibility: float = 0.5
    testability: str = ""
    novelty_evidence: str = ""
    seam_id: str | None = None


def intel_digest(intel: RepoIntel, max_seams: int = 25) -> str:
    seams = "\n".join(
        f"- {s.id} {s.module}: {', '.join(s.symbols[:15])} (tests: {', '.join(s.related_tests[:4])})"
        for s in intel.seams[:max_seams]
    )
    return (f"{intel.architecture_summary}\n\nSeams:\n{seams}\n\nConstraints:\n"
            + "\n".join(f"- {c}" for c in intel.constraints))


def source_excerpt(checkout: Path, files: list[str], budget_chars: int = 60_000) -> str:
    parts, used = [], 0
    for rel in files:
        p = checkout / rel
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if used + len(text) > budget_chars:
            text = text[: max(0, budget_chars - used)] + "\n# ... truncated for length ...\n"
        parts.append(wrap_untrusted(rel, text))
        used += len(text)
        if used >= budget_chars:
            break
    return "\n\n".join(parts)


def mine_candidates(llm: LLMClient, prompts: PromptRegistry, snapshot: RepoSnapshot, intel: RepoIntel,
                    pool: int, round_no: int, avoid: list[str], effort: str) -> list[Candidate]:
    p = prompts.get("discover_candidates")
    key_files = sorted(intel.source_files, key=lambda f: -len(intel.source_to_tests.get(f, [])))[:4]
    user = (
        f"Repository: {snapshot.repo_id} at release {snapshot.release_tag} ({snapshot.base_commit}).\n"
        f"Language: {snapshot.language}; test runner: {snapshot.test_runner}.\n"
        f"Mining round: {round_no}. Propose exactly {pool} candidates.\n"
        f"Avoid these symbols (already used by surviving or rejected candidates): {json.dumps(sorted(avoid))}\n\n"
        f"Repository intelligence:\n{intel_digest(intel)}\n\n"
        f"Key source files:\n{source_excerpt(Path(snapshot.checkout_path), key_files, 40_000)}"
    )
    resp = llm.complete(LLMRequest("discover_candidates", p.version, p.system, user, max_tokens=32000,
                                   effort=effort, params={"pool": pool, "round": round_no}))
    data = extract_json(resp.text)
    raws = data.get("candidates", []) if isinstance(data, dict) else []
    out: list[Candidate] = []
    for i, raw in enumerate(raws, 1):
        cid = f"r{round_no}c{i:02d}"
        try:
            rc = _RawCandidate.model_validate(raw)
        except ValidationError as e:
            out.append(Candidate(id=cid, kind="feature", title=str(raw)[:80], problem_statement="",
                                 target_behaviour="", affected_modules=[], affected_symbols=[],
                                 status="rejected", rejection_reason=f"malformed candidate: {e.errors()[:1]}",
                                 round=round_no))
            continue
        kind = rc.kind if rc.kind in {"feature", "behaviour_change"} else "feature"
        cand = Candidate(id=cid, kind=kind, title=rc.title, problem_statement=rc.problem_statement,
                         target_behaviour=rc.target_behaviour, affected_modules=rc.affected_modules,
                         affected_symbols=rc.affected_symbols, dependencies=rc.dependencies,
                         complexity=rc.complexity if rc.complexity in {"low", "medium", "high"} else "medium",
                         feasibility=max(0.0, min(1.0, rc.feasibility)), testability=rc.testability,
                         novelty_evidence=rc.novelty_evidence, seam_id=rc.seam_id, round=round_no)
        if rc.kind not in {"feature", "behaviour_change"}:
            cand.status, cand.rejection_reason = "rejected", f"kind {rc.kind!r} is out of scope (R6)"
        out.append(cand)
    return out


def filter_candidates(cands: list[Candidate], intel: RepoIntel, snapshot: RepoSnapshot,
                      avoid: list[str]) -> list[Candidate]:
    known = {s.name.split(".")[-1] for s in intel.symbols} | {s.name for s in intel.symbols}
    sources = set(intel.source_files)
    seen_titles: set[str] = set()
    for c in cands:
        if c.status == "rejected":
            continue
        text = f"{c.title} {c.problem_statement} {c.target_behaviour}"
        if BANNED.search(text):
            c.status, c.rejection_reason = "rejected", f"out-of-scope content filter matched {BANNED.search(text).group(0)!r} (R6/R16/R17)"
        elif not c.affected_modules or not all(m in sources for m in c.affected_modules):
            c.status, c.rejection_reason = "rejected", f"affected modules not in source tree: {c.affected_modules}"
        elif set(c.affected_symbols) & set(avoid):
            c.status, c.rejection_reason = "rejected", f"overlaps avoided symbols {sorted(set(c.affected_symbols) & set(avoid))}"
        elif c.feasibility < 0.3:
            c.status, c.rejection_reason = "rejected", f"feasibility {c.feasibility} below 0.3"
        elif c.title.lower() in seen_titles:
            c.status, c.rejection_reason = "rejected", "duplicate title in pool"
        else:
            new_names = [s for s in c.affected_symbols if s.split(".")[-1] not in known]
            upstream = existing_names(Path(snapshot.checkout_path), [n.split(".")[-1] for n in new_names])
            if upstream:
                c.status, c.rejection_reason = "rejected", f"proposed names already exist upstream: {upstream}"
            else:
                c.status = "accepted"
                c.novelty_evidence = (c.novelty_evidence + f" | new names absent at base and upstream HEAD: {new_names}").strip(" |")
        seen_titles.add(c.title.lower())
    return cands
