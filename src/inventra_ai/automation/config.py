"""Automation settings are loaded independently from backend startup."""

import re
from datetime import datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Credential(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    identity: str = Field(min_length=1, max_length=128)
    secret_digest: SecretStr
    scopes: set[str]
    permissions: set[str]
    expires_at: AwareDatetime
    revoked: bool = False

    @field_validator("secret_digest")
    @classmethod
    def validate_digest(cls, value: SecretStr):
        if not re.fullmatch(r"[0-9a-f]{64}", value.get_secret_value()):
            raise ValueError("Expected a lowercase SHA-256 digest")
        return value

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, value: set[str]):
        if not value or value - {"operational", "synthetic"}:
            raise ValueError("Expected explicit workflow source scopes")
        return value

    def active(self, now: datetime) -> bool:
        return not self.revoked and now < self.expires_at


class AutomationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="INVENTRA_AUTOMATION_",
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    enabled: bool = False
    business_timezone: str = "Asia/Kolkata"
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_concurrent_runs: int = Field(default=2, ge=1, le=16)
    max_retry_attempts: int = Field(default=3, ge=0, le=8)
    backoff_seconds: int = Field(default=10, ge=1, le=3600)
    alert_cooldown_seconds: int = Field(default=3600, ge=1)
    max_report_rows: int = Field(default=200, ge=1, le=2000)
    artifact_directory: Path = Path("artifacts/automation")
    credentials: dict[str, Credential] = Field(default_factory=dict)
    webhook_secret: SecretStr | None = None
    webhook_tolerance_seconds: int = Field(default=300, ge=1, le=900)
    max_webhook_bytes: int = Field(default=16384, ge=1024, le=65536)
    pipeline_synthetic_fixture: bool = False
    pipeline_source_url: SecretStr | None = None
    pipeline_config_path: Path | None = None
    service_admin_owners: dict[str, UUID] = Field(default_factory=dict)
    executive_agent_review: bool = False
    anomaly_agent_review: bool = False
    allow_agent_provider: bool = False
    replenishment_admin_id: UUID | None = None
    external_delivery: bool = False
    email_workflow_destinations: dict[str, str] = Field(default_factory=dict)
    notification_destinations: dict[str, str] = Field(default_factory=dict)
    smtp_host: str | None = None
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_starttls: bool = False
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_sender: str | None = None
    retention_days: int = Field(default=90, ge=1)

    @field_validator("business_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise ValueError("Expected an IANA timezone") from None
        return value
