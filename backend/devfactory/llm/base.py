"""Provider-neutral LLM interface plus the record/replay client every module uses."""

from __future__ import annotations

import json
import re
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from devfactory.core.exceptions import BudgetExhausted, LLMError


@dataclass
class LLMRequest:
    prompt_id: str
    prompt_version: str
    system: str
    user: str
    max_tokens: int = 32000
    effort: str = "high"
    params: dict = field(default_factory=dict)


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str | None = None
    cassette_key: str | None = None
    from_cassette: bool = False
    meta: dict = field(default_factory=dict)


class LLMProvider(ABC):
    name: str

    def __init__(self, model: str, timeout: float = 600.0):
        self.model = model
        self.timeout = timeout

    @abstractmethod
    def complete(self, req: LLMRequest) -> LLMResponse: ...


class TokenBudget:
    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0
        self._lock = threading.Lock()

    def check(self) -> None:
        if self.used >= self.limit:
            raise BudgetExhausted(f"token budget exhausted ({self.used}/{self.limit})")

    def add(self, n: int) -> None:
        with self._lock:
            self.used += n


_JSON_BLOCK = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.S)


def extract_json(text: str):
    """Parse the last fenced JSON block (or the whole text) from a model response."""
    blocks = _JSON_BLOCK.findall(text)
    candidates = list(reversed(blocks)) + [text.strip()]
    for c in candidates:
        try:
            return json.loads(c)
        except ValueError:
            continue
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except ValueError:
            pass
    raise LLMError("model response contained no parseable JSON")


def parse_model[T: BaseModel](text: str, model: type[T]) -> T:
    data = extract_json(text)
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise LLMError(f"model JSON failed schema validation: {e.errors()[:3]}") from e
