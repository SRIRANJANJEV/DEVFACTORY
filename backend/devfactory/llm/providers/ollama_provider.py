"""Ollama provider: local models over Ollama's HTTP API (stdlib only, no extra dependency).

Detection lists installed models via ``GET /api/tags``; completions use ``POST /api/chat`` with
``format: "json"`` because every DEVFACTORY prompt expects a JSON answer. Ollama runs locally, so no
key is involved and nothing leaves the machine.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from devfactory.core.exceptions import ConfigurationError, LLMError
from devfactory.llm.base import LLMProvider, LLMRequest, LLMResponse

DEFAULT_HOST = "http://127.0.0.1:11434"


def ollama_host() -> str:
    return (os.environ.get("DEVFACTORY_OLLAMA_HOST") or DEFAULT_HOST).rstrip("/")


def _get(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - host is local config, not user data
        return json.loads(r.read().decode("utf-8"))


def detect_ollama(timeout: float = 2.0) -> dict:
    """{"reachable": bool, "host": str, "models": [{"name", "size_gb", "family", "parameters"}], "error"?}"""
    host = ollama_host()
    try:
        data = _get(f"{host}/api/tags", timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"reachable": False, "host": host, "models": [],
                "error": f"Ollama not reachable at {host} ({getattr(e, 'reason', e)}). Start it with `ollama serve`."}
    models = []
    for m in data.get("models", []):
        d = m.get("details") or {}
        models.append({"name": m.get("name") or m.get("model"), "size_gb": round((m.get("size") or 0) / 1e9, 2),
                       "family": d.get("family"), "parameters": d.get("parameter_size")})
    return {"reachable": True, "host": host, "models": sorted(models, key=lambda x: x["name"] or "")}


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, model: str, timeout: float = 1800.0, num_ctx: int | None = None):
        super().__init__(model, timeout)
        self.host = ollama_host()
        self.num_ctx = num_ctx or int(os.environ.get("DEVFACTORY_OLLAMA_NUM_CTX", "32768"))
        info = detect_ollama()
        if not info["reachable"]:
            raise ConfigurationError(info["error"])
        names = {m["name"] for m in info["models"]}
        if model not in names and f"{model}:latest" not in names:
            raise ConfigurationError(f"Ollama model {model!r} is not installed; available: {sorted(names) or 'none'} "
                                     f"(install with `ollama pull {model}`)")

    def complete(self, req: LLMRequest) -> LLMResponse:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
            "stream": False,
            "format": "json",
            "options": {"num_ctx": self.num_ctx, "num_predict": req.max_tokens, "temperature": 0.2},
        }
        http_req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(body).encode("utf-8"),
                                          headers={"Content-Type": "application/json"}, method="POST")
        start = time.monotonic()
        try:
            with urllib.request.urlopen(http_req, timeout=self.timeout) as r:  # noqa: S310
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise LLMError(f"Ollama returned HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise LLMError(f"Ollama request failed: {e}") from e
        text = (data.get("message") or {}).get("content", "")
        if not text:
            raise LLMError("Ollama returned an empty response")
        return LLMResponse(text=text, model=data.get("model", self.model), provider="ollama",
                           input_tokens=int(data.get("prompt_eval_count") or 0),
                           output_tokens=int(data.get("eval_count") or 0),
                           stop_reason=data.get("done_reason"),
                           meta={"duration_sec": round(time.monotonic() - start, 1)})
