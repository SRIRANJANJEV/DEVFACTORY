# Architecture

## Principles

1. **Proof over volume.** A task ships only if every mandatory TaskProof gate passed on executed evidence. Fewer
   than the target is an honest outcome. Padding the result is never allowed.
2. **Repository content is untrusted data.** It is passed to the LLM inside `<untrusted ...>` fences and never acted on
   as instructions. Generated code runs only in per-task scratch clones with a scrubbed environment.
3. **Reproducible by construction.** The commit is pinned to 40 hex characters. LLM calls are recorded to content-addressed
   cassettes, the seed is fixed and prompts are versioned. `devfactory repeat` checks normalised task hashes.
4. **Every claim has an artefact.** The UI and reports read only the database and evidence files.

## Components

| Layer | Module | Responsibility |
|---|---|---|
| Interface | `cli.py`, `api/` | CLI; FastAPI REST + SSE event stream; serves the built UI |
| Control | `core/orchestrator.py` | 7 resumable stages: acquire → intel → factory → select → package → validate → report |
| | `core/context.py` | per-run context: events, logs, cancel/pause, artefact paths |
| | `core/task_builder.py` | verify + TaskProof one candidate; publish certified task |
| State | `database/db.py` | SQLite (WAL): runs, stages, events, candidates, tasks, harbor_results, ledger, cassettes, compliance |
| Acquisition | `modules/acquire` | allow-listed URL, latest stable tag → commit, clean checkout, green baseline, licence, image digest |
| Intelligence | `modules/intel` | AST symbols, import graph, exports, test inventory, source→test map, seams, stated limits |
| Discovery | `modules/discover` | LLM candidate mining over intel digest + source excerpts; content filter (R17) |
| Generation | `modules/build/generate.py` | spec (3–7 ACs) → tests from criteria only → reference solution as search/replace edits → clause variants |
| Verification | `modules/build/verify.py` | F2P = feature tests failing at base and passing with oracle; P2P = base-green tests still green; flake repeats |
| TaskProof | `modules/proof` | traceability, novelty, diff-scoped mutation (`pymutate`), probes, certificate; diversity matrix and selection |
| Packaging | `modules/package` | Harbor 0.25 five-part layout, `task.toml` metadata, leaklint, secret scan, `harbor lint` |
| Validation | `modules/validate` | Harbor `nop`/`oracle` runs; native `test.sh` execution (labelled as such) |
| Reporting | `modules/report` | certificates, R1–R19 compliance, run summary, provenance, models/tools declaration |
| Adapters | `adapters/` | per-repository environment, test runner, result parsing (click verified; zod/jsoncpp experimental) |
| LLM | `llm/` | provider interface, Anthropic provider, cassette store, mode-aware client, token budget, prompt registry |
| Sandbox | `sandbox/` | native runner (scrubbed env, path checks), hardened Docker runner, git workspace helpers |

## Data flow per candidate

```
Candidate ─► TaskSpec (AC-1..n) ─► feature tests (test_acN_*) ─► FileEdits ─► patch
        │                                                         │
        └─ rejected with failure_class + reason ◄── repair ≤ 2 ◄──┤ verify: F2P/P2P, flakes
                                                                  ▼
                       TaskProof: traceability · leaklint · novelty · flake · mutation · probes
                                                                  ▼
                                                 certificate.json / .md (certified | rejected)
```

Then across certified tasks: a cross-pass matrix (task i's patch against task j's feature tests) plus symbol Jaccard
gives the distinct set. Replacements come from the next-best certified candidate. If a candidate fails Harbor
validation for a functional reason, the next one replaces it.

## Reward path inside a task

`tests/test.sh` restores `tests/` from `base_commit`, runs the P2P suite, copies the hidden feature test in, runs F2P,
then calls `tests/grader.py`. The grader writes `/logs/verifier/reward.txt`. Any P2P failure or missing P2P test → 0.0.
Otherwise the reward is passed F2P / expected F2P. A runner crash writes no reward, so Harbor reports a verifier error
and it is never scored as 0.

## Live updates and recovery

Every stage writes `events` rows. `/api/runs/{id}/stream` is SSE with `?after=<last id>`, so a browser refresh replays
only the missed events. On start-up the API marks runs that were active in a dead process as `interrupted`. Resume
skips a completed stage only if its output files still exist.
