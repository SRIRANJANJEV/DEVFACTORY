# Security

| Threat | Control | Where |
|---|---|---|
| Prompt injection from repository files | Repository text is wrapped as `<untrusted path=...>` data; prompts state it is never instruction; outputs are parsed as strict JSON/Pydantic | `llm/prompt_registry.py`, `prompts/*.md` |
| Arbitrary repository URL / SSRF | https + github.com only, allow-list of three repos, no credentials/query/port; the remote is re-checked after clone | `modules/acquire/acquire.py` |
| Path traversal from LLM edits or API | `safe_join` blocks `..`, absolute paths, drive letters and NUL bytes; ids validated by regex | `utils/paths.py`, `api/routes.py` |
| Solution editing tests / git metadata | edits to `tests/`, `.git/`, `.github/` are rejected; each search block must match exactly once | `modules/build/edits.py` |
| Secrets leaking into subprocesses | every subprocess gets a whitelisted environment; all known secret variables are removed | `utils/proc.py` |
| Secrets leaking into artefacts | packages and cassettes are scanned for key patterns and forbidden files (`.env`, `id_rsa`, ...); a hit blocks the write | `utils/secrets_scan.py`, `llm/recorder.py`, `modules/spec/leaklint.py` |
| Secrets in logs / UI | the API never returns keys, only `api_key_configured`; run logs record prompt ids and hashes, not credentials | `config.py`, `core/context.py` |
| Untrusted test code | native runs use per-task scratch clones and never touch the pristine checkout (checked after the baseline). The Docker runner uses `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, CPU/memory/pid limits, and refuses to mount `docker.sock` | `sandbox/runner.py` |
| Network in graded tests | `network_mode = "no-network"` in every `task.toml` | `modules/package/package.py` |
| Silent mode changes | replay never calls a provider; a cassette miss raises `CassetteMissError` | `llm/recorder.py` |
| Malicious/vulnerability tasks (R17) | keyword filter in discovery plus a **required human sign-off** | `modules/discover`, `devfactory signoff` |

## Known limits

- Native execution (the default on this machine, which has no Docker) runs generated test code as the current user,
  isolated only by scratch directories and a scrubbed environment. Use `DEVFACTORY_RUNNER=docker` where Docker is
  available. The Docker runner's command line is unit-tested but has not been executed here.
- The R17 filter is a keyword heuristic. That is why sign-off is mandatory.
- CORS allows only the Vite dev origin. The API has no authentication. It is meant to bind to 127.0.0.1 (the default).
