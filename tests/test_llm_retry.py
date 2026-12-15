"""Offline tests for HTTP 429 retry-with-backoff in llm.py."""

import httpx

from config import Settings
from llm import LLMClient


def test_llm_retries_on_429_and_succeeds(monkeypatch):
    calls = {"count": 0}
    sleeps: list[float] = []

    class FakeResponse:
        def __init__(self, status_code: int, body: dict, headers: dict | None = None):
            self.status_code = status_code
            self._body = body
            self.headers = headers or {}
            self.text = str(body)

        def json(self):
            return self._body

        def raise_for_status(self):
            if self.status_code >= 400:
                request = httpx.Request("POST", "https://example.com")
                raise httpx.HTTPStatusError("err", request=request, response=self)

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["count"] += 1
        if calls["count"] == 1:
            return FakeResponse(429, {"error": "rate limit"}, headers={"Retry-After": "0.5"})
        return FakeResponse(
            200,
            {"choices": [{"message": {"content": "Recovered!", "tool_calls": None}}]},
        )

    monkeypatch.setattr("llm.httpx.post", fake_post)
    monkeypatch.setattr("llm.time.sleep", lambda s: sleeps.append(s))

    settings = Settings(
        llm_provider="openai",
        llm_api_key="test-key",
        llm_model="gpt-4o-mini",
        llm_base_url="",
        db_path=__import__("pathlib").Path("unused.db"),
        runs_per_scenario=1,
        max_turns=12,
        max_latency_ms=3000,
    )
    resp = LLMClient(settings).chat([{"role": "user", "content": "hi"}])

    assert resp.text == "Recovered!"
    assert calls["count"] == 2
    assert sleeps == [0.5]
