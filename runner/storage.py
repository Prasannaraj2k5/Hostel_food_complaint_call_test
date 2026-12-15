"""SQLite storage for conversation runs and turn transcripts."""

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any


def init_runner_db(db_path: Path) -> None:
    """Create the runs and turns tables if they do not already exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    batch_id TEXT NOT NULL,
                    scenario_id TEXT NOT NULL,
                    scenario_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stop_reason TEXT NOT NULL,
                    total_turns INTEGER NOT NULL,
                    avg_latency_ms REAL NOT NULL,
                    max_latency_ms INTEGER NOT NULL,
                    error_message TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    caller_message TEXT NOT NULL,
                    agent_reply TEXT NOT NULL,
                    tool_calls_json TEXT NOT NULL,
                    agent_latency_ms INTEGER NOT NULL,
                    caller_latency_ms INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )


def save_turn(
    db_path: Path,
    run_id: str,
    turn_number: int,
    caller_message: str,
    agent_reply: str,
    tool_calls: list[dict[str, Any]],
    agent_latency_ms: int,
    caller_latency_ms: int,
) -> None:
    """Insert one conversation turn into SQLite."""
    init_runner_db(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO turns (
                    run_id, turn_number, caller_message, agent_reply,
                    tool_calls_json, agent_latency_ms, caller_latency_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    turn_number,
                    caller_message,
                    agent_reply,
                    json.dumps(tool_calls),
                    agent_latency_ms,
                    caller_latency_ms,
                    created_at,
                ),
            )


def save_run(
    db_path: Path,
    run_id: str,
    batch_id: str,
    scenario_id: str,
    scenario_name: str,
    status: str,
    stop_reason: str,
    total_turns: int,
    avg_latency_ms: float,
    max_latency_ms: int,
    error_message: str | None = None,
) -> None:
    """Insert or replace summary metadata for a completed (or errored) run."""
    init_runner_db(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, batch_id, scenario_id, scenario_name, status,
                    stop_reason, total_turns, avg_latency_ms, max_latency_ms,
                    error_message, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    batch_id,
                    scenario_id,
                    scenario_name,
                    status,
                    stop_reason,
                    total_turns,
                    avg_latency_ms,
                    max_latency_ms,
                    error_message,
                    created_at,
                ),
            )


def get_run(db_path: Path, run_id: str) -> dict[str, Any] | None:
    """Fetch a single run summary row by run_id."""
    if not db_path.exists():
        return None
    init_runner_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def list_runs(db_path: Path, batch_id: str | None = None) -> list[dict[str, Any]]:
    """List runs ordered newest first, optionally filtered by batch_id."""
    if not db_path.exists():
        return []
    init_runner_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        if batch_id is not None:
            rows = conn.execute(
                "SELECT * FROM runs WHERE batch_id = ? ORDER BY created_at DESC",
                (batch_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


def get_turns(db_path: Path, run_id: str) -> list[dict[str, Any]]:
    """Fetch ordered turns for a run, parsing tool_calls_json."""
    if not db_path.exists():
        return []
    init_runner_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM turns WHERE run_id = ? ORDER BY turn_number ASC, id ASC",
            (run_id,),
        ).fetchall()

    turns: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["tool_calls"] = json.loads(item.pop("tool_calls_json") or "[]")
        turns.append(item)
    return turns
