# Compliance (R1–R19)

The authoritative, machine-generated status is `evidence/compliance.json` (also shown in the UI, Evidence Centre).
It is regenerated at the end of every run and by `devfactory report --run-id <id>`. Statuses: `pass`, `fail`,
`not_executed` (the check could not run, with the cause) and `requires_human_signoff`. Nothing is marked `pass` without
executed evidence.

Status for the latest run (`golden-20261206-042425-b647`):

| Rule | Status | Why |
|---|---|---|
| R1 pipeline-generated | fail | the only task is the human-authored golden task; it is recorded as such |
| R2 allowed repository | pass | pallets/click |
| R3 stable, all tests pass | pass | 8.5.1, baseline 2356 passed |
| R4 40-char base_commit | pass | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| R5 unmodified base | pass | Dockerfile clones the commit and checks the tree is clean |
| R6 feature, not bug fix | pass | |
| R7 not upstream | pass | F2P fails on upstream HEAD |
| R8 distinct tasks | fail | one task; diversity needs ≥ 2 |
| R9 repo's own toolchain | pass | pytest from uv.lock, editable install |
| R10 Harbor 0.25.x | pass | 0.25.0 |
| R11 five-part package | pass | schema check + `harbor lint` |
| R12 instruction only | pass | leaklint |
| R13 nop 0.0 (Harbor) | not_executed | no Docker; native `test.sh` gives 0.0 |
| R14 oracle 1.0 (Harbor) | not_executed | no Docker; native `test.sh` gives 1.0 |
| R15 reward rule | pass | grader tests executed + partial probe |
| R16 no network / secrets | pass | |
| R17 no malicious tasks | requires_human_signoff | |
| R18 models declared | pass | |
| R19 mutation testing | pass | 0.8333 |

R1, R8, R13, R14 and R17 close with the steps in `IMPLEMENTATION_PLAN.md`: record a live run, run `devfactory verify`
with Docker, and sign off.
