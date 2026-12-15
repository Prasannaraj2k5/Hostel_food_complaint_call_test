"""Evaluate recorded runs with hard checks, latency check, and LLM judge checks."""

import argparse
from pathlib import Path
from typing import Any

from checks.hard_checks import run_hard_checks
from checks.judge_checks import run_judge_checks
from checks.models import CheckResult
from checks.storage import save_check_results
from config import Settings
from runner.storage import get_run, get_turns, list_runs
from scenarios.loader import Scenario, load_scenarios
from target_agent.tools import list_tickets


def evaluate_run(
    db_path: Path,
    run_id: str,
    scenario: Scenario,
    settings: Settings,
    judge_llm: Any | None = None,
    skip_judge: bool = False,
) -> list[CheckResult]:
    """Run hard + latency (+ optional LLM judge) checks for one run and save to SQLite."""
    run = get_run(db_path, run_id)
    if not run:
        raise ValueError(f"Run '{run_id}' not found in {db_path}.")

    turns = get_turns(db_path, run_id)
    tickets = list_tickets(db_path, run_id=run_id)

    results = run_hard_checks(
        run=run,
        turns=turns,
        tickets=tickets,
        scenario=scenario,
        max_latency_ms=settings.max_latency_ms,
    )
    if not skip_judge:
        results.extend(run_judge_checks(turns=turns, scenario=scenario, llm_client=judge_llm))

    save_check_results(db_path, run_id, results)
    return results


def evaluate_batch(
    db_path: Path,
    settings: Settings,
    batch_id: str | None = None,
    judge_llm: Any | None = None,
    skip_judge: bool = False,
) -> dict[str, list[CheckResult]]:
    """Evaluate all runs in a batch (or all runs in DB if batch_id is None)."""
    scenarios_by_id = {s.id: s for s in load_scenarios()}
    runs = list_runs(db_path, batch_id=batch_id)
    evaluated: dict[str, list[CheckResult]] = {}

    for run in runs:
        scenario = scenarios_by_id.get(run["scenario_id"])
        if not scenario:
            continue
        results = evaluate_run(
            db_path=db_path,
            run_id=run["run_id"],
            scenario=scenario,
            settings=settings,
            judge_llm=judge_llm,
            skip_judge=skip_judge,
        )
        evaluated[run["run_id"]] = results
        passed_count = sum(1 for r in results if r.passed)
        print(f"Evaluated {run['run_id']}: {passed_count}/{len(results)} checks passed")

    return evaluated


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate recorded CallTester runs.")
    parser.add_argument("--batch", type=str, default=None, help="Evaluate only a specific batch_id.")
    parser.add_argument("--run", type=str, default=None, help="Evaluate a single run_id.")
    parser.add_argument("--skip-judge", action="store_true", help="Skip LLM judge soft checks.")
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.run:
        run = get_run(settings.db_path, args.run)
        if not run:
            raise SystemExit(f"Run '{args.run}' not found.")
        scenarios_by_id = {s.id: s for s in load_scenarios()}
        scenario = scenarios_by_id[run["scenario_id"]]
        results = evaluate_run(
            db_path=settings.db_path,
            run_id=args.run,
            scenario=scenario,
            settings=settings,
            skip_judge=args.skip_judge,
        )
        for r in results:
            tag = "PASS" if r.passed else "FAIL"
            print(f"[{tag}] ({r.check_category}) {r.check_name}: {r.reason}")
        return

    evaluate_batch(
        db_path=settings.db_path,
        settings=settings,
        batch_id=args.batch,
        skip_judge=args.skip_judge,
    )


if __name__ == "__main__":
    main()
