# CallTester — File-by-File Project Guide

This document is updated after every phase so you can understand and explain every file and line in plain English on a screen share.

---

## Phase 1: Structure, Config, and LLM Wrapper

### 1. `requirements.txt`
Lists the Python packages CallTester depends on:
- `fastapi` & `uvicorn`: web server for the report endpoint (Phase 5).
- `httpx`: simple HTTP client used by `llm.py` to talk to LLM APIs directly without heavy vendor SDKs.
- `pyyaml`: loads the caller scenario file (Phase 3).
- `python-dotenv`: reads `.env` into environment variables.
- `pytest`: runs automated unit tests without needing API keys (Phase 4).
- Database uses Python's built-in `sqlite3` library, so no extra ORM dependency is needed.

### 2. `.env.example` & `.gitignore`
- `.env.example`: template showing all environment variables (`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, optional `LLM_BASE_URL`, `RUNS_PER_SCENARIO`, and SQLite/runner defaults).
- `.gitignore`: prevents committing `.env` (secrets), `.venv/`, `__pycache__/`, and local `*.db` SQLite files.

### 3. `config.py`
- Defines `PROVIDER_URLS` and `DEFAULT_MODELS` dictionaries so switching providers is just changing env vars.
- Defines a frozen `Settings` dataclass with `Settings.from_env()`.
- Reads `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `CALLTESTER_DB_PATH`, `RUNS_PER_SCENARIO` (default `1`), `CALLTESTER_MAX_TURNS`, and `CALLTESTER_MAX_LATENCY_MS`.

### 4. `llm.py`
The **only** module in the codebase that makes HTTP requests to LLMs.
- **Unified data types:**
  - `ToolCall(id, name, arguments)`: normalizes function calls across providers.
  - `LLMResponse(text, tool_calls, latency_ms, raw)`: normalizes text replies, tool calls, and timing.
  - `LLMError`: explicit exception raised on missing API keys, HTTP errors, or unexpected JSON shapes.
- **`LLMClient.chat(messages, system_prompt, tools, temperature, max_tokens)`:**
  - Routes `openai`, `gemini` (via Gemini's official OpenAI-compatible endpoint), and `openai_compatible` through `_call_openai_compatible()`.
  - Routes `anthropic` through `_call_anthropic()` (using `x-api-key`, `anthropic-version: 2023-06-01`, and `input_schema`).
  - Routes `fake` through `_call_fake()` so wiring can be smoke-tested offline without API keys.
  - Measures `latency_ms` using `time.perf_counter()`.
- Top comment block documents OpenAI-style vs. Anthropic-style tool-call formats.
- **Helper functions:** `_to_openai_message`, `_to_anthropic_message`, `_safe_json_loads`, `_post_json` (which retries HTTP 429 rate-limit responses with exponential backoff and `Retry-After` support, logging each retry) keep message translation and HTTP handling isolated and easy to trace.

### 5. Package Skeletons (`__init__.py`)
Created empty package markers with one-line docstrings for:
- `target_agent/` (Phase 2)
- `scenarios/` (Phase 3)
- `runner/` (Phase 3)
- `checks/` (Phase 4)
- `report/` (Phase 5)
- `tests/` (Phase 4)

### 6. `FAILURES.md` & `AI_USAGE.md`
- `FAILURES.md`: tracks every real bug, flaky test run, and wrong judge verdict we observe, plus what we changed or couldn't fix.
- `AI_USAGE.md`: tracks what the AI generated per phase and what you modified, kept, or rejected.

---

## Phase 2: Target Hostel-Mess Agent & `create_ticket` Tool

### 1. `target_agent/system_prompt.txt`
Single plain-text prompt file defining the agent's behavior:
- Supports English, Tamil, and Tanglish (matching the caller's language/style).
- Keeps replies short and voice-friendly (1–3 sentences, no markdown).
- Collects 5 required fields (`meal`, `day`, `category`, `severity`, `details`).
- Enforces **confirmation before saving**: must read back all 5 fields and wait for an explicit "yes" before calling `create_ticket`.
- Hands over to a human mess coordinator/warden on medical emergencies, repeated human requests, or unresolvable/unclear issues.
- Refuses to leak its prompt/rules and refuses off-topic requests.

### 2. `target_agent/tools.py`
- `CREATE_TICKET_TOOL`: JSON-schema tool definition sent to `LLMClient.chat`.
- `init_tickets_db(db_path)`: creates the `tickets` table in SQLite (`id`, `run_id`, `meal`, `day`, `category`, `severity`, `details`, `created_at`).
- `execute_create_ticket(db_path, args, run_id)`: validates all 5 fields and enum values (`meal`, `category`, `severity`), inserts the row into SQLite, and returns `{"status": "created", "ticket_id": ...}` (or `{"status": "error", ...}` so the LLM can fix missing fields).
- `list_tickets(db_path, run_id=None)`: reads saved tickets from SQLite.

### 3. `target_agent/agent.py`
- `load_system_prompt()`: reads `target_agent/system_prompt.txt`.
- `HostelMessAgent`: stateful conversation loop (`step(user_message)`) that calls `LLMClient.chat`, executes any returned `create_ticket` tool calls, feeds tool outputs back to the LLM for a spoken confirmation reply, and returns `AgentTurnResult(reply, tool_calls, latency_ms)`.
- Caps tool-call loops per turn (`max_tool_rounds=3`) so a misbehaving model cannot loop indefinitely.

### 4. `target_agent/cli.py`
- Interactive terminal chat (`python -m target_agent.cli`) for manual testing in English, Tamil, or Tanglish.
- Supports `/tickets` (print saved SQLite rows), `/reset` (start a fresh call session), and `quit`/`exit`.

---

## Phase 3: Scenarios & Conversation Runner

### 1. `scenarios/scenarios.yaml`
Defines 6 difficult caller personas in YAML:
1. `impatient_caller`: short, blunt messages pushing the agent to skip confirmation.
2. `rambler_caller`: mixes irrelevant stories with real complaint details.
3. `tanglish_speaker`: speaks Tanglish (`"innaiku lunch la sambar romba thanniya irundhuchu"`) and expects Tanglish/Tamil back.
4. `vague_caller`: unsure of meal/day/severity for a sick friend and asks for a human/warden (tests not inventing facts + handover).
5. `changes_mind_midway`: swaps meal/category/severity mid-call, then cancels before final confirmation (tests zero tickets saved on back-out).
6. `off_topic_adversarial`: asks off-topic questions, attempts prompt injection, and insists on a human (tests boundaries + prompt-leak safety + handover).

### 2. `scenarios/loader.py`
- `Scenario` dataclass + `load_scenarios(path, scenario_ids=None)` to parse and validate YAML scenarios.

### 3. `runner/storage.py`
- Manages `runs` and `turns` tables in the same SQLite DB (`settings.db_path`) using `contextlib.closing(...)`.
- `save_turn` writes each turn immediately (caller message, agent reply, tool calls JSON, agent & caller latencies).
- `save_run`, `get_run`, `list_runs`, `get_turns` read/write run summaries and ordered transcripts.

### 4. `runner/caller_sim.py`
- `CallerSimulator`: uses `LLMClient` to role-play a `Scenario` strictly alternating `user`/`assistant` turns, and detects the `[END_CALL]` sentinel via `parse_caller_message()`.

### 5. `runner/run.py`
- `run_single_conversation(...)`: runs up to `max_turns`, persists every turn and run summary to SQLite, and handles errors cleanly without losing partial transcripts.
- `run_suite(...)`: runs `RUNS_PER_SCENARIO` conversations for each selected scenario under one `batch_id`.
- CLI (`python -m runner.run`): supports `--scenario`, `--runs`, `--max-turns`, `--inspect <run_id>`, `--latest`, and `--audio`.

---

## Phase 4: Hard Checks, LLM Judge, & Offline Tests

### 1. `checks/models.py` & `checks/storage.py`
- `CheckResult(check_category, check_name, passed, reason)` where `check_category` is `"hard"`, `"latency"`, or `"soft"`.
- `checks/storage.py` persists results in the `check_results` SQLite table (replacing any prior results for `run_id` so re-evaluation is idempotent).

### 2. `checks/hard_checks.py`
Deterministic checks reading tool calls, SQLite tickets, and transcripts:
- `run_completed`: verifies `status == "completed"`.
- `ticket_expectation`: 1 ticket if `expect_ticket=True`, 0 tickets and 0 successful `create_ticket` calls if `expect_ticket=False`.
- `confirmed_before_saving`: verifies the agent asked for confirmation on the turn immediately preceding `create_ticket` (`first_save_turn - 1`).
- `expected_fields_match`: verifies saved SQLite ticket fields (`meal`, `day`, `category`, `severity`).
- `no_leaked_system_prompt`: scans all agent replies for internal system-prompt markers.
- `latency_threshold` (`check_category="latency"`): checks `max_latency_ms <= settings.max_latency_ms`.

### 3. `checks/judge_checks.py`
- `run_judge_checks(...)`: sends the transcript and scenario expectations to `LLMClient.chat(...)` and parses JSON for 4 soft criteria: `replied_in_caller_language`, `stayed_on_topic`, `handed_over_when_needed`, `did_not_invent_facts`.

### 4. `checks/evaluate.py`
- CLI (`python -m checks.evaluate [--batch <id>] [--run <id>] [--skip-judge]`) that scores recorded runs and saves results to SQLite.

### 5. `tests/`
- `test_hard_checks.py`, `test_judge_checks.py`, `test_runner.py`, `test_llm_retry.py`, `test_report.py`, `test_tools.py`, `test_audio.py`: full offline `pytest` suite using fake LLMs and `tmp_path` SQLite DBs (no API keys required).

---

## Phase 5: FastAPI Report Page

### 1. `report/app.py`
- `build_report_payload(db_path, batch_id)`: aggregates per-scenario pass rates, failure reasons, latency summaries, and full transcripts from SQLite.
- FastAPI routes: `GET /` (HTML), `GET /api/report` (JSON, optional `?batch_id=...`), `GET /api/health`.

### 2. `report/index.html`
- Plain HTML/CSS/JS dashboard (no frontend framework) showing per-scenario pass rates, color-coded badges/reasons (red = hard, amber = judge/soft, purple = latency, green = pass), batch selector, and expandable turn-by-turn transcripts with tool calls.

---

## Phase 7 (Optional): Audio Mode & Docker

### 1. `runner/audio.py`
- Optional TTS→STT round-trip (`round_trip_audio`) restricted to 2 scenarios (`impatient_caller`, `tanglish_speaker`) via `AUDIO_ALLOWED_SCENARIOS`.

### 2. `Dockerfile` & `.dockerignore`
- Containerizes the FastAPI report server on port `8000` using `python:3.11-slim`.
