"""Frozen data contracts shared between modules (one owner per contract, see ARCHITECTURE.md).

Every stage reads and writes these models as JSON under ``runs/<run_id>/``; the database only
holds summaries and paths.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

HASH40 = re.compile(r"^[0-9a-f]{40}$")


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class TaskKind(StrEnum):
    FEATURE = "feature"
    BEHAVIOUR_CHANGE = "behaviour_change"


# ---------------------------------------------------------------- run config / manifest
class RunConfig(BaseModel):
    repo_url: str = "https://github.com/pallets/click"
    target: int = Field(5, ge=1, le=20)
    pool: int = Field(8, ge=1, le=40)
    max_rounds: int = Field(3, ge=1, le=10)
    max_repairs: int = Field(2, ge=0, le=5)
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_mode: Literal["live", "record", "replay"] = "replay"
    token_budget: int = Field(2_000_000, ge=1000)
    exec_timeout_sec: int = Field(900, ge=30, le=7200)
    release_tag: str | None = None
    run_harbor: bool = True
    seed: int = 20261206


class RunManifest(BaseModel):
    run_id: str
    created_at: str = Field(default_factory=utcnow)
    config: RunConfig
    devfactory_version: str
    seed: int
    llm: dict
    tool_versions: dict[str, str] = {}
    prompt_versions: dict[str, str] = {}
    repo_snapshot_ref: str | None = None


# ---------------------------------------------------------------- acquire / intel
class TestRunSummary(BaseModel):
    runner: str
    command: list[str]
    exit_code: int
    passed: int
    failed: int
    skipped: int
    errors: int
    duration_sec: float
    report_path: str | None = None
    environment: str = "native"


class RepoSnapshot(BaseModel):
    repo_url: str
    repo_id: str
    release_tag: str
    base_commit: str
    license: str
    license_file: str | None = None
    language: str
    framework: str
    test_runner: str
    dependencies: dict[str, str] = {}
    baseline: TestRunSummary | None = None
    clean_tree_fingerprint: str
    environment_image_digest: str | None = None
    checkout_path: str
    acquired_at: str = Field(default_factory=utcnow)

    @field_validator("base_commit")
    @classmethod
    def _full_hash(cls, v: str) -> str:
        if not HASH40.match(v):
            raise ValueError("base_commit must be a full 40-character lowercase hex hash")
        return v


class Symbol(BaseModel):
    name: str
    kind: Literal["function", "class", "method", "constant", "export"]
    file: str
    line: int
    public: bool = True
    doc: str | None = None


class Seam(BaseModel):
    id: str
    module: str
    description: str
    symbols: list[str]
    related_tests: list[str] = []
    evidence: str


class RepoIntel(BaseModel):
    repo_id: str
    base_commit: str
    files: int
    source_files: list[str]
    test_files: list[str]
    config_files: list[str]
    entry_points: list[str] = []
    build_system: str
    architecture_summary: str
    dependency_graph: dict[str, list[str]]
    external_dependencies: dict[str, str] = {}
    symbols: list[Symbol]
    test_inventory: dict[str, int]
    source_to_tests: dict[str, list[str]]
    seams: list[Seam]
    constraints: list[str] = []
    analysis_limits: list[str] = []


# ---------------------------------------------------------------- discover / spec
class Candidate(BaseModel):
    id: str
    kind: TaskKind
    title: str
    problem_statement: str
    target_behaviour: str
    affected_modules: list[str]
    affected_symbols: list[str]
    dependencies: list[str] = []
    complexity: Literal["low", "medium", "high"] = "medium"
    feasibility: float = Field(0.5, ge=0, le=1)
    testability: str = ""
    novelty_evidence: str = ""
    seam_id: str | None = None
    status: str = "proposed"
    rejection_reason: str | None = None
    round: int = 1


class AcceptanceCriterion(BaseModel):
    id: str
    text: str

    @field_validator("id")
    @classmethod
    def _ac_id(cls, v: str) -> str:
        if not re.match(r"^AC-\d+$", v):
            raise ValueError("criterion id must look like AC-1")
        return v


class TaskSpec(BaseModel):
    task_id: str
    candidate_id: str
    kind: TaskKind
    title: str
    context: str
    problem_statement: str
    requirements: list[str]
    acceptance_criteria: list[AcceptanceCriterion]
    behaviour: list[str] = []
    constraints: list[str] = []
    edge_cases: list[str] = []
    compatibility: list[str] = []
    instruction_md: str


# ---------------------------------------------------------------- build
class FileEdit(BaseModel):
    path: str
    search: str = ""
    replace: str


class TestSuite(BaseModel):
    feature_files: dict[str, str]  # repo-relative path -> content
    criteria_map: dict[str, list[str]]  # AC id -> test node ids
    fail_to_pass: list[str]
    pass_to_pass: list[str]


class RunResult(BaseModel):
    label: str
    outcomes: dict[str, str]
    exit_code: int
    collect_errors: list[str] = []
    duration_sec: float = 0.0
    crashed: bool = False
    log_tail: str = ""


class BuildResult(BaseModel):
    task_id: str
    patch: str
    touched_files: list[str]
    touched_symbols: list[str]
    suite: TestSuite
    base_f2p: RunResult
    base_p2p_ok: bool
    oracle_f2p: RunResult
    oracle_p2p: RunResult
    flake: dict = {}


# ---------------------------------------------------------------- proof
class Mutant(BaseModel):
    id: str
    file: str
    line: int
    operator: str
    description: str
    status: Literal["killed", "survived", "invalid", "timeout"]
    reward: float | None = None
    failing_tests: list[str] = []


class ProbeResult(BaseModel):
    name: str
    kind: str
    reward: float | None
    expected: str
    passed: bool
    detail: str = ""


class GateResult(BaseModel):
    gate: str
    mandatory: bool = True
    passed: bool
    detail: str


class Certificate(BaseModel):
    task_id: str
    candidate_id: str
    created_at: str = Field(default_factory=utcnow)
    base_commit: str
    traceability: dict[str, list[str]]
    criteria_covered: int
    criteria_total: int
    novelty: dict
    mutation: dict
    mutants: list[Mutant] = []
    probes: list[ProbeResult] = []
    flakiness: dict = {}
    diversity: dict = {}
    reference_solution: dict = {}
    gates: list[GateResult] = []
    overall: Literal["certified", "rejected", "draft"] = "draft"
    rejection_reasons: list[str] = []
    headline: str = ""


# ---------------------------------------------------------------- harbor
class HarborResult(BaseModel):
    task_id: str
    agent: Literal["nop", "oracle"]
    command: list[str]
    harbor_version: str | None
    job_dir: str | None
    exit_code: int | None
    reward: float | None
    expected: float
    passed: bool
    failure_class: str | None = None
    detail: str = ""
    duration_sec: float = 0.0
    timestamp: str = Field(default_factory=utcnow)
    executor: Literal["harbor", "native-test.sh"] = "harbor"
