"""Application settings loaded strictly from environment variables."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    """Supported runtime environment modes."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


def _discover_env_files() -> tuple[str, ...]:
    """Return candidate .env paths from CWD and ancestor project roots."""
    candidates: list[Path] = [Path(".env")]
    # Why: apps/api commands run with CWD=apps/api while .env lives at repo root.
    for parent in Path(__file__).resolve().parents[:6]:
        candidate = parent / ".env"
        if candidate not in candidates:
            candidates.append(candidate)
    return tuple(str(path) for path in candidates if path.is_file())


class Settings(BaseSettings):
    """Validated runtime settings for uap-api."""

    model_config = SettingsConfigDict(
        env_file=_discover_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "uap-api"
    app_version: str = "0.1.0"
    env: Environment = Environment.DEVELOPMENT
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    database_url: SecretStr
    redis_url: SecretStr

    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0.0, le=120.0)
    db_connect_timeout_seconds: float = Field(default=5.0, gt=0.0, le=60.0)
    db_command_timeout_seconds: float = Field(default=10.0, gt=0.0, le=120.0)

    redis_socket_connect_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)
    redis_socket_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)
    readyz_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)

    @model_validator(mode="after")
    def _validate_cors_origins(self) -> Settings:
        """Enforce strict allowlist CORS origins and fail closed in production."""
        cleaned = [origin.strip().rstrip("/") for origin in self.cors_origins if origin.strip()]
        if any(origin == "*" for origin in cleaned):
            raise ValueError("CORS wildcard '*' is forbidden; specify explicit allowed origins.")
        for origin in cleaned:
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"CORS origin must start with http:// or https://: {origin}")
        if self.env == Environment.PRODUCTION and not cleaned:
            raise ValueError("CORS_ORIGINS must not be empty in production.")
        self.cors_origins = cleaned
        return self
