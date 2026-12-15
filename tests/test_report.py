"""Offline tests for the FastAPI report endpoint and HTML page."""

from fastapi.testclient import TestClient

from checks.models import CheckResult
from checks.storage import save_check_results
from report.app import create_app
from runner.storage import save_run, save_turn


def test_report_endpoints_return_html_and_aggregated_json(tmp_path):
    db_path = tmp_path / "report_test.db"
    save_turn(
        db_path=db_path,
        run_id="r1",
        turn_number=1,
        caller_message="Dinner was cold",
        agent_reply="Sorry about that.",
        tool_calls=[],
        agent_latency_ms=120,
        caller_latency_ms=80,
    )
    save_run(
        db_path=db_path,
        run_id="r1",
        batch_id="batch-1",
        scenario_id="impatient_caller",
        scenario_name="Impatient Caller",
        status="completed",
        stop_reason="caller_ended",
        total_turns=1,
        avg_latency_ms=120.0,
        max_latency_ms=120,
    )
    save_check_results(
        db_path,
        "r1",
        [
            CheckResult("hard", "ticket_expectation", False, "Expected 1 ticket, found 0."),
            CheckResult("soft", "replied_in_caller_language", True, "Matched English."),
            CheckResult("latency", "latency_threshold", True, "120ms <= 3000ms."),
        ],
    )

    client = TestClient(create_app(db_path=db_path))

    html_res = client.get("/")
    assert html_res.status_code == 200
    assert "CallTester — Automated Voice Agent QA" in html_res.text

    api_res = client.get("/api/report")
    assert api_res.status_code == 200
    payload = api_res.json()
    assert payload["total_runs"] == 1
    assert len(payload["scenarios"]) == 1
    sc = payload["scenarios"][0]
    assert sc["scenario_id"] == "impatient_caller"
    assert sc["hard_failures"] == 1
    assert sc["soft_failures"] == 0
    assert sc["pass_rate_pct"] == 0.0
    assert len(sc["runs"][0]["turns"]) == 1

    sc_res = client.get("/api/scenarios")
    assert sc_res.status_code == 200
    assert len(sc_res.json()) == 6


def test_report_live_chat_endpoint_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    client = TestClient(create_app(db_path=tmp_path / "chat_test.db"))
    res = client.post("/api/chat", json={"message": "Innaiku lunch sambar watery"})
    assert res.status_code == 200
    body = res.json()
    assert "[FAKE LLM]" in body["reply"]
    assert body["session_id"]
