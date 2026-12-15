"""Conversation runner that pits caller personas against the target agent."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import uuid

from config import Settings
from llm import LLMClient
from runner.audio import ensure_audio_allowed, round_trip_audio
from runner.caller_sim import CallerSimulator
from runner.storage import get_run, get_turns, list_runs, save_run, save_turn
from scenarios.loader import Scenario, load_scenarios
from target_agent.agent import HostelMessAgent
from target_agent.tools import list_tickets


@dataclass
class RunSummary:
    """Summary returned after running a single scenario conversation."""

    run_id: str
    batch_id: str
    scenario_id: str
    status: str
    stop_reason: str
    total_turns: int
    avg_latency_ms: float
    max_latency_ms: int
    ticket_count: int
    error_message: str | None = None


def run_single_conversation(
    scenario: Scenario,
    settings: Settings,
    batch_id: str,
    agent_llm: Any | None = None,
    caller_llm: Any | None = None,
    db_path: Path | None = None,
    max_turns: int | None = None,
    use_audio: bool = False,
) -> RunSummary:
    """Run one multi-turn conversation for a scenario and persist everything to SQLite."""
    if use_audio:
        ensure_audio_allowed(scenario.id)

    target_db = db_path or settings.db_path
    turns_limit = max_turns or settings.max_turns
    run_id = f"{scenario.id}-{uuid.uuid4().hex[:8]}"

    agent = HostelMessAgent(
        llm_client=agent_llm or LLMClient(settings),
        db_path=target_db,
        run_id=run_id,
    )
    caller = CallerSimulator(
        scenario=scenario,
        llm_client=caller_llm or LLMClient(settings),
    )

    latencies: list[int] = []
    total_turns = 0
    stop_reason = "max_turns"
    status = "completed"
    error_message: str | None = None
    last_agent_reply: str | None = None

    try:
        for turn_number in range(1, turns_limit + 1):
            caller_turn = caller.next_turn(last_agent_reply)
            if not caller_turn.message and caller_turn.ended:
                stop_reason = "caller_ended"
                break

            caller_text = (
                round_trip_audio(caller_turn.message, lang=scenario.language)
                if use_audio and caller_turn.message
                else caller_turn.message
            )

            agent_turn = agent.step(caller_text)
            save_turn(
                db_path=target_db,
                run_id=run_id,
                turn_number=turn_number,
                caller_message=caller_text,
                agent_reply=agent_turn.reply,
                tool_calls=agent_turn.tool_calls,
                agent_latency_ms=agent_turn.latency_ms,
                caller_latency_ms=caller_turn.latency_ms,
            )

            total_turns += 1
            latencies.append(agent_turn.latency_ms)
            last_agent_reply = agent_turn.reply

            if caller_turn.ended:
                stop_reason = "caller_ended"
                break
    except Exception as exc:
        status = "error"
        stop_reason = "error"
        error_message = str(exc)

    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    max_latency = max(latencies) if latencies else 0
    save_run(
        db_path=target_db,
        run_id=run_id,
        batch_id=batch_id,
        scenario_id=scenario.id,
        scenario_name=scenario.name,
        status=status,
        stop_reason=stop_reason,
        total_turns=total_turns,
        avg_latency_ms=avg_latency,
        max_latency_ms=max_latency,
        error_message=error_message,
    )

    tickets = list_tickets(target_db, run_id=run_id)
    return RunSummary(
        run_id=run_id,
        batch_id=batch_id,
        scenario_id=scenario.id,
        status=status,
        stop_reason=stop_reason,
        total_turns=total_turns,
        avg_latency_ms=avg_latency,
        max_latency_ms=max_latency,
        ticket_count=len(tickets),
        error_message=error_message,
    )


def run_suite(
    scenarios: list[Scenario],
    runs_per_scenario: int,
    settings: Settings,
    agent_llm: Any | None = None,
    caller_llm: Any | None = None,
    db_path: Path | None = None,
    max_turns: int | None = None,
    use_audio: bool = False,
) -> tuple[str, list[RunSummary]]:
    """Run N conversations per scenario and return (batch_id, summaries)."""
    batch_id = f"batch-{uuid.uuid4().hex[:8]}"
    summaries: list[RunSummary] = []
    total_jobs = len(scenarios) * runs_per_scenario
    job_idx = 0

    for scenario in scenarios:
        for run_idx in range(1, runs_per_scenario + 1):
            job_idx += 1
            summary = run_single_conversation(
                scenario=scenario,
                settings=settings,
                batch_id=batch_id,
                agent_llm=agent_llm,
                caller_llm=caller_llm,
                db_path=db_path,
                max_turns=max_turns,
                use_audio=use_audio,
            )
            summaries.append(summary)
            print(
                f"[{job_idx}/{total_jobs}] {scenario.id} (run {run_idx}/{runs_per_scenario}) -> "
                f"run_id={summary.run_id} status={summary.status} "
                f"turns={summary.total_turns} tickets={summary.ticket_count} "
                f"avg={summary.avg_latency_ms}ms stop={summary.stop_reason}"
            )
            if summary.error_message:
                print(f"    error: {summary.error_message}")

    return batch_id, summaries


def print_transcript(db_path: Path, run_id: str) -> None:
    """Print a human-readable transcript and saved tickets for one run."""
    run = get_run(db_path, run_id)
    if not run:
        print(f"Run '{run_id}' not found in {db_path}.")
        return

    print(
        f"=== Run {run['run_id']} | {run['scenario_id']} | "
        f"status={run['status']} stop={run['stop_reason']} avg={run['avg_latency_ms']}ms ==="
    )
    if run["error_message"]:
        print(f"Error: {run['error_message']}")

    for turn in get_turns(db_path, run_id):
        print(f"\n[Turn {turn['turn_number']}]")
        print(f"  Caller: {turn['caller_message']}")
        for tc in turn["tool_calls"]:
            print(f"  Tool:   {tc['name']}({tc['arguments']}) -> {tc['result']}")
        print(f"  Agent ({turn['agent_latency_ms']}ms): {turn['agent_reply']}")

    tickets = list_tickets(db_path, run_id=run_id)
    print(f"\nTickets saved in SQLite ({len(tickets)}): {tickets}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CallTester scenarios against the target agent.")
    parser.add_argument(
        "--scenario",
        action="append",
        help="Scenario ID to run (repeatable). Defaults to all scenarios.",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=None,
        help="Runs per scenario (defaults to RUNS_PER_SCENARIO in .env).",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=None,
        help="Max turns per conversation (defaults to CALLTESTER_MAX_TURNS).",
    )
    parser.add_argument(
        "--inspect",
        type=str,
        default=None,
        help="Print transcript from SQLite for a specific run_id instead of running.",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="Print the most recent run transcript stored in SQLite.",
    )
    parser.add_argument(
        "--audio",
        action="store_true",
        help="Optional TTS->STT round-trip mode (restricted to impatient_caller and tanglish_speaker).",
    )
    args = parser.parse_args()

    settings = Settings.from_env()

    if args.inspect:
        print_transcript(settings.db_path, args.inspect)
        return

    if args.latest:
        runs = list_runs(settings.db_path)
        if not runs:
            print(f"No runs recorded yet in {settings.db_path}.")
            return
        print_transcript(settings.db_path, runs[0]["run_id"])
        return

    scenarios = load_scenarios(scenario_ids=args.scenario)
    runs_per_scenario = args.runs if args.runs is not None else settings.runs_per_scenario
    batch_id, _ = run_suite(
        scenarios=scenarios,
        runs_per_scenario=runs_per_scenario,
        settings=settings,
        max_turns=args.max_turns,
        use_audio=args.audio,
    )
    print(f"\nCompleted batch {batch_id}. Inspect any run with: python -m runner.run --inspect <run_id>")


if __name__ == "__main__":
    main()
