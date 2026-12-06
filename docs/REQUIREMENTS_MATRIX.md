# DEVFACTORY — Requirements Matrix

Sources, in priority order:

1. **Official Innodata participant guide** — *not available in this workspace.* Its rules are known here only
   as quoted in `DEVFACTORY Architecture v2 — aligned to the official Innodata guide.docx` (6 Dec 2026).
   Every row sourced only from the architecture doc is marked **(via arch-v2)** and must be re-checked
   against the guide text by a human before submission.
2. **Harbor 0.25.0 source code** — verified directly by installing `harbor==0.25.0` from PyPI and reading
   `harbor/models/task/{paths,config}.py`, `harbor/verifier/verifier.py`, `harbor/agents/oracle.py`,
   `harbor/lint/*` and `harbor run --help`.
3. **Architecture v2 doc** — design source.

## Frozen Harbor 0.25.0 contract (verified from source)

| Item | Verified value | Source |
|---|---|---|
| Task layout | `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh`, `tests/test.sh` | `models/task/paths.py` |
| Solution mount | `solution/` copied to `/solution` by the oracle agent | `agents/oracle.py` |
| Tests mount | `tests/` copied to `/tests` at verification only | `verifier/verifier.py` |
| Reward | `/logs/verifier/reward.txt` (float) or `reward.json`; empty/missing → verifier error (null) | `verifier/verifier.py`, `models/trial/paths.py` |
| task.toml | `schema_version`, `[metadata]` (free dict), `[verifier] timeout_sec`, `[agent] timeout_sec`, `[environment] build_timeout_sec, cpus, memory_mb, storage_mb, network_mode, workdir` | `models/task/config.py` |
| Network modes | `no-network`, `public`, `allowlist` | `NetworkMode` enum |
| Run command | `harbor run --path <task_dir> --agent nop\|oracle --jobs-dir <dir> --job-name <name>` | `harbor run --help` |
| Static check | `harbor lint <task_dir> --json` (no Docker needed) | `harbor lint --help` |
| Lint rules that shape templates | pip packages pinned with `==`; no runtime pytest install in verifier; no COPY of `tests/` or `solve.sh` into agent image | `lint/task.py` |

**Correction to arch-v2:** the arch doc calls the reward-crash state "null reward". In Harbor 0.25.0 an empty or
missing reward file raises a verifier error and the trial has no reward; DEVFACTORY classifies that as
`environment_crash`, which matches the intent.

**Unverified:** the guide's "exact command" for nop/oracle. DEVFACTORY uses the documented
`harbor run --path … --agent …` form and records the literal command line in every HarborResult so it can be
compared character-for-character once the guide is at hand.

## R1–R19 compliance matrix

| ID | Rule | Source | Enforced by | Automated check (implemented in `devfactory/modules/report/compliance.py`) | Status |
|---|---|---|---|---|---|
| R1 | Pipeline-generated tasks, not hand-crafted | via arch-v2 | ledger | Every task file has a ledger `artifact` row from a pipeline stage; `human_edit` rows listed in manual_fixes.md | Implemented |
| R2 | One of click / zod / jsoncpp | via arch-v2 | acquire | Remote URL in allow-list | Implemented |
| R3 | Real, recent, stable commit; all tests pass | via arch-v2 | acquire | Commit reachable from a release tag; baseline suite passes | Implemented (native runner; Docker path untested here) |
| R4 | 40-char base_commit | via arch-v2 | package | `^[0-9a-f]{40}$` and equals `git rev-parse HEAD` of clean checkout | Implemented |
| R5 | Never start from modified repo | via arch-v2 | package | Dockerfile clones + checks out base_commit, applies nothing; clean-tree fingerprint recorded | Implemented |
| R6 | Feature / behaviour change only | via arch-v2 | discover, spec | `kind ∈ {feature, behaviour_change}`; P2P all pass at base | Implemented |
| R7 | Feature not upstream | via arch-v2 | spec.novelty | F2P tests fail on upstream default-branch HEAD; `git log -S` symbol search | Implemented |
| R8 | Five substantively different tasks | via arch-v2 | proof.diversity | Cross-pass matrix has no off-diagonal full pass; symbol Jaccard ≤ 0.3 | Implemented |
| R9 | Repo's own language / deps / runner | via arch-v2 | adapters, templates | Dockerfile uses repo dev install; tests run with pytest (click) | Implemented for click only |
| R10 | Harbor 0.25.x | via arch-v2 | validate | `harbor --version` matches `0.25.*` | Implemented |
| R11 | Five-part package + F2P/P2P JSON | via arch-v2 | package | Folder schema check; JSON lists non-empty and disjoint; `harbor lint` | Implemented |
| R12 | instruction.md only visible file | via arch-v2 | spec.leaklint | No solution code in instruction; Dockerfile does not COPY solution/ or tests/ | Implemented |
| R13 | nop → 0.0 | via arch-v2 | validate | Harbor job reward == 0.0 | Implemented; **not executed here (no Docker)** |
| R14 | oracle → 1.0 | via arch-v2 | validate | Harbor job reward == 1.0 | Implemented; **not executed here (no Docker)** |
| R15 | Reward rule | via arch-v2 | grader | Grader unit tests: all-pass, P2P fail, partial, none collected, crash | Implemented + tested |
| R16 | No network / credentials in tests | via arch-v2 | package, sandbox | `network_mode = "no-network"` in task.toml; secret-pattern scan | Implemented |
| R17 | No vulnerability / malicious tasks | via arch-v2 | discover | Keyword filter, then **human sign-off** row | Implemented (needs human sign-off) |
| R18 | All models and tools declared | via arch-v2 | report | TECHNICAL model/tool table generated from ledger | Implemented |
| R19 | Mutation testing | via arch-v2 | proof | Mutation score in every certificate | Implemented |

## Open questions (must be answered by the team, not guessed)

1. **Submission deadline and channel** — not in the guide text (arch-v2). Finals 20 Dec 2026.
2. **Repository choice** — arch-v2 leans zod. This build uses **pallets/click 8.5.1** because the dev machine has
   no Docker/WSL/pnpm, and click is the only repository whose native test runner could be executed and
   verified here. The zod and jsoncpp adapters have parsers and templates but are marked
   `experimental` and are refused by the pipeline unless `--allow-experimental` is passed.
3. **Guide's exact Harbor command line** — see above.
4. **Judges' Docker socket policy** — native `uv` path is first-class.
5. **LLM API budget** — no API key was available while building; live/record runs need one.
