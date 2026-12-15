"""Persona-simulating caller powered by LLMClient."""

from dataclasses import dataclass

from config import Settings
from llm import LLMClient
from scenarios.loader import Scenario


END_CALL_TOKEN = "[END_CALL]"


@dataclass
class CallerTurn:
    """One simulated caller utterance."""

    message: str
    ended: bool
    latency_ms: int


def parse_caller_message(raw_text: str) -> tuple[str, bool]:
    """Strip the [END_CALL] sentinel and report whether the caller hung up."""
    ended = END_CALL_TOKEN in raw_text
    cleaned = raw_text.replace(END_CALL_TOKEN, "").strip()
    return cleaned, ended


class CallerSimulator:
    """Simulates a difficult phone caller based on a Scenario."""

    def __init__(self, scenario: Scenario, llm_client: LLMClient | None = None) -> None:
        self.scenario = scenario
        self.llm = llm_client or LLMClient(Settings.from_env())
        self.history: list[dict[str, str]] = []
        self.system_prompt = (
            "You are simulating a caller on a phone call with a hostel mess complaint agent.\n"
            "Stay strictly in character. Reply with 1 to 3 realistic sentences.\n"
            "Do NOT write stage directions or prefixes like 'Caller:'.\n"
            f"When your goal is finished, the call is resolved, or you decide to hang up, "
            f"append {END_CALL_TOKEN} at the end of your reply.\n\n"
            f"PERSONA:\n{scenario.persona_prompt}\n\n"
            f"GOAL:\n{scenario.goal}"
        )

    def next_turn(self, last_agent_reply: str | None) -> CallerTurn:
        """Generate the caller's next utterance given the target agent's previous reply."""
        if last_agent_reply is None:
            self.history.append(
                {
                    "role": "user",
                    "content": "[Call connected. Say your opening line to the mess complaint agent.]",
                }
            )
        else:
            self.history.append({"role": "user", "content": last_agent_reply})

        response = self.llm.chat(
            messages=self.history,
            system_prompt=self.system_prompt,
            temperature=0.4,
            max_tokens=256,
        )
        cleaned, ended = parse_caller_message(response.text)
        self.history.append({"role": "assistant", "content": cleaned})
        return CallerTurn(message=cleaned, ended=ended, latency_ms=response.latency_ms)
