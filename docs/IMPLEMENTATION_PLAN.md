# Implementation plan and status

| # | Milestone | Status |
|---|---|---|
| 1 | Freeze Harbor 0.25 contract from source; R1–R19 matrix | done (`REQUIREMENTS_MATRIX.md`) |
| 2 | Core: config, errors, DB, sandbox, adapters (click), acquisition, intelligence | done, verified on click 8.5.1 |
| 3 | Grader, `test.sh`, packaging, leaklint, `harbor lint` | done, lint clean |
| 4 | TaskProof: verify, novelty, mutation, probes, certificate; diversity | done; golden task 16/16 gates |
| 5 | LLM layer: provider, cassettes, replay, budget, prompts; generation modules | done; untested live (no credentials) |
| 6 | Orchestrator (resumable stages, repairs, replacement), CLI | done; golden run end to end |
| 7 | REST + SSE API | done, tested |
| 8 | UI (11 pages) | done, verified against live API |
| 9 | Docs, Makefile, compliance automation | done |

## Remaining work (needs resources not available during development)

1. **Record cassettes**: `ant auth login` (or set `ANTHROPIC_API_KEY`), then `devfactory live --target 5`. This produces
   the five pipeline-generated tasks that R1 and R8 require. Then `devfactory replay` reproduces it offline.
2. **Harbor execution**: on a machine with Docker, `devfactory verify` must show nop 0.0 / oracle 1.0 (R13, R14).
3. **R17 sign-off** by a team member after reviewing the tasks: `devfactory signoff --rule R17`.
4. Confirm the open questions in `REQUIREMENTS_MATRIX.md` against the official guide (exact nop/oracle command,
   submission format, deadline).
5. Optional: wire the blind-solver probe (prompt exists); finish zod/jsoncpp adapters.
