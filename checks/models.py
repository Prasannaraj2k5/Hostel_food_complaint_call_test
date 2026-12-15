"""Shared data structures for hard, latency, and soft judge checks."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single check on a conversation run."""

    check_category: str  # "hard" | "latency" | "soft"
    check_name: str
    passed: bool
    reason: str
