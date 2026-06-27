"""
config.py — Central application configuration via pydantic-settings.
All tuneable knobs (LLM endpoint, retry policy, batching) live here.

Default backend: Ollama (http://localhost:11434/v1)
To switch to OpenAI, set OPENAI_BASE_URL and OPENAI_API_KEY in your .env.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ── LLM backend (Ollama by default) ───────────────────────────────────────
    # Ollama exposes an OpenAI-compatible API at /v1, so the same AsyncOpenAI
    # client works with zero code changes.  Just pull your model first:
    #   ollama pull llama3.1
    openai_api_key: str = "ollama"               # Ollama ignores this; client requires it
    openai_base_url: str = "http://localhost:11434/v1"
    openai_model: str = "phi3:mini"               # change to any model you have pulled

    # ── Retry policy ──────────────────────────────────────────────────────────
    max_retries: int = 3
    retry_base_delay: float = 1.0   # seconds; doubles on each attempt

    # ── Batching ──────────────────────────────────────────────────────────────
    batch_size: int = 3

    # ── Misc ──────────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    simulate_failure: bool = True   # inject a simulated timeout in Retriever


settings = Settings()
