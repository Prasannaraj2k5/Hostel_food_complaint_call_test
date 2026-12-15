"""FastAPI report server and SQLite aggregation for CallTester."""

from pathlib import Path
from typing import Any
import uuid

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from checks.evaluate import evaluate_batch
from checks.storage import get_check_results
from config import Settings
from runner.run import run_suite
from runner.storage import get_turns, list_runs
from scenarios.loader import load_scenarios
from target_agent.agent import HostelMessAgent
from target_agent.tools import list_tickets


INDEX_HTML_PATH = Path(__file__).with_name("index.html")


def build_report_payload(db_path: Path, batch_id: str | None = None) -> dict[str, Any]:
    """Aggregate runs, check results, latency metrics, and transcripts from SQLite."""
    all_runs = list_runs(db_path)
    batches = sorted({r["batch_id"] for r in all_runs}, reverse=True)
    runs = [r for r in all_runs if batch_id is None or r["batch_id"] == batch_id]

    scenarios_map: dict[str, dict[str, Any]] = {}

    for run in runs:
        run_id = run["run_id"]
        sid = run["scenario_id"]
        checks = get_check_results(db_path, run_id)
        turns = get_turns(db_path, run_id)
        tickets = list_tickets(db_path, run_id=run_id)

        hard_fails = [c for c in checks if not c["passed"] and c["check_category"] == "hard"]
        latency_fails = [c for c in checks if not c["passed"] and c["check_category"] == "latency"]
        soft_fails = [c for c in checks if not c["passed"] and c["check_category"] == "soft"]
        run_passed = bool(checks) and all(c["passed"] for c in checks)

        if sid not in scenarios_map:
            scenarios_map[sid] = {
                "scenario_id": sid,
                "scenario_name": run["scenario_name"],
                "total_runs": 0,
                "passed_runs": 0,
                "evaluated_runs": 0,
                "pass_rate_pct": 0.0,
                "avg_latency_ms": 0.0,
                "max_latency_ms": 0,
                "hard_failures": 0,
                "latency_failures": 0,
                "soft_failures": 0,
                "failure_reasons": [],
                "runs": [],
                "_latencies": [],
                "_seen_reasons": set(),
            }

        bucket = scenarios_map[sid]
        bucket["total_runs"] += 1
        if checks:
            bucket["evaluated_runs"] += 1
        if run_passed:
            bucket["passed_runs"] += 1

        bucket["hard_failures"] += len(hard_fails)
        bucket["latency_failures"] += len(latency_fails)
        bucket["soft_failures"] += len(soft_fails)
        bucket["_latencies"].append(float(run["avg_latency_ms"]))
        bucket["max_latency_ms"] = max(bucket["max_latency_ms"], int(run["max_latency_ms"]))

        for fail in hard_fails + latency_fails + soft_fails:
            key = (fail["check_category"], fail["check_name"], fail["reason"])
            if key not in bucket["_seen_reasons"]:
                bucket["_seen_reasons"].add(key)
                bucket["failure_reasons"].append(
                    {
                        "category": fail["check_category"],
                        "check_name": fail["check_name"],
                        "reason": fail["reason"],
                    }
                )

        bucket["runs"].append(
            {
                "run_id": run_id,
                "batch_id": run["batch_id"],
                "status": run["status"],
                "stop_reason": run["stop_reason"],
                "total_turns": run["total_turns"],
                "avg_latency_ms": run["avg_latency_ms"],
                "max_latency_ms": run["max_latency_ms"],
                "created_at": run["created_at"],
                "passed": run_passed,
                "evaluated": bool(checks),
                "checks": checks,
                "tickets": tickets,
                "turns": turns,
            }
        )

    scenario_list: list[dict[str, Any]] = []
    for bucket in scenarios_map.values():
        lats = bucket.pop("_latencies")
        bucket.pop("_seen_reasons")
        bucket["avg_latency_ms"] = round(sum(lats) / len(lats), 1) if lats else 0.0
        denom = bucket["evaluated_runs"] or bucket["total_runs"]
        bucket["pass_rate_pct"] = round((bucket["passed_runs"] / denom) * 100, 1) if denom else 0.0
        scenario_list.append(bucket)

    return {
        "db_path": str(db_path),
        "selected_batch": batch_id,
        "batches": batches,
        "total_runs": len(runs),
        "scenarios": scenario_list,
    }


class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = ""
    reset: bool = False


class RunRequest(BaseModel):
    scenario_id: str | None = None
    runs: int = 1
    run_judge: bool = False


def create_app(db_path: Path | None = None) -> FastAPI:
    """Create the FastAPI app serving the CallTester report UI and JSON API."""
    app = FastAPI(title="CallTester Report")
    settings = Settings.from_env()
    resolved_db = db_path or settings.db_path
    chat_sessions: dict[str, HostelMessAgent] = {}

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/scenarios")
    def get_scenarios() -> list[dict[str, str]]:
        return [{"id": s.id, "name": s.name, "language": s.language} for s in load_scenarios()]

    @app.get("/api/report")
    def get_report(batch_id: str | None = Query(default=None)) -> dict[str, Any]:
        return build_report_payload(resolved_db, batch_id=batch_id or None)

    @app.get("/api/tickets")
    def get_tickets() -> list[dict[str, Any]]:
        return list(reversed(list_tickets(resolved_db)))

    @app.post("/api/chat")
    def chat_with_agent(req: ChatRequest) -> Any:
        sid = req.session_id or f"web-{uuid.uuid4().hex[:8]}"
        if req.reset or sid not in chat_sessions:
            chat_sessions[sid] = HostelMessAgent(db_path=resolved_db, run_id=sid)
            if req.reset and not req.message.strip():
                return {"session_id": sid, "reply": "", "tool_calls": [], "latency_ms": 0, "tickets": []}

        try:
            turn = chat_sessions[sid].step(req.message)
        except Exception as exc:
            return JSONResponse(status_code=502, content={"detail": str(exc)})

        return {
            "session_id": sid,
            "reply": turn.reply,
            "tool_calls": turn.tool_calls,
            "latency_ms": turn.latency_ms,
            "tickets": list_tickets(resolved_db, run_id=sid),
        }

    @app.post("/api/run")
    def trigger_run(req: RunRequest) -> Any:
        try:
            selected = [req.scenario_id] if req.scenario_id else None
            scenarios = load_scenarios(scenario_ids=selected)
            batch_id, summaries = run_suite(
                scenarios=scenarios,
                runs_per_scenario=max(1, min(req.runs, 5)),
                settings=settings,
                db_path=resolved_db,
            )
            evaluate_batch(
                db_path=resolved_db,
                settings=settings,
                batch_id=batch_id,
                skip_judge=not req.run_judge,
            )
        except Exception as exc:
            return JSONResponse(status_code=502, content={"detail": str(exc)})

        return {
            "batch_id": batch_id,
            "total_runs": len(summaries),
        }

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return INDEX_HTML_PATH.read_text(encoding="utf-8")

    return app


app = create_app()
