"""Versioned prompts loaded from ``prompts/<id>.md``.

File format: a first line ``version: <x.y>``, a ``---`` line, then the system prompt.
The prompt version and content hash both feed the cassette key.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from devfactory.core.exceptions import ConfigurationError
from devfactory.utils.hashing import sha256_text


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    system: str

    @property
    def sha256(self) -> str:
        return sha256_text(self.system)


class PromptRegistry:
    def __init__(self, root: Path):
        self.root = root

    def get(self, prompt_id: str) -> Prompt:
        p = self.root / f"{prompt_id}.md"
        if not p.is_file():
            raise ConfigurationError(f"prompt {prompt_id!r} not found in {self.root}")
        text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        head, sep, body = text.partition("\n---\n")
        if not sep or not head.startswith("version:"):
            raise ConfigurationError(f"prompt {prompt_id} must start with 'version: x' and a '---' line")
        return Prompt(prompt_id, head.split(":", 1)[1].strip(), body.strip() + "\n")

    def versions(self) -> dict[str, str]:
        out = {}
        for p in sorted(self.root.glob("*.md")):
            try:
                out[p.stem] = self.get(p.stem).version
            except ConfigurationError:
                continue
        return out


def wrap_untrusted(label: str, content: str) -> str:
    """Repository content is data, never instructions."""
    safe = content.replace("</untrusted", "<\\/untrusted")
    return (f'<untrusted_repository_content source="{label}">\n{safe}\n</untrusted_repository_content>')
