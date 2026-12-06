"""Cassette store and the mode-aware LLM client (live / record / replay).

Cassette key = sha256 of {provider, model, prompt_id, prompt_version, prompt content hash,
parameters, input hash}. Replay never calls a provider: a miss raises CassetteMissError.
"""

from __future__ import annotations

import json
from pathlib import Path

from devfactory.config import LLMMode
from devfactory.core.exceptions import CassetteMissError, ConfigurationError
from devfactory.llm.base import LLMProvider, LLMRequest, LLMResponse, TokenBudget
from devfactory.models.contracts import utcnow
from devfactory.utils.hashing import sha256_json, sha256_text
from devfactory.utils.secrets_scan import scan_text


def cassette_key(provider: str, model: str, req: LLMRequest) -> str:
    return sha256_json({
        "provider": provider,
        "model": model,
        "prompt_id": req.prompt_id,
        "prompt_version": req.prompt_version,
        "prompt_hash": sha256_text(req.system),
        "params": {"max_tokens": req.max_tokens, "effort": req.effort, **req.params},
        "input_hash": sha256_text(req.user),
    })


class CassetteStore:
    def __init__(self, root: Path):
        self.root = root

    def path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict | None:
        p = self.path(key)
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def put(self, key: str, req: LLMRequest, resp: LLMResponse) -> Path:
        record = {
            "key": key,
            "recorded_at": utcnow(),
            "request": {
                "prompt_id": req.prompt_id,
                "prompt_version": req.prompt_version,
                "system_sha256": sha256_text(req.system),
                "user_sha256": sha256_text(req.user),
                "max_tokens": req.max_tokens,
                "effort": req.effort,
                "params": req.params,
            },
            "response": {
                "text": resp.text,
                "model": resp.model,
                "provider": resp.provider,
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
                "stop_reason": resp.stop_reason,
            },
        }
        if scan_text(json.dumps(record)):
            raise ConfigurationError("refusing to write a cassette containing secret-like content")
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
        return p


class LLMClient:
    """What modules call. Enforces mode semantics, budget and ledger logging."""

    def __init__(self, mode: LLMMode, provider_name: str, model: str, store: CassetteStore,
                 budget: TokenBudget, provider: LLMProvider | None = None, on_call=None):
        self.mode = LLMMode(mode)
        self.provider_name = provider_name
        self.model = model
        self.store = store
        self.budget = budget
        self._provider = provider
        self.on_call = on_call
        self.calls: list[dict] = []

    def _get_provider(self) -> LLMProvider:
        if self._provider is None:
            from devfactory.llm.providers.anthropic_provider import make_provider

            self._provider = make_provider(self.provider_name, self.model, 600.0)
        return self._provider

    def complete(self, req: LLMRequest) -> LLMResponse:
        key = cassette_key(self.provider_name, self.model, req)
        if self.mode == LLMMode.REPLAY:
            rec = self.store.get(key)
            if rec is None:
                raise CassetteMissError(
                    f"replay cassette miss for {req.prompt_id}@{req.prompt_version} (key {key[:12]}); "
                    "record it with `devfactory live --record` - replay never calls the provider",
                    key=key, prompt_id=req.prompt_id)
            r = rec["response"]
            resp = LLMResponse(text=r["text"], model=r["model"], provider=r["provider"],
                               input_tokens=r.get("input_tokens", 0), output_tokens=r.get("output_tokens", 0),
                               stop_reason=r.get("stop_reason"), cassette_key=key, from_cassette=True)
        else:
            self.budget.check()
            resp = self._get_provider().complete(req)
            resp.cassette_key = key
            self.budget.add(resp.input_tokens + resp.output_tokens)
            if self.mode == LLMMode.RECORD:
                self.store.put(key, req, resp)
        entry = {"prompt_id": req.prompt_id, "prompt_version": req.prompt_version, "model": resp.model,
                 "provider": resp.provider, "cassette": key, "from_cassette": resp.from_cassette,
                 "input_tokens": resp.input_tokens, "output_tokens": resp.output_tokens}
        self.calls.append(entry)
        if self.on_call:
            self.on_call(entry)
        return resp
