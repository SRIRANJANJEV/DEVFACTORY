"""Anthropic Claude provider (official SDK, streaming, adaptive thinking, effort control).

Credentials come from the SDK's own resolution (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or an
``ant auth login`` profile). Nothing here logs or stores them.

Refusal fallbacks: requests opt into the server-side ``fallbacks: "default"`` route so a policy
decline is retried by the API on a fallback Claude model inside the same call. The model that
actually served the response is recorded in the cassette and ledger. This never switches to a
different *provider*.
"""

from __future__ import annotations

from devfactory.core.exceptions import ConfigurationError, LLMError
from devfactory.llm.base import LLMProvider, LLMRequest, LLMResponse

FALLBACK_BETA = "server-side-fallback-2026-07-01"
DEFAULT_BASE_URL = "https://api.anthropic.com"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, timeout: float = 600.0, use_fallbacks: bool = True, api_key: str | None = None):
        super().__init__(model, timeout)
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise ConfigurationError("the 'anthropic' package is not installed") from e
        self._anthropic = anthropic
        try:
            # Pin the endpoint: an inherited ANTHROPIC_BASE_URL (e.g. set by a developer tool's own
            # session) must not silently redirect factory traffic. Override only via DEVFACTORY_ANTHROPIC_BASE_URL.
            import os

            base_url = os.environ.get("DEVFACTORY_ANTHROPIC_BASE_URL") or DEFAULT_BASE_URL
            self.client = anthropic.Anthropic(base_url=base_url, timeout=timeout, max_retries=2,
                                              **({"api_key": api_key} if api_key else {}))
        except anthropic.AnthropicError as e:
            raise ConfigurationError(
                "Anthropic credentials not configured: run `ant auth login` or set ANTHROPIC_API_KEY "
                "(replay mode needs no credentials)"
            ) from e
        self.use_fallbacks = use_fallbacks

    def complete(self, req: LLMRequest) -> LLMResponse:
        a = self._anthropic
        kwargs = dict(
            model=self.model,
            max_tokens=req.max_tokens,
            system=req.system,
            messages=[{"role": "user", "content": req.user}],
            output_config={"effort": req.effort},
        )
        try:
            if self.use_fallbacks:
                with self.client.beta.messages.stream(
                    **kwargs, betas=[FALLBACK_BETA], fallbacks="default"
                ) as stream:
                    msg = stream.get_final_message()
            else:
                with self.client.messages.stream(**kwargs) as stream:
                    msg = stream.get_final_message()
        except a.AuthenticationError as e:
            raise ConfigurationError("Anthropic authentication failed - check credentials") from e
        except a.PermissionDeniedError as e:
            raise ConfigurationError(f"Anthropic permission denied: {e.message}") from e
        except a.NotFoundError as e:
            raise ConfigurationError(f"model {self.model!r} not found: {e.message}") from e
        except a.RateLimitError as e:
            raise LLMError(f"rate limited after retries: {e.message}") from e
        except a.BadRequestError as e:
            raise LLMError(f"bad request: {e.message}") from e
        except a.APIStatusError as e:
            raise LLMError(f"API error {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise LLMError(f"connection error: {e}") from e

        if msg.stop_reason == "refusal":
            raise LLMError(f"model refused ({getattr(msg, 'stop_details', None)})")
        if msg.stop_reason == "max_tokens":
            raise LLMError("response truncated at max_tokens")
        text = "".join(b.text for b in msg.content if b.type == "text")
        usage = msg.usage
        return LLMResponse(
            text=text,
            model=msg.model,
            provider=self.name,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            stop_reason=msg.stop_reason,
            meta={"request_id": getattr(msg, "_request_id", None), "requested_model": self.model},
        )


def make_provider(provider: str, model: str, timeout: float) -> LLMProvider:
    """Build a provider. Keys come from the environment first, then the project .env (never logged)."""
    if provider == "anthropic":
        import os

        from devfactory.config import get_settings, load_dotenv

        key = os.environ.get("ANTHROPIC_API_KEY") or load_dotenv(get_settings().root / ".env").get("ANTHROPIC_API_KEY")
        return AnthropicProvider(model, timeout, api_key=key or None)
    if provider == "ollama":
        from devfactory.llm.providers.ollama_provider import OllamaProvider

        return OllamaProvider(model, max(timeout, 1800.0))
    raise ConfigurationError(f"unknown LLM provider {provider!r} (available: anthropic, ollama)")
