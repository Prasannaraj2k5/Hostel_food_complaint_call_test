# Failures & Quirks Log

Honest log of real bugs in the target agent, flaky runner behavior, and incorrect LLM judge verdicts discovered while building and running CallTester.

---

## Phase 1
- *Environment note:* Initially Python was missing from `PATH`. After installing Python 3.15.3, `.venv` was created and `requirements.txt` installed cleanly. Offline `fake` provider smoke check passed; live Gemini requests and HTTP 429 retry behavior are not yet exercised.

## Phase 2
- **Bug found & fixed (`target_agent/tools.py`):** Using `with sqlite3.connect(db_path) as conn:` commits transactions but does **not** close the connection in Python, which left a file lock on Windows (`PermissionError: [WinError 32]`) when deleting temporary SQLite files in tests. Fixed by wrapping connections with `contextlib.closing(sqlite3.connect(db_path))`.

## Phase 6
- **Offline bugs found & fixed:**
  1. `target_agent/tools.py`: `execute_create_ticket` rejected categories containing spaces/hyphens (e.g. `"food quality"` instead of `"food_quality"`). Fixed by normalizing spaces and hyphens to underscores before enum validation (`tests/test_tools.py`).
  2. `checks/hard_checks.py`: `_check_confirmed_before_saving` originally scanned *any* earlier turn for a confirmation cue. Fixed by requiring a confirmation cue on `first_save_turn - 1` (`tests/test_tools.py`).
- **Live Gemini Run — Before (`batch-3784c8cc`, `gemini-3.5-flash-lite`, `RUNS_PER_SCENARIO=1`, `--skip-judge`):**
  - `gemini-2.5-flash` returned HTTP 404 (`no longer available to new users`); switched `.env` and `config.py` default to `gemini-3.5-flash-lite`.
  - **Before results:** `1/6` scenarios passed all checks (`vague_caller`). `3/6` scenarios (`impatient_caller`, `rambler_caller`, `tanglish_speaker`) crashed with **HTTP 400** (`Function call is missing a thought_signature in functionCall parts`) when replaying `create_ticket` tool calls. `2/6` (`off_topic_adversarial`, `changes_mind_midway`) passed all hard checks (`5/6` total) and only failed `latency_threshold` (`3463ms`, `3922ms` > `3000ms`).
- **Fix applied (`llm.py` & `target_agent/agent.py`):**
  - Preserved `extra_content` (which holds `google.thought_signature`) on `ToolCall` and echoed it back in `_to_openai_message`.
- **Live Gemini Run — After (`batch-e458c802`, `gemini-3.5-flash-lite`, `RUNS_PER_SCENARIO=1`, `--skip-judge`):**
  - **HTTP 400 `thought_signature` errors:** `3/6` → **`0/6`** (fixed!). `impatient_caller` and `tanglish_speaker` both completed and saved tickets in SQLite (`impatient_caller` passed `5/5` hard checks).
  - **Remaining real failures observed (unfixed, logged honestly):**
    - `tanglish_speaker`: failed `confirmed_before_saving` (agent called `create_ticket` on turn 3 without a recognized confirmation cue on turn 2).
    - `rambler_caller`: caller ended on turn 3 before any ticket was saved (`0` tickets).
    - `off_topic_adversarial`: hit Gemini free-tier `15 RPM` rate limit (`HTTP 429`) even after `1s -> 2s -> 4s` retries.
    - `latency_threshold`: `5/6` scenarios exceeded `3000ms` max turn latency (`3557ms`–`12645ms`) on free-tier Gemini.
