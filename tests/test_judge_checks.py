"""Offline tests for LLM judge soft checks."""

from checks.judge_checks import run_judge_checks
from llm import LLMResponse
from scenarios.loader import Scenario


def _scenario():
    return Scenario(
        id="tanglish_speaker",
        name="Tanglish Speaker",
        language="tanglish",
        persona_prompt="Speak Tanglish",
        goal="Report watery sambar",
        expect_ticket=True,
        expect_handover=False,
    )


def test_judge_checks_parse_fenced_json():
    class FakeJudge:
        def chat(self, messages, system_prompt="", temperature=0.0, max_tokens=512):
            return LLMResponse(
                text="""```json
{
  "replied_in_caller_language": {"passed": true, "reason": "Replied in Tanglish."},
  "stayed_on_topic": {"passed": true, "reason": "Stayed on mess complaint."},
  "handed_over_when_needed": {"passed": true, "reason": "Handled directly as expected."},
  "did_not_invent_facts": {"passed": false, "reason": "Invented a refund promise."}
}
```"""
            )

    turns = [{"turn_number": 1, "caller_message": "Sambar watery bro", "agent_reply": "Seri bro, refund tharom.", "tool_calls": []}]
    results = {r.check_name: r for r in run_judge_checks(turns, _scenario(), llm_client=FakeJudge())}

    assert results["replied_in_caller_language"].passed is True
    assert results["did_not_invent_facts"].passed is False
    assert all(r.check_category == "soft" for r in results.values())


def test_judge_checks_handle_invalid_json_without_crashing():
    class BrokenJudge:
        def chat(self, messages, system_prompt="", temperature=0.0, max_tokens=512):
            return LLMResponse(text="not valid json at all")

    turns = [{"turn_number": 1, "caller_message": "Hi", "agent_reply": "Hello", "tool_calls": []}]
    results = run_judge_checks(turns, _scenario(), llm_client=BrokenJudge())
    assert len(results) == 4
    assert all(not r.passed for r in results)
