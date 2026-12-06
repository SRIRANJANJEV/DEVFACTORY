import pytest

from devfactory.config import LLMMode
from devfactory.core.exceptions import BudgetExhausted, CassetteMissError, ConfigurationError
from devfactory.llm.base import LLMProvider, LLMRequest, LLMResponse, TokenBudget, extract_json
from devfactory.llm.recorder import CassetteStore, LLMClient, cassette_key


class FakeProvider(LLMProvider):
    name = "fake"

    def __init__(self, text='{"ok": true}'):
        super().__init__("m")
        self.calls = 0
        self.text = text

    def complete(self, req):
        self.calls += 1
        return LLMResponse(text=self.text, model="m", provider="fake", input_tokens=10, output_tokens=5)


class ExplodingProvider(LLMProvider):
    name = "boom"

    def complete(self, req):
        raise AssertionError("replay must never call the provider")


REQ = LLMRequest("write_spec", "1.0", "system", "user input")


def test_replay_miss_is_hard_error_and_never_calls_provider(tmp_path):
    c = LLMClient(LLMMode.REPLAY, "anthropic", "m", CassetteStore(tmp_path), TokenBudget(100),
                  provider=ExplodingProvider("m"))
    with pytest.raises(CassetteMissError):
        c.complete(REQ)


def test_record_then_replay_roundtrip(tmp_path):
    store = CassetteStore(tmp_path)
    fake = FakeProvider()
    rec = LLMClient(LLMMode.RECORD, "anthropic", "m", store, TokenBudget(1000), provider=fake)
    assert rec.complete(REQ).text == '{"ok": true}' and fake.calls == 1
    rep = LLMClient(LLMMode.REPLAY, "anthropic", "m", store, TokenBudget(0), provider=ExplodingProvider("m"))
    r = rep.complete(REQ)
    assert r.from_cassette and r.text == '{"ok": true}'


def test_key_changes_with_prompt_version_and_input():
    k = cassette_key("anthropic", "m", REQ)
    assert k != cassette_key("anthropic", "m", LLMRequest("write_spec", "1.1", "system", "user input"))
    assert k != cassette_key("anthropic", "m", LLMRequest("write_spec", "1.0", "system", "other"))
    assert k != cassette_key("anthropic", "m2", REQ)


def test_cassette_with_secret_refused(tmp_path):
    store = CassetteStore(tmp_path)
    c = LLMClient(LLMMode.RECORD, "anthropic", "m", store, TokenBudget(1000),
                  provider=FakeProvider("leak sk-ant-api03-" + "x" * 40))
    with pytest.raises(ConfigurationError):
        c.complete(REQ)


def test_budget_enforced(tmp_path):
    c = LLMClient(LLMMode.LIVE, "anthropic", "m", CassetteStore(tmp_path), TokenBudget(10), provider=FakeProvider())
    c.complete(REQ)
    with pytest.raises(BudgetExhausted):
        c.complete(REQ)


def test_extract_json_from_fenced_text():
    assert extract_json('Here:\n```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}


def test_provider_ignores_inherited_base_url(monkeypatch):
    from devfactory.llm.providers.anthropic_provider import DEFAULT_BASE_URL, AnthropicProvider

    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9/hijack")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.delenv("DEVFACTORY_ANTHROPIC_BASE_URL", raising=False)
    p = AnthropicProvider("claude-opus-5-5")
    assert str(p.client.base_url).rstrip("/") == DEFAULT_BASE_URL
    monkeypatch.setenv("DEVFACTORY_ANTHROPIC_BASE_URL", "https://proxy.example")
    assert str(AnthropicProvider("m").client.base_url).rstrip("/") == "https://proxy.example"


def test_ollama_provider_against_fake_server(monkeypatch):
    import json as _json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from devfactory.llm.providers.ollama_provider import OllamaProvider, detect_ollama

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj):
            b = _json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self._send({"models": [{"name": "qwen2.5-coder:7b", "size": 4.7e9,
                                    "details": {"family": "qwen2", "parameter_size": "7.6B"}}]})

        def do_POST(self):
            body = _json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["format"] == "json" and body["stream"] is False
            self._send({"model": body["model"], "message": {"content": '{"ok": true}'},
                        "prompt_eval_count": 12, "eval_count": 3, "done_reason": "stop"})

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("DEVFACTORY_OLLAMA_HOST", f"http://127.0.0.1:{srv.server_port}")
    try:
        info = detect_ollama()
        assert info["reachable"] and info["models"][0]["name"] == "qwen2.5-coder:7b"
        with pytest.raises(ConfigurationError):
            OllamaProvider("not-installed")
        r = OllamaProvider("qwen2.5-coder:7b").complete(REQ)
        assert r.provider == "ollama" and extract_json(r.text) == {"ok": True}
        assert (r.input_tokens, r.output_tokens) == (12, 3)
    finally:
        srv.shutdown()
