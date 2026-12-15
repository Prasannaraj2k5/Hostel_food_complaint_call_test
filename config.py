"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


# Default chat/completions endpoints for built-in providers.
PROVIDER_URLS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
}

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-3.5-flash-lite",
    "anthropic": "claude-3-5-sonnet-20241022",
    "openai_compatible": "gpt-4o-mini",
    "fake": "fake-model",
}


@dataclass(frozen=True)
class Settings:
    """Typed settings for CallTester, read from environment variables."""

    llm_provider: str
    llm_api_key: str
    llm_model: str
    llm_base_url: str
    db_path: Path
    runs_per_scenario: int
    max_turns: int
    max_latency_ms: int

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env") -> "Settings":
        """Load .env if present and return Settings from process env vars."""
        if env_file:
            load_dotenv(dotenv_path=env_file, override=False)

        provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        api_key = os.getenv("LLM_API_KEY", "").strip()
        model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS.get(provider, "")
        base_url = os.getenv("LLM_BASE_URL", "").strip()
        default_db = "/tmp/calltester.db" if os.getenv("VERCEL") else "calltester.db"
        db_path = Path(os.getenv("CALLTESTER_DB_PATH", default_db))

        return cls(
            llm_provider=provider,
            llm_api_key=api_key,
            llm_model=model,
            llm_base_url=base_url,
            db_path=db_path,
            runs_per_scenario=int(os.getenv("RUNS_PER_SCENARIO", "1")),
            max_turns=int(os.getenv("CALLTESTER_MAX_TURNS", "12")),
            max_latency_ms=int(os.getenv("CALLTESTER_MAX_LATENCY_MS", "3000")),
        )
