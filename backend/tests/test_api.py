import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(isolated_root):
    from devfactory.api import deps

    deps.orchestrator.cache_clear()
    from devfactory.api.main import app

    with TestClient(app) as c:
        yield c
    deps.orchestrator.cache_clear()


def test_health_and_settings_hide_secrets(client, monkeypatch):
    assert client.get("/api/system/health").json()["status"] == "ok"
    s = client.get("/api/system/settings").json()
    flat = str(s).lower()
    assert "sk-ant" not in flat
    assert s["llm_mode"].endswith(("replay", "record", "live"))


def test_overview_empty_state_is_real_zeroes(client):
    o = client.get("/api/system/overview").json()
    assert o["total_runs"] == 0 and o["harbor_success_rate"] is None and o["average_mutation_score"] is None


def test_validate_repo(client):
    assert client.post("/api/repositories/validate", json={"url": "https://github.com/pallets/click"}).json()["valid"]
    r = client.post("/api/repositories/validate", json={"url": "https://evil.example/x"}).json()
    assert r["valid"] is False and r["reason"]


def test_repositories_list_allowlist(client):
    ids = {r["id"] for r in client.get("/api/repositories").json()}
    assert "pallets/click" in ids


def test_path_traversal_refused(client):
    assert client.get("/api/evidence/file", params={"path": "../.env"}).status_code == 403
    assert client.get("/api/tasks/..%2F..%2Fetc").status_code in (403, 404)


def test_unknown_run_404(client):
    assert client.get("/api/runs/nope-123").status_code == 404
    assert client.get("/api/compliance").status_code == 404


def test_run_validation_rejects_bad_config(client):
    assert client.post("/api/runs", json={"repo_url": "https://github.com/pallets/click", "target": 0}).status_code == 422


def test_providers_endpoint_never_leaks_key(client, isolated_root, monkeypatch):
    monkeypatch.setenv("DEVFACTORY_OLLAMA_HOST", "http://127.0.0.1:9")  # nothing listens: unreachable
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    p = client.get("/api/system/providers").json()
    assert p["ollama"]["reachable"] is False and p["ollama"]["models"] == []
    assert p["anthropic"]["configured"] is False
    key = "sk-ant-api03-" + "x" * 40
    r = client.post("/api/system/api-key", json={"provider": "anthropic", "api_key": key})
    assert r.status_code == 200 and key not in r.text and r.json()["configured"] is True
    assert key in (isolated_root / ".env").read_text()
    assert key not in client.get("/api/system/providers").text + client.get("/api/system/settings").text
    assert client.post("/api/system/api-key", json={"provider": "anthropic", "api_key": "bad key"}).status_code == 422
    assert client.delete("/api/system/api-key/anthropic").json()["configured"] is False
    assert key not in (isolated_root / ".env").read_text()
