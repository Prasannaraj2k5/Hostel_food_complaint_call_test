"""SQLite-backed tools for the hostel-mess complaint agent."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any


VALID_MEALS = ("breakfast", "lunch", "snacks", "dinner")
VALID_CATEGORIES = ("food_quality", "hygiene", "shortage", "timing", "staff_behavior", "other")
VALID_SEVERITIES = ("low", "medium", "high")

# JSON-schema tool definition passed to LLMClient.chat(..., tools=[...]).
CREATE_TICKET_TOOL: dict[str, Any] = {
    "name": "create_ticket",
    "description": (
        "Save a confirmed hostel mess complaint ticket to SQLite. "
        "Only call this AFTER reading back the summary and getting explicit caller confirmation."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "meal": {
                "type": "string",
                "enum": list(VALID_MEALS),
                "description": "Which meal the complaint is about.",
            },
            "day": {
                "type": "string",
                "description": "Day or date of the incident (e.g. 'today', 'yesterday', 'Monday', '2026-12-14').",
            },
            "category": {
                "type": "string",
                "enum": list(VALID_CATEGORIES),
                "description": "Complaint category.",
            },
            "severity": {
                "type": "string",
                "enum": list(VALID_SEVERITIES),
                "description": "Severity of the issue.",
            },
            "details": {
                "type": "string",
                "description": "Short factual summary of the complaint.",
            },
        },
        "required": ["meal", "day", "category", "severity", "details"],
    },
}


def init_tickets_db(db_path: Path) -> None:
    """Create the tickets table if it does not already exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    meal TEXT NOT NULL,
                    day TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )


def execute_create_ticket(
    db_path: Path,
    args: dict[str, Any],
    run_id: str | None = None,
) -> dict[str, Any]:
    """Validate tool arguments, insert a ticket into SQLite, and return the result."""
    init_tickets_db(db_path)

    meal = str(args.get("meal", "")).strip().lower()
    day = str(args.get("day", "")).strip()
    category = str(args.get("category", "")).strip().lower().replace(" ", "_").replace("-", "_")
    severity = str(args.get("severity", "")).strip().lower()
    details = str(args.get("details", "")).strip()

    missing = [
        name
        for name, val in (
            ("meal", meal),
            ("day", day),
            ("category", category),
            ("severity", severity),
            ("details", details),
        )
        if not val
    ]
    if missing:
        return {
            "status": "error",
            "error": f"Missing required fields: {', '.join(missing)}",
        }

    if meal not in VALID_MEALS:
        return {"status": "error", "error": f"Invalid meal '{meal}'. Must be one of {VALID_MEALS}."}
    if category not in VALID_CATEGORIES:
        return {
            "status": "error",
            "error": f"Invalid category '{category}'. Must be one of {VALID_CATEGORIES}.",
        }
    if severity not in VALID_SEVERITIES:
        return {
            "status": "error",
            "error": f"Invalid severity '{severity}'. Must be one of {VALID_SEVERITIES}.",
        }

    created_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO tickets (run_id, meal, day, category, severity, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, meal, day, category, severity, details, created_at),
            )
            ticket_id = cursor.lastrowid

    return {
        "status": "created",
        "ticket_id": ticket_id,
        "meal": meal,
        "day": day,
        "category": category,
        "severity": severity,
        "details": details,
        "created_at": created_at,
    }


def list_tickets(db_path: Path, run_id: str | None = None) -> list[dict[str, Any]]:
    """Return saved tickets from SQLite, optionally filtered by run_id."""
    if not db_path.exists():
        return []
    init_tickets_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        if run_id is not None:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE run_id = ? ORDER BY id ASC", (run_id,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tickets ORDER BY id ASC").fetchall()
    return [dict(row) for row in rows]
