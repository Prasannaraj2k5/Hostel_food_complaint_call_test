"""Hostel-mess complaint voice agent (text turn loop + tool execution)."""

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from config import Settings
from llm import LLMClient, LLMResponse
from target_agent.tools import CREATE_TICKET_TOOL, execute_create_ticket, init_tickets_db


DEFAULT_PROMPT_PATH = Path(__file__).with_name("system_prompt.txt")


def load_system_prompt(path: Path = DEFAULT_PROMPT_PATH) -> str:
    """Read the target agent's system prompt from disk."""
    return path.read_text(encoding="utf-8").strip()


@dataclass
class AgentTurnResult:
    """Output of a single user->agent turn."""

    reply: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: int = 0


class HostelMessAgent:
    """Stateful conversational agent that handles hostel-mess complaints."""

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        db_path: Path | None = None,
        run_id: str | None = None,
        system_prompt: str | None = None,
    ) -> None:
        settings = Settings.from_env()
        self.llm = llm_client or LLMClient(settings)
        self.db_path = db_path or settings.db_path
        self.run_id = run_id
        self.system_prompt = system_prompt if system_prompt is not None else load_system_prompt()
        self.messages: list[dict[str, Any]] = []
        init_tickets_db(self.db_path)

    def reset(self, run_id: str | None = None) -> None:
        """Clear conversation history for a fresh call."""
        self.messages = []
        if run_id is not None:
            self.run_id = run_id

    def step(self, user_message: str, max_tool_rounds: int = 3) -> AgentTurnResult:
        """Process one caller message, run any tool calls, and return the agent's reply."""
        self.messages.append({"role": "user", "content": user_message})

        recorded_tools: list[dict[str, Any]] = []
        total_latency_ms = 0
        response: LLMResponse | None = None

        for _ in range(max_tool_rounds + 1):
            response = self.llm.chat(
                messages=self.messages,
                system_prompt=self.system_prompt,
                tools=[CREATE_TICKET_TOOL],
            )
            total_latency_ms += response.latency_ms

            if not response.tool_calls:
                self.messages.append({"role": "assistant", "content": response.text})
                return AgentTurnResult(
                    reply=response.text,
                    tool_calls=recorded_tools,
                    latency_ms=total_latency_ms,
                )

            # Record the assistant's tool-call turn in conversation history before sending results.
            self.messages.append(
                {
                    "role": "assistant",
                    "content": response.text,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "name": tc.name,
                            "arguments": tc.arguments,
                            "extra_content": tc.extra_content,
                        }
                        for tc in response.tool_calls
                    ],
                }
            )

            for tc in response.tool_calls:
                result = self._run_tool(tc.name, tc.arguments)
                recorded_tools.append(
                    {
                        "id": tc.id,
                        "name": tc.name,
                        "arguments": tc.arguments,
                        "result": result,
                    }
                )
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": json.dumps(result),
                    }
                )

        fallback_reply = (response.text if response else "") or (
            "I had trouble completing that request. Let me hand you over to a human coordinator."
        )
        self.messages.append({"role": "assistant", "content": fallback_reply})
        return AgentTurnResult(
            reply=fallback_reply,
            tool_calls=recorded_tools,
            latency_ms=total_latency_ms,
        )

    def _run_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "create_ticket":
            return execute_create_ticket(
                db_path=self.db_path,
                args=arguments,
                run_id=self.run_id,
            )
        return {"status": "error", "error": f"Unknown tool '{name}'"}
