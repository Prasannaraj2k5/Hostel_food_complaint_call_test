# CallTester

Automated testing harness for voice agents. It simulates difficult caller personas against a target voice agent, logs full transcripts, tool calls, and turn latencies to SQLite, runs deterministic hard checks + LLM judge soft checks, and renders a report page.

## Scope & Safety
- Only tests the local target agent inside this repository (`target_agent/`).
- Text-first loop before any optional audio mode.
- No fake metrics: all report numbers come from real runs stored in SQLite.

## Project Structure
```text
Voice_agent_checker/
├── config.py          # Env-var configuration (LLM_PROVIDER, LLM_API_KEY, LLM_MODEL, etc.)
├── llm.py             # Single provider-agnostic LLM wrapper (OpenAI, Gemini, Anthropic, fake)
├── target_agent/      # Hostel-mess complaint agent (Tamil/English/Tanglish) + create_ticket tool
├── scenarios/         # Difficult caller persona definitions (YAML/JSON)
├── runner/            # Multi-turn conversation runner storing transcripts & latencies in SQLite
├── checks/            # Hard tool/DB checks, LLM judge rubric checks, and latency checks
├── report/            # FastAPI app + simple HTML/JS report page
├── tests/             # pytest tests using a fake LLM (no API keys required)
├── PROJECT_GUIDE.md   # Plain-English guide to every file and design decision
├── FAILURES.md        # Honest log of real bugs, flaky runs, and wrong judge verdicts
└── AI_USAGE.md        # Log of AI-generated code and human edits/rejections
```

## Setup (Python 3.11+)
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit .env with your LLM_PROVIDER, LLM_API_KEY, and LLM_MODEL
```

## Quick Smoke Check (Phase 1)
Verify configuration and the LLM wrapper (using `LLM_PROVIDER=fake` for offline wiring check):
```bash
python -c "from config import Settings; from llm import LLMClient; s = Settings.from_env(); print(s)"
```

## Chat with the Target Agent (Phase 2)
```powershell
.\.venv\Scripts\python.exe -m target_agent.cli
```
Inside the chat, use `/tickets` to inspect saved SQLite complaints, `/reset` to start a new call, or `quit` to exit.

## Run Scenarios & Inspect Transcripts (Phase 3)
```powershell
# Run all 6 scenarios (uses RUNS_PER_SCENARIO from .env, default 1):
.\.venv\Scripts\python.exe -m runner.run

# Run one scenario twice, or inspect the latest transcript from SQLite:
.\.venv\Scripts\python.exe -m runner.run --scenario tanglish_speaker --runs 2
.\.venv\Scripts\python.exe -m runner.run --latest
```

## Build Phases
- [x] **Phase 1:** Project structure, config, LLM module, README skeleton
- [x] **Phase 2:** Target agent + `create_ticket` tool via CLI text chat
- [x] **Phase 3:** Scenarios file + runner storing transcripts in SQLite
- [x] **Phase 4:** Hard checks + LLM judge checks + pytest suite
- [x] **Phase 5:** FastAPI report endpoint and HTML/JS page
- [x] **Phase 6:** Bug hunt & fixes logged in `FAILURES.md` (live Gemini run pending `.env` key)
- [x] **Phase 7 (Optional):** Audio mode (2 scenarios) + Dockerfile

## Evaluate & View Report (Phases 4–5)
```powershell
# Evaluate all runs in SQLite (add --skip-judge for offline hard+latency checks only):
.\.venv\Scripts\python.exe -m checks.evaluate

# Start the FastAPI report page:
.\.venv\Scripts\uvicorn.exe report.app:app --reload --port 8000
# Open http://127.0.0.1:8000

# Run offline pytest suite (no API key required):
.\.venv\Scripts\python.exe -m pytest -v
```

## Docker (Phase 7)
```powershell
docker build -t calltester .
docker run -p 8000:8000 --env-file .env calltester
```
