"""SQLite storage for hard, latency, and soft check results."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any

from checks.models import CheckResult


def init_checks_db(db_path: Path) -> None:
    """Create the check_results table if it does not already exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS check_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    check_category TEXT NOT NULL,
                    check_name TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )


def save_check_results(db_path: Path, run_id: str, results: list[CheckResult]) -> None:
    """Replace any existing check results for run_id with the latest evaluation."""
    init_checks_db(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute("DELETE FROM check_results WHERE run_id = ?", (run_id,))
            conn.executemany(
                """
                INSERT INTO check_results (
                    run_id, check_category, check_name, passed, reason, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        r.check_category,
                        r.check_name,
                        1 if r.passed else 0,
                        r.reason,
                        created_at,
                    )
                    for r in results
                ],
            )


def get_check_results(db_path: Path, run_id: str) -> list[dict[str, Any]]:
    """Fetch saved check results for a run_id."""
    if not db_path.exists():
        return []
    init_checks_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM check_results WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    return [
        {
            **dict(row),
            "passed": bool(row["passed"]),
        }
        for row in rows
    ]
