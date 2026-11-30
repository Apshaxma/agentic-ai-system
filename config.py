"""Environment configuration for the local engine."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from task import RetryPolicy


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ENGINE_", env_file=".env", extra="ignore")

    provider: Literal["mock", "ollama", "compatible"] = "mock"
    endpoint: str = ""
    model: str = ""
    api_key: SecretStr | None = None
    data_dir: Path = Path(".engine")
    concurrency: int = Field(default=4, ge=1, le=32)
    per_run_concurrency: int = Field(default=4, ge=1, le=32)
    max_event_streams: int = Field(default=32, ge=1, le=128)
    max_live_runs: int = Field(default=16, ge=1, le=64)
    max_attempts: int = Field(default=3, ge=1, le=8)
    task_timeout: float = Field(default=60, gt=0, le=300)
    retry_base_delay: float = Field(default=0.25, ge=0, le=60)
    retry_max_delay: float = Field(default=5, ge=0, le=120)
    mock_delay: float = Field(default=0.15, ge=0, le=5)

    def policy(self) -> RetryPolicy:
        return RetryPolicy(
            attempts=self.max_attempts,
            timeout=self.task_timeout,
            base_delay=self.retry_base_delay,
            max_delay=self.retry_max_delay,
        )
