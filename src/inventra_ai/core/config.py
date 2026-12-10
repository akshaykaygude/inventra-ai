"""Validated application settings loaded from the environment."""

from base64 import b64decode, urlsafe_b64encode
from binascii import Error
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    """Configure Inventra AI with INVENTRA_ environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="INVENTRA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "Inventra AI"
    app_version: str = "0.1.0"
    environment: Literal["development", "testing", "production"] = "development"
    business_timezone: str = "Asia/Kolkata"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1)
    database_max_overflow: int = Field(default=5, ge=0)
    database_pool_timeout: float = Field(default=5, gt=0, le=60)
    database_connect_timeout: int = Field(default=3, ge=2, le=60)
    jwt_secret_key: SecretStr | None = None
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    jwt_issuer: str = Field(default="inventra-ai", min_length=1, max_length=255)
    jwt_audience: str = Field(default="inventra-ai-admin", min_length=1, max_length=255)

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr | None) -> SecretStr | None:
        """Validate an unpadded base64url-encoded signing key."""
        if value is not None:
            decode_signing_key(value)
        return value

    @field_validator("business_timezone")
    @classmethod
    def validate_business_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Use an IANA business timezone") from None
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        """Accept an explicit PostgreSQL target using the psycopg driver."""
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Invalid PostgreSQL database URL") from None
        if url.drivername != "postgresql+psycopg" or not url.host or not url.database:
            raise ValueError("Use postgresql+psycopg with a host and database name")
        if url.port is not None and not 1 <= url.port <= 65535:
            raise ValueError("Invalid PostgreSQL port")
        ssl_modes = {
            "disable",
            "allow",
            "prefer",
            "require",
            "verify-ca",
            "verify-full",
        }
        ssl_mode = url.query.get("sslmode", "prefer")
        if set(url.query) - {"sslmode"} or ssl_mode not in ssl_modes:
            raise ValueError("Only a valid sslmode query parameter is supported")
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_v1_prefix(cls, value: str) -> str:
        """Require a route prefix with a leading slash and no trailing slash."""
        if not value.startswith("/") or value.endswith("/"):
            raise ValueError("API prefix must start with '/' and not end with '/'")
        return value


def decode_signing_key(secret: SecretStr) -> bytes:
    """Decode a key generated from at least 32 cryptographically random bytes."""
    encoded = secret.get_secret_value()
    message = "JWT signing key must be unpadded base64url from 32 or more random bytes"
    try:
        key = b64decode(
            encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True
        )
    except (Error, ValueError):
        raise ValueError(message) from None
    canonical = urlsafe_b64encode(key).decode("ascii").rstrip("=")
    if canonical != encoded or len(key) < 32 or len(set(key)) < 16:
        raise ValueError(message)
    return key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache application settings for this process."""
    return Settings()
