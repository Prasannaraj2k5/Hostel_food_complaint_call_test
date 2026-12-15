"""Interactive CLI text chat for testing the hostel-mess target agent."""

import uuid

from config import Settings
from llm import LLMClient, LLMError
from target_agent.agent import HostelMessAgent
from target_agent.tools import list_tickets


def main() -> None:
    settings = Settings.from_env()
    session_id = f"cli-{uuid.uuid4().hex[:8]}"
    agent = HostelMessAgent(
        llm_client=LLMClient(settings),
        db_path=settings.db_path,
        run_id=session_id,
    )

    print("=== CallTester: Hostel-Mess Target Agent (CLI) ===")
    print(f"Provider: {settings.llm_provider} | Model: {settings.llm_model} | DB: {settings.db_path}")
    print("Commands: /tickets (view saved tickets), /reset (new call), quit (exit)\n")

    while True:
        try:
            user_input = input("Caller> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEnding call.")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit"):
            print("Ending call.")
            break
        if user_input == "/reset":
            session_id = f"cli-{uuid.uuid4().hex[:8]}"
            agent.reset(run_id=session_id)
            print(f"[system] Started fresh call session ({session_id}).\n")
            continue
        if user_input == "/tickets":
            tickets = list_tickets(settings.db_path)
            if not tickets:
                print("[tickets] No tickets saved yet.\n")
            else:
                for t in tickets:
                    print(
                        f"  #{t['id']} [{t['severity']}] {t['meal']} ({t['day']}) "
                        f"{t['category']}: {t['details']} [run={t['run_id']}]"
                    )
                print()
            continue

        try:
            turn = agent.step(user_input)
        except LLMError as exc:
            print(f"[error] {exc}\n")
            continue

        for tc in turn.tool_calls:
            print(f"[tool] {tc['name']}({tc['arguments']}) -> {tc['result']}")
        print(f"Agent> {turn.reply}  [{turn.latency_ms} ms]\n")


if __name__ == "__main__":
    main()
