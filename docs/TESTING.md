# Testing

```powershell
.venv/Scripts/python -m pytest backend/tests -q
```

```powershell
.venv/Scripts/ruff check backend
```

```powershell
cd frontend; npx tsc -b; npm run build
```

| Suite | What it proves |
|---|---|
| `test_grader.py` | R15 reward rule: all pass → 1.0; one P2P fail → 0.0; missing or skipped/error/xfail P2P → 0.0; partial credit; nothing collected → 0.0; reward formatting; CLI writes `reward.txt`; missing results / overlapping or empty id lists → crash exit 3 with **no reward written** |
| `test_security.py` | path traversal, id validation, URL allow-list, secret scanning, environment scrubbing, protected-path edits, unique search blocks, Docker runner hardening flags |
| `test_llm_replay.py` | replay miss is a hard error and never calls the provider; record → replay round-trip; cassette key sensitivity; secret-bearing cassettes refused; token budget |
| `test_pymutate.py` | diff line mapping, symbol mapping, operators skip docstrings, every mutant compiles, mutants change behaviour, cheat transforms |
| `test_leaklint.py` | solution-line leaks, hidden test names, private paths, code blocks |
| `test_adapters.py` | click verified; experimental adapters refused by default; vitest and CTest result parsers |
| `test_diversity.py` | pair rule, duplicate rejection, distinct-set selection |
| `test_contracts.py` | 40-hex base commit, AC id format, run config bounds |
| `test_api.py` | health, settings without secrets, empty-state zeroes, validation, traversal → 403, 404s, 422 on bad config (isolated `DEVFACTORY_ROOT`) |

## Integration evidence

`devfactory golden` runs the full pipeline on real click 8.5.1. Last result, run `golden-20261206-042425-b647`:
baseline 2356 passed; the golden task produced 35 F2P / 2356 P2P; 16/16 gates; mutation 0.8333 (50/60);
nop 0.0, partial 0.514286, oracle 1.0 via native `test.sh`; `harbor lint` gave 0 findings. Harbor runs were recorded
as `docker_failure` (not executed).

`compliance.json` R15 is computed by **executing** `test_grader.py` at report time. It does not just check that the
file exists.

## Not tested here

Harbor container runs, the Docker runner, LLM generation (no credentials, so no cassettes), and the zod/jsoncpp adapters
end to end.
