from pathlib import Path
from uuid import UUID

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            ROOT / ".env",
            ROOT / ".env.gemini",
            ROOT / ".env.resend",
            ROOT / "local.env",
        ),
        env_ignore_empty=True,
        extra="ignore",
    )
    supabase_url: str = ""
    supabase_anon_key: SecretStr = SecretStr("")
    supabase_service_role_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    api_requests_per_user_per_minute: int = Field(120, ge=1, le=300)
    gemini_requests_per_user_per_minute: int = Field(4, ge=1, le=120)
    gemini_requests_per_workspace_per_minute: int = Field(8, ge=1, le=120)
    gemini_requests_per_service_per_minute: int = Field(12, ge=1, le=120)
    resend_api_key: SecretStr = SecretStr("")
    resend_webhook_secret: SecretStr = SecretStr("")
    resend_inbound_api_key: SecretStr = SecretStr("")
    resend_reply_domain: str = ""
    resend_reply_token_secret: SecretStr = SecretStr("")
    email_from: str = ""
    test_email_recipient: str = ""
    email_test_mode: bool = True
    scheduler_enabled: bool = False
    scheduler_poll_seconds: int = Field(30, ge=5, le=3600)
    followup_cooldown_hours: int = Field(24, ge=1)
    frontend_url: str = "http://localhost:3000"
    model_path: Path = ROOT / "artifacts/models"
    ml_compatible_business_uuid: UUID | None = None
    verified_history_business_uuid: UUID | None = None

    @field_validator("frontend_url")
    @classmethod
    def origin(cls, v):
        from urllib.parse import urlsplit

        u = urlsplit(v)
        if (
            u.scheme not in ("https", "http")
            or not u.hostname
            or "*" in v
            or u.path.strip("/")
            or u.query
            or u.fragment
            or u.username
        ):
            raise ValueError("Expected one frontend origin")
        return v.rstrip("/")


settings = Settings()
