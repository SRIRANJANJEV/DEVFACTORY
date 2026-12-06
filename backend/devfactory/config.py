"""Configuration: paths, allow-list, execution limits and LLM settings.

Values come from (lowest to highest precedence): defaults, the project ``.env`` file,
then process environment variables prefixed ``DEVFACTORY_``. API keys are only ever read
from the environment and are never written to logs, the database or artefacts.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


def _project_root() -> Path:
    env = os.environ.get("DEVFACTORY_ROOT")
    if env:
        return Path(env).resolve()
    # In frozen builds, DEVFACTORY_ROOT must be set by the launcher.
    # In development, backend/devfactory/config.py -> project root is two levels above backend/
    if getattr(sys, "frozen", False):
        raise ConfigurationError("DEVFACTORY_ROOT environment variable must be set in frozen builds")
    return Path(__file__).resolve().parents[2]


class LLMMode(StrEnum):
    LIVE = "live"  # call the provider, do not record
    RECORD = "record"  # call the provider and write cassettes
    REPLAY = "replay"  # read cassettes only; a miss is a hard error


# Allow-list of the three repositories permitted by the guide (R2).
ALLOWED_REPOSITORIES: dict[str, str] = {
    "pallets/click": "https://github.com/pallets/click",
    "colinhacks/zod": "https://github.com/colinhacks/zod",
    "open-source-parsers/jsoncpp": "https://github.com/open-source-parsers/jsoncpp",
}

SECRET_ENV_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def load_dotenv(path: Path) -> dict[str, str]:
    """Parse a minimal KEY=VALUE .env file (no interpolation)."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass
class Settings:
    root: Path = field(default_factory=_project_root)
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "high"
    llm_mode: LLMMode = LLMMode.REPLAY
    llm_timeout_sec: float = 600.0
    token_budget: int = 2_000_000
    default_target: int = 5
    default_pool: int = 8
    max_rounds: int = 3
    max_repairs: int = 2
    exec_timeout_sec: int = 900
    runner: str = "native"  # native | docker
    docker_cpus: float = 2.0
    docker_memory_mb: int = 4096
    docker_pids: int = 512
    flake_repeats: int = 3
    seed: int = 20261206
    allow_experimental_adapters: bool = False

    # ---- derived paths -------------------------------------------------
    @property
    def repositories_dir(self) -> Path:
        return self.root / "repositories"

    @property
    def workspace_dir(self) -> Path:
        return self.root / "workspace"

    @property
    def runs_dir(self) -> Path:
        return self.root / "runs"

    @property
    def tasks_dir(self) -> Path:
        return self.root / "tasks"

    @property
    def evidence_dir(self) -> Path:
        return self.root / "evidence"

    @property
    def cassettes_dir(self) -> Path:
        return self.root / "cassettes"

    @property
    def prompts_dir(self) -> Path:
        return self.root / "prompts"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def db_path(self) -> Path:
        return self.root / "runs" / "devfactory.sqlite3"

    @property
    def golden_dir(self) -> Path:
        return self.root / "golden"

    def ensure_dirs(self) -> None:
        for d in (
            self.repositories_dir,
            self.workspace_dir,
            self.runs_dir,
            self.tasks_dir,
            self.evidence_dir,
            self.cassettes_dir,
            self.reports_dir,
            self.prompts_dir,
            self.golden_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    # ---- secrets -------------------------------------------------------
    def api_key_present(self) -> bool:
        return any(os.environ.get(n) for n in SECRET_ENV_NAMES) or any(
            load_dotenv(self.root / ".env").get(n) for n in SECRET_ENV_NAMES
        )

    def public_dict(self) -> dict:
        """Settings safe to show in the UI / write to manifests (no secrets)."""
        return {
            "root": str(self.root),
            "llm_provider": self.llm_provider,
            "llm_model": self.llm_model,
            "llm_effort": self.llm_effort,
            "llm_mode": str(self.llm_mode),
            "token_budget": self.token_budget,
            "default_target": self.default_target,
            "default_pool": self.default_pool,
            "max_rounds": self.max_rounds,
            "max_repairs": self.max_repairs,
            "exec_timeout_sec": self.exec_timeout_sec,
            "runner": self.runner,
            "docker_cpus": self.docker_cpus,
            "docker_memory_mb": self.docker_memory_mb,
            "flake_repeats": self.flake_repeats,
            "seed": self.seed,
            "allow_experimental_adapters": self.allow_experimental_adapters,
            "api_key_configured": self.api_key_present(),
            "allowed_repositories": list(ALLOWED_REPOSITORIES.values()),
        }


_INT_FIELDS = {
    "token_budget",
    "default_target",
    "default_pool",
    "max_rounds",
    "max_repairs",
    "exec_timeout_sec",
    "docker_memory_mb",
    "docker_pids",
    "flake_repeats",
    "seed",
}
_FLOAT_FIELDS = {"docker_cpus", "llm_timeout_sec"}


def get_settings() -> Settings:
    s = Settings()
    merged = {**load_dotenv(s.root / ".env"), **os.environ}
    for key, value in merged.items():
        if not key.startswith("DEVFACTORY_") or key == "DEVFACTORY_ROOT":
            continue
        name = key.removeprefix("DEVFACTORY_").lower()
        if not hasattr(s, name) or isinstance(getattr(type(s), name, None), property):
            continue
        if name in _INT_FIELDS:
            setattr(s, name, int(value))
        elif name in _FLOAT_FIELDS:
            setattr(s, name, float(value))
        elif name == "llm_mode":
            s.llm_mode = LLMMode(value)
        elif name == "allow_experimental_adapters":
            s.allow_experimental_adapters = value.lower() in {"1", "true", "yes"}
        else:
            setattr(s, name, value)
    # Make the API key from .env visible to the SDK without logging it.
    dotenv = load_dotenv(s.root / ".env")
    for n in SECRET_ENV_NAMES:
        if n in dotenv and not os.environ.get(n):
            os.environ[n] = dotenv[n]
    return s
