"""Offline integration tests for runner + SQLite storage + batch evaluation."""

from checks.evaluate import evaluate_batch
from checks.storage import get_check_results
from config import Settings
from llm import LLMResponse, ToolCall
from runner.run import run_suite
from runner.storage import get_turns, list_runs
from scenarios.loader import Scenario
from target_agent.tools import list_tickets


class FakeCallerLLM:
    def __init__(self):
        self.turn = 0

    def chat(self, messages, system_prompt="", tools=None, temperature=0.4, max_tokens=256):
        self.turn += 1
        if self.turn == 1:
            return LLMResponse(text="Yesterday dinner chapatis ran out.", latency_ms=5)
        return LLMResponse(text="Yes, please submit it. [END_CALL]", latency_ms=5)


class FakeAgentLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, system_prompt="", tools=None, temperature=0.2, max_tokens=1024):
        self.calls += 1
        if self.calls == 1:
            return LLMResponse(
                text="Got it: dinner, yesterday, shortage, high severity. Shall I submit this complaint?",
                latency_ms=15,
            )
        if self.calls == 2:
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="tc1",
                        name="create_ticket",
                        arguments={
                            "meal": "dinner",
                            "day": "yesterday",
                            "category": "shortage",
                            "severity": "high",
                            "details": "Chapatis ran out",
                        },
                    )
                ],
                latency_ms=20,
            )
        return LLMResponse(text="Saved your complaint as ticket #1.", latency_ms=10)


def test_runner_and_evaluate_batch_offline(tmp_path):
    db_path = tmp_path / "test_runner.db"
    scenario = Scenario(
        id="impatient_caller",
        name="Impatient Caller",
        language="english",
        persona_prompt="Short impatient replies",
        goal="Report dinner shortage",
        expect_ticket=True,
        expect_handover=False,
        expected_fields={"meal": "dinner", "day": "yesterday", "category": "shortage", "severity": "high"},
    )
    settings = Settings(
        llm_provider="fake",
        llm_api_key="",
        llm_model="fake-model",
        llm_base_url="",
        db_path=db_path,
        runs_per_scenario=1,
        max_turns=6,
        max_latency_ms=3000,
    )

    batch_id, summaries = run_suite(
        scenarios=[scenario],
        runs_per_scenario=1,
        settings=settings,
        agent_llm=FakeAgentLLM(),
        caller_llm=FakeCallerLLM(),
        db_path=db_path,
    )

    assert len(summaries) == 1
    run_id = summaries[0].run_id
    assert summaries[0].status == "completed"
    assert summaries[0].stop_reason == "caller_ended"
    assert summaries[0].ticket_count == 1

    runs = list_runs(db_path, batch_id=batch_id)
    assert len(runs) == 1
    assert len(get_turns(db_path, run_id)) == 2
    assert len(list_tickets(db_path, run_id=run_id)) == 1

    evaluated = evaluate_batch(db_path=db_path, settings=settings, batch_id=batch_id, skip_judge=True)
    assert run_id in evaluated
    saved_checks = get_check_results(db_path, run_id)
    assert len(saved_checks) == 6
    assert all(c["passed"] for c in saved_checks)
