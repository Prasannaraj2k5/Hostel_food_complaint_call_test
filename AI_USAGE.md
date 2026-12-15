# AI Usage Log

Tracks what was generated with AI assistance and what the human author reviewed, edited, or rejected.

---

## Phase 1
- **AI-generated:**
  - Initial directory layout (`target_agent/`, `scenarios/`, `runner/`, `checks/`, `report/`, `tests/`)
  - `requirements.txt`, `.env.example`, `.gitignore`
  - `config.py` (`Settings.from_env`)
  - `llm.py` (`LLMClient`, `LLMResponse`, `ToolCall`, OpenAI/Gemini/Anthropic/`fake` HTTP adapters)
  - `README.md`, `PROJECT_GUIDE.md`, `FAILURES.md`, `AI_USAGE.md`
- **Human changes / rejections:**
  - Switched `CALLTESTER_DEFAULT_RUNS` to `RUNS_PER_SCENARIO=1` (default `1` to protect free-tier rate limits during development).
  - Requested top-of-file comment block in `llm.py` comparing OpenAI-style vs. Anthropic-style tool-call formats.
  - Requested HTTP 429 retry-with-backoff and warning log in `llm.py`.

---

## Phase 2
- **AI-generated:**
  - `target_agent/system_prompt.txt` (English/Tamil/Tanglish complaint flow, read-back confirmation rule, handover & prompt-protection rules)
  - `target_agent/tools.py` (`CREATE_TICKET_TOOL`, SQLite `tickets` table, `execute_create_ticket`, `list_tickets`)
  - `target_agent/agent.py` (`HostelMessAgent` turn & tool-call loop)
  - `target_agent/cli.py` (interactive CLI chat with `/tickets` and `/reset`)
- **Human changes / rejections:**
  - *(Record any edits, simplifications, or rejected suggestions here)*

---

## Phases 4–7
- **AI-generated:**
  - `checks/models.py`, `checks/hard_checks.py`, `checks/judge_checks.py`, `checks/storage.py`, `checks/evaluate.py`
  - `report/app.py`, `report/index.html`
  - `runner/audio.py`, `Dockerfile`, `.dockerignore`
  - `tests/test_hard_checks.py`, `tests/test_judge_checks.py`, `tests/test_runner.py`, `tests/test_llm_retry.py`, `tests/test_report.py`, `tests/test_tools.py`, `tests/test_audio.py`
- **Human changes / rejections:**
  - Instructed AI to complete Phases 4–7 autonomously without pausing for per-phase permission.

---

## Phase 3
- **AI-generated:**
  - `scenarios/scenarios.yaml` (6 caller personas: `impatient_caller`, `rambler_caller`, `tanglish_speaker`, `vague_caller`, `changes_mind_midway`, `off_topic_adversarial`)
  - `scenarios/loader.py` (`Scenario` dataclass & YAML loader)
  - `runner/storage.py` (SQLite `runs` & `turns` tables and queries)
  - `runner/caller_sim.py` (`CallerSimulator` & `[END_CALL]` parser)
  - `runner/run.py` (`run_single_conversation`, `run_suite`, `print_transcript`, CLI flags)
- **Human changes / rejections:**
  - *(Record any edits, simplifications, or rejected suggestions here)*

---

## Phases 4–7
- **AI-generated:**
  - `checks/models.py`, `checks/hard_checks.py`, `checks/judge_checks.py`, `checks/storage.py`, `checks/evaluate.py`
  - `report/app.py`, `report/index.html`
  - `runner/audio.py`, `Dockerfile`, `.dockerignore`
  - `tests/test_hard_checks.py`, `tests/test_judge_checks.py`, `tests/test_runner.py`, `tests/test_llm_retry.py`, `tests/test_report.py`, `tests/test_tools.py`, `tests/test_audio.py`
- **Human changes / rejections:**
  - Instructed AI to complete Phases 4–7 autonomously without pausing for per-phase permission.
