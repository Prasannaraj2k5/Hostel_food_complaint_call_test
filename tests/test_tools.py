"""Regression tests for target_agent tools and confirmation-turn edge cases."""

from checks.hard_checks import run_hard_checks
from scenarios.loader import Scenario
from target_agent.tools import execute_create_ticket


def test_create_ticket_normalizes_category_spaces_and_hyphens(tmp_path):
    db_path = tmp_path / "tools.db"
    res = execute_create_ticket(
        db_path,
        {
            "meal": "lunch",
            "day": "today",
            "category": "food quality",
            "severity": "medium",
            "details": "Watery sambar",
        },
        run_id="r-norm",
    )
    assert res["status"] == "created"
    assert res["category"] == "food_quality"


def test_confirmed_before_saving_rejects_stale_turn_1_confirmation():
    scenario = Scenario(
        id="changes_mind_test",
        name="Changes Mind",
        language="english",
        persona_prompt="",
        goal="",
        expect_ticket=True,
        expect_handover=False,
        expected_fields={"meal": "dinner", "day": "Monday", "category": "shortage", "severity": "low"},
    )
    run = {"status": "completed", "avg_latency_ms": 100.0, "max_latency_ms": 100}
    turns = [
        {"turn_number": 1, "caller_message": "Breakfast hair", "agent_reply": "Shall I submit breakfast?", "tool_calls": []},
        {"turn_number": 2, "caller_message": "Wait, change to dinner Monday rice shortage low.", "agent_reply": "Okay noted.", "tool_calls": []},
        {
            "turn_number": 3,
            "caller_message": "Hello?",
            "agent_reply": "Saved ticket #1.",
            "tool_calls": [{"name": "create_ticket", "arguments": {}, "result": {"status": "created", "ticket_id": 1}}],
        },
    ]
    tickets = [{"id": 1, "meal": "dinner", "day": "Monday", "category": "shortage", "severity": "low", "details": "Rice"}]

    checks = {r.check_name: r for r in run_hard_checks(run, turns, tickets, scenario, max_latency_ms=3000)}
    assert not checks["confirmed_before_saving"].passed
