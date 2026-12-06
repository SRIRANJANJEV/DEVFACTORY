"""Adapter registry keyed by allow-listed repository id."""

from __future__ import annotations

from devfactory.adapters.base import RepoAdapter
from devfactory.adapters.click import ClickAdapter
from devfactory.adapters.experimental import JsonCppAdapter, ZodAdapter
from devfactory.core.exceptions import ConfigurationError

ADAPTERS: dict[str, type[RepoAdapter]] = {
    "pallets/click": ClickAdapter,
    "colinhacks/zod": ZodAdapter,
    "open-source-parsers/jsoncpp": JsonCppAdapter,
}


def get_adapter(repo_id: str, allow_experimental: bool = False) -> RepoAdapter:
    cls = ADAPTERS.get(repo_id)
    if cls is None:
        raise ConfigurationError(f"no adapter for {repo_id}")
    adapter = cls()
    if adapter.support_level != "verified" and not allow_experimental:
        raise ConfigurationError(
            f"{repo_id} adapter is '{adapter.support_level}' (not tested end to end); "
            "set DEVFACTORY_ALLOW_EXPERIMENTAL_ADAPTERS=1 to use it anyway"
        )
    return adapter
