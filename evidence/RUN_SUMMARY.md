# DEVFACTORY run summary - record-20261206-142454-9f7e

*Outcome:* **failed: Ollama returned HTTP 500: b'{"error":"llama-server process has terminated: exit status 1: ggml_backend_cpu_buffer_type_alloc_buffer: failed to allocate buffer of size 4264947712\\nggml_backend_buft_alloc_buffer_n_default: failed to allocate CUDA_Host buffer of size 4264947712\\nerror loading model: unable to allocate CUDA_Host b'**  
*Generated:* 2026-12-06T14:25:17+00:00  
*Repository:* https://github.com/pallets/click @ 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), licence BSD-3-Clause  
*LLM mode:* record - model qwen3-coder-30b-tools:latest, 0 calls, 0 tokens  

## Funnel

- Mined: 0 candidates
- Rejected: 0
- Certified by TaskProof: 0
- Selected (distinct set): 0

### Rejection reasons

- none

## Selected tasks

| Task | Mutation score | nop | partial | oracle (native test.sh) | Harbor nop | Harbor oracle |
|---|---|---|---|---|---|---|

## Compliance

| Rule | Status | Note |
|---|---|---|
| R1 Tasks are produced by the automated pipeline | fail |  |
| R2 Repository is one of click, zod, jsoncpp | pass | https://github.com/pallets/click |
| R3 Real, recent, stable release commit where all tests pass | pass |  |
| R4 Full 40-character base_commit in task.toml | fail | [] |
| R5 Tasks start from the unmodified base commit | fail | {} |
| R6 Feature or behaviour change, not bug fix | fail |  |
| R7 Features do not exist upstream (F2P fail on upstream HEAD) | fail | {} |
| R8 Tasks are substantively different | fail | fewer than two certified tasks; diversity not computed |
| R9 Repository's own language, dependencies and test runner | fail |  |
| R10 Harbor 0.25.x | pass | 0.25.0 |
| R11 Five-part package with fail_to_pass.json and pass_to_pass.json | fail | {} |
| R12 instruction.md is the only file the agent sees | fail | {} |
| R13 Harbor nop gives 0.0 | not_executed | no Harbor runs recorded |
| R14 Harbor oracle gives 1.0 | not_executed | no Harbor runs recorded |
| R15 Reward rule: regression failure 0.0, else share of feature tests | fail |  |
| R16 No external network or real credentials in tests | fail | {} |
| R17 No vulnerability or malicious-code tasks | requires_human_signoff | automated filter applied; a human must sign off (devfactory signoff --rule R17) |
| R18 All models and tools declared | pass | models in ledger: [] |
| R19 Mutation testing reported in every certificate | fail | {} |

## Stages

| Stage | Status | Started | Finished |
|---|---|---|---|
| acquire | completed | 2026-12-06T14:24:54+00:00 | 2026-12-06T14:25:05+00:00 |
| intel | completed | 2026-12-06T14:25:05+00:00 | 2026-12-06T14:25:12+00:00 |
| factory | failed | 2026-12-06T14:25:12+00:00 | 2026-12-06T14:25:15+00:00 |
| select | pending | None | - |
| package | pending | None | - |
| validate | pending | None | - |
| report | writing this report | 2026-12-06T14:25:15+00:00 | - |

## Tool versions

- devfactory: 0.1.0
- python (orchestrator): 3.12.16
- platform: Windows-11-10.0.26200-SP0
- harbor: 0.25.0
- git: git version 2.56.1.windows.1
- uv: uv 0.13.10 (e3e7c1eac 2026-11-24 x86_64-pc-windows-msvc)
- docker: not installed
- anthropic-sdk: 2.17.0
- test environment: 3.12.16 9.0.2
