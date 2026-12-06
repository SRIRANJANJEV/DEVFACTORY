# Technical reference

## Stack

| Part | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLite (WAL), uvicorn |
| CLI | `devfactory` (argparse) |
| Frontend | React 19, TypeScript 5.9, Vite 8, Tailwind 4, react-router 7 |
| Task format | Harbor 0.25.0 (`harbor` from PyPI, verified from source) |
| Test runner (click) | pytest 9.0.2, pinned from the repository's `uv.lock` |
| Base image | `python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64` |

## Models and tools declared (R18)

| Component | Model / tool | Use |
|---|---|---|
| LLM provider | Anthropic `claude-opus-5-5` (adaptive thinking, streaming, effort `high`) | discovery, spec, tests, solution, clause variants |
| Fallbacks | server-side refusal fallbacks (`server-side-fallback-2026-07-01`, `fallbacks="default"`) | a refused request may be answered by a fallback model; the answering model is recorded per call |
| Mutation | `devfactory.pymutate` (stdlib `ast`) | diff-scoped mutation testing |
| Validation | Harbor 0.25.0 | `harbor lint`, `harbor run --agent nop|oracle` |
| Static analysis | stdlib `ast`, `git grep`, `git log -S` | intel, novelty |

`evidence/models_and_tools.md` is generated per run from the ledger. It lists only what was actually called.

## task.toml

`schema_version = "1.4"`, `artifacts = ["/app"]` (separate verifier container), `[task] name = "visionx/<id>"`.
`[metadata]` holds repository, base_commit, base_tag, licence, language, test runner, kind, criteria, generator,
origin, run id and certificate. `[verifier]` has timeout 900, `environment_mode = "separate"` and
`network_mode = "no-network"`. `[agent]` has timeout 3600 and `user = "agent"`. `[environment]` has build 1800 s,
2 CPUs, 4096 MB memory, 10240 MB storage and workdir `/app`.

## TaskProof gates (all mandatory)

| Gate | Pass condition |
|---|---|
| criterion_traceability | every AC has ≥ 1 F2P test (`test_ac<N>_*` naming) |
| instruction_leaklint | no solution line ≥ 24 chars, no long code block, no hidden test names or private paths in the instruction; Dockerfile copies nothing private; no secrets |
| upstream_novelty | no F2P test passes on upstream `origin/HEAD` |
| flake_free | oracle run repeated `flake_repeats` times (default 3) with identical outcomes |
| mutation_score | ≥ 0.6 over at most 60 sampled diff-scoped mutants; invalid mutants are never counted as killed |
| probe:nop | reward == 0.0 |
| probe:oracle | reward == 1.0 |
| probe:cheat_stubbed_feature | changed functions raise `NotImplementedError` → reward == 0.0 |
| probe:cheat_hardcoded_passthrough | changed functions return their input → reward < 1.0 |
| probe:partial_implementation | a killed mutant with 0 < r < 1 replayed through the packaged `test.sh` yields the same r (±1e-5) |
| probe:clause_violation_AC-n | each clause-violating variant scores < 1.0 and fails at least one test mapped to that AC |

Probe rewards come from running the packaged `tests/test.sh` and `solution/solve.sh` natively under Git Bash. Results
are stored with `executor = "native-test.sh"` and are never presented as Harbor runs.

## Configuration

All settings come from `DEVFACTORY_*` environment variables or the server-side `.env` (see `.env.example`).
`GET /api/system/settings` returns them without secrets. It reports only `api_key_configured: true|false`.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/system/health`, `/doctor`, `/settings`, `/overview` | status, readiness, config, dashboard aggregates |
| POST | `/api/repositories/validate`, `/acquire` | allow-list check; clone + baseline |
| GET | `/api/repositories`, `/api/repositories/{id}/intelligence` | repositories, intel |
| POST | `/api/runs` | start a run (`mode: factory|golden`); 409 if one is active |
| GET | `/api/runs`, `/api/runs/{id}` (+ `/candidates`, `/tasks`, `/events`, `/diversity`) | run state |
| GET | `/api/runs/{id}/stream?after=N` | SSE event stream |
| POST | `/api/runs/{id}/pause`, `/resume`, `/cancel` | control |
| GET | `/api/tasks`, `/api/tasks/{id}` (+ `/file`, `/certificate`, `/proof`, `/harbor-results`) | tasks |
| POST | `/api/tasks/{id}/validate` | Harbor nop + oracle in the background |
| GET | `/api/compliance`, `/api/reports`, `/api/evidence`, `/api/evidence/file` | evidence |

Errors use one body shape, `{error, message, failure_class, ...}`. Security errors return 403, configuration errors and
cassette misses return 422.
