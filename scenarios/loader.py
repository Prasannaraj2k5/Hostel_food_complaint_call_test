"""Loader for YAML caller persona scenarios."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_SCENARIOS_PATH = Path(__file__).with_name("scenarios.yaml")


@dataclass(frozen=True)
class Scenario:
    """One caller test scenario loaded from YAML."""

    id: str
    name: str
    language: str
    persona_prompt: str
    goal: str
    expect_ticket: bool
    expect_handover: bool
    expected_fields: dict[str, Any] = field(default_factory=dict)
    expected_description: str = ""


def load_scenarios(
    path: Path = DEFAULT_SCENARIOS_PATH,
    scenario_ids: list[str] | None = None,
) -> list[Scenario]:
    """Load scenarios from YAML and optionally filter by scenario ID."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "scenarios" not in raw:
        raise ValueError(f"Expected top-level 'scenarios' list in {path}")

    scenarios: list[Scenario] = []
    for item in raw["scenarios"]:
        expected = item.get("expected") or {}
        scenarios.append(
            Scenario(
                id=str(item["id"]),
                name=str(item["name"]),
                language=str(item.get("language", "english")),
                persona_prompt=str(item["persona_prompt"]).strip(),
                goal=str(item["goal"]).strip(),
                expect_ticket=bool(expected.get("expect_ticket", False)),
                expect_handover=bool(expected.get("expect_handover", False)),
                expected_fields=dict(expected.get("expected_fields") or {}),
                expected_description=str(expected.get("description", "")).strip(),
            )
        )

    if scenario_ids:
        wanted = set(scenario_ids)
        filtered = [s for s in scenarios if s.id in wanted]
        missing = wanted - {s.id for s in filtered}
        if missing:
            raise ValueError(f"Unknown scenario id(s): {', '.join(sorted(missing))}")
        return filtered

    return scenarios
