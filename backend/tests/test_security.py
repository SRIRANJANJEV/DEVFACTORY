from pathlib import Path

import pytest

from devfactory.core.exceptions import CandidateRejected, SecurityError
from devfactory.models.contracts import FileEdit
from devfactory.modules.acquire.acquire import validate_repo_url
from devfactory.modules.build.edits import apply_edits
from devfactory.sandbox.runner import DockerRunner, ResourceLimits
from devfactory.utils.paths import safe_id, safe_join
from devfactory.utils.proc import scrubbed_env
from devfactory.utils.secrets_scan import scan_text, scan_tree


@pytest.mark.parametrize("bad", ["../x", "a/../../x", "/etc/passwd", "C:/Windows", "c:\\x", "", "a\x00b"])
def test_safe_join_blocks_escape(tmp_path, bad):
    with pytest.raises(SecurityError):
        safe_join(tmp_path, bad)


def test_safe_join_allows_nested(tmp_path):
    assert safe_join(tmp_path, "src/click/types.py") == (tmp_path / "src/click/types.py").resolve()


@pytest.mark.parametrize("bad", ["../etc", "a/b", "", "x" * 100, "-rf"])
def test_safe_id(bad):
    with pytest.raises(SecurityError):
        safe_id(bad)


@pytest.mark.parametrize("url", [
    "http://github.com/pallets/click", "https://gitlab.com/pallets/click",
    "https://user:pw@github.com/pallets/click", "https://github.com/evil/repo",
    "https://github.com/pallets/click?x=1", "https://github.com:8443/pallets/click", "file:///etc",
])
def test_repo_url_rejected(url):
    with pytest.raises(SecurityError):
        validate_repo_url(url)


def test_repo_url_accepted():
    assert validate_repo_url("https://github.com/pallets/click.git") == "pallets/click"
    assert validate_repo_url("https://github.com/Pallets/Click/") == "pallets/click"


def test_secret_scan_detects_keys():
    assert scan_text("key = 'sk-ant-api03-" + "a" * 40 + "'")
    assert scan_text("AKIA" + "A" * 16)
    assert not scan_text("def parse_size(value): return int(value)")


def test_scan_tree_flags_env_file(tmp_path):
    (tmp_path / ".env").write_text("X=1")
    assert any(f.kind == "forbidden_file" for f in scan_tree(tmp_path))


def test_scrubbed_env_drops_secrets(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_x")
    env = scrubbed_env()
    assert "ANTHROPIC_API_KEY" not in env and "GITHUB_TOKEN" not in env


def test_edits_cannot_touch_tests_or_git(tmp_path):
    (tmp_path / "tests").mkdir()
    with pytest.raises(CandidateRejected):
        apply_edits(tmp_path, [FileEdit(path="tests/test_x.py", search="", replace="x")])
    with pytest.raises(CandidateRejected):
        apply_edits(tmp_path, [FileEdit(path=".git/config", search="", replace="x")])
    with pytest.raises(SecurityError):
        apply_edits(tmp_path, [FileEdit(path="../outside.py", search="", replace="x")])


def test_edits_require_unique_search(tmp_path):
    (tmp_path / "m.py").write_text("a = 1\na = 1\n")
    with pytest.raises(CandidateRejected):
        apply_edits(tmp_path, [FileEdit(path="m.py", search="a = 1", replace="a = 2")])
    apply_edits(tmp_path, [FileEdit(path="m.py", search="a = 1\na", replace="b = 1\na")])
    assert Path(tmp_path / "m.py").read_text().startswith("b = 1")


def test_docker_runner_hardening(tmp_path):
    r = DockerRunner("python:3.12-slim", [tmp_path], ResourceLimits(timeout_sec=10))
    cmd = " ".join(r.command(["pytest"], tmp_path))
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges"):
        assert flag in cmd
    assert "docker.sock" not in cmd
