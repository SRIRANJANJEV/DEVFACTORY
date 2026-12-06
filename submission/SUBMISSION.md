# Submission details - Coding Task Factory

Copy each block into the matching form field. Character counts are measured; the form limit is 1024.

## Prototype Brief (924 / 1024)

```text
We built DEVFACTORY to make coding tasks for AI agents that we can actually trust. You point it at a real GitHub repo (we used click 8.5.1), it pins a release where every test passes, studies the code, and comes up with new features that don't exist upstream yet. For each one it writes a short spec, tests based only on that spec, and a reference solution, then packages it in the Harbor format.

The part we care about most is checking our own work. Before a task is kept we try to break it: we mutate the solution to see if the tests notice, submit an empty attempt, a stubbed one and a half-done one, and make sure each gets the score it should. Tasks that fail any check are dropped with the reason written down instead of being squeezed in to hit the count.

Our first full run on click passed all 16 checks, and the tests caught 50 of 60 broken versions of the solution. There's also a dashboard to follow a run live.
```

## Technology Stack being used (699 / 1024)

```text
Python 3.12 with FastAPI and SQLite for the backend, plus a command-line tool to run the pipeline. Claude (Anthropic API, Python SDK) writes the specs, tests and solutions; every response is saved so a run can be replayed without calling the API again.

Tasks follow the Harbor 0.25 format and are checked with harbor lint and Harbor's nop/oracle agents. Tests run with the repo's own framework (pytest for click), scored by our own small grader script. We wrote the mutation testing ourselves using Python's ast module.

The dashboard is React with TypeScript, Vite and Tailwind, with live updates over server-sent events. Other tools: git, uv, ruff and Docker (locked down: no network, read-only).
```

## GitHub Public Repository Link

Not created yet. The project folder is not a git repository and has not been pushed anywhere.
The URL will look like `https://github.com/<your-account>/devfactory` once it is published.
Before publishing: `.env` is in `.gitignore`; never commit it.

## Demo Video Link

Record yourself (3-5 minutes), upload as an unlisted YouTube or Google Drive video set to "anyone with the link".
Suggested script, using only things that work today:

1. Terminal: `.venv\Scripts\devfactory.exe doctor` - Python 3.12, Harbor 0.25.0, Docker status shown honestly.
2. Overview page - runs, certified tasks, mutation score, environment readiness.
3. New Factory Run page - configuration (target 5, pool, rounds, repairs, replay/record/live).
4. Task Factory page - the 7 pipeline stages and the live event log of the golden run.
5. Repository Intelligence - click 8.5.1 modules, tests, seams, stated analysis limits.
6. TaskProof - df-bytesize: 16/16 gates, mutation 0.8333 (50/60 killed), probes: nop 0.0, partial 0.514286, oracle 1.0, cheats caught.
7. TaskProof > Task package - instruction.md is the only thing the agent sees; task.toml with the full base commit.
8. Harbor Validation - `harbor lint` clean; Harbor runs shown as "not executed (no Docker)", kept separate from native test.sh results.
9. Evidence Centre - R1-R19 compliance table, including the rules that do not pass yet and why.

Say clearly in the video that df-bytesize is the human-authored golden task used to prove the pipeline.

## Solution deck (PDF, max 5 MB)

Not created yet. Suggested slides: problem; pipeline; TaskProof gates; mutation and probe results for df-bytesize;
architecture and stack; security (untrusted repo content, sandbox, secrets); compliance R1-R19 status; current
limits and next steps.

## Current honest status to keep consistent across all fields

- Verified: full pipeline on click 8.5.1; golden task 16/16 TaskProof gates; harbor lint clean; 78 backend tests pass.
- Not yet done: LLM-generated tasks (needs the API key in `.env`), Harbor nop/oracle container runs (needs Docker),
  R17 human sign-off.
