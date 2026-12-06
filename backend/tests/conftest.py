import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "devfactory" / "templates" / "shared"))


@pytest.fixture
def isolated_root(tmp_path, monkeypatch):
    """A throwaway DEVFACTORY_ROOT so tests never touch real runs, tasks or evidence."""
    for d in ("runs", "tasks", "evidence", "reports", "cassettes"):
        (tmp_path / d).mkdir()
    (tmp_path / "prompts").symlink_to(ROOT / "prompts", target_is_directory=True) if os.name != "nt" else \
        __import__("shutil").copytree(ROOT / "prompts", tmp_path / "prompts")
    monkeypatch.setenv("DEVFACTORY_ROOT", str(tmp_path))
    for k in list(os.environ):
        if k.startswith("DEVFACTORY_") and k != "DEVFACTORY_ROOT":
            monkeypatch.delenv(k, raising=False)
    return tmp_path
