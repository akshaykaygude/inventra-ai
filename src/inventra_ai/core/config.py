"""Validated application settings loaded from the environment."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configure Inventra AI with INVENTRA_ environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="INVENTRA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Inventra AI"
    app_version: str = "0.1.0"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_v1_prefix(cls, value: str) -> str:
        """Require a route prefix with a leading slash and no trailing slash."""
        if not value.startswith("/") or value.endswith("/"):
            raise ValueError("API prefix must start with '/' and not end with '/'")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache application settings for this process."""
    return Settings()
