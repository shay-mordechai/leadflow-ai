import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("Configuration")


def _is_production_env() -> bool:
    """Return True when running in production mode."""
    env_val = os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "development"
    return env_val.strip().lower() == "production"


def _resolve_local_env_files() -> list[str]:
    """
    Resolve local environment files for non-production runs.
    Prioritizes .env.test when present, falling back to .env.
    """
    if _is_production_env():
        return []

    return [filename for filename in (".env.test", ".env") if Path(filename).is_file()]


def _bootstrap_dotenv() -> None:
    """Load local environment variables into os.environ outside production."""
    if _is_production_env():
        return

    for env_path in _resolve_local_env_files():
        load_dotenv(dotenv_path=env_path, override=False)


_bootstrap_dotenv()


class Settings(BaseSettings):
    """Application runtime settings backed by Podman/systemd environment injection."""

    model_config = SettingsConfigDict(
        env_file=_resolve_local_env_files() or None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Core Configuration ---
    APP_NAME: str = "LeadFlow AI"
    APP_ENV: str = Field(
        default_factory=lambda: os.getenv("APP_ENV", os.getenv("ENVIRONMENT", "development"))
    )
    SECRET_KEY: str = "temporary_dev_key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    BASE_URL: str = "http://localhost:8000"
    ALLOWED_HOSTS: str = "*"

    # --- Database & Queues ---
    DATABASE_URL: str = Field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", "postgresql+asyncpg://leadflow:leadflow_secret@db:5432/leadflow_test"
        )
    )
    READ_ONLY_DATABASE_URL: str = Field(
        default_factory=lambda: os.getenv("READ_ONLY_DATABASE_URL", os.getenv("DATABASE_URL", ""))
    )
    REDIS_URL: str = Field(
        default_factory=lambda: os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    )
    RETENTION_TTL_HOURS: int = 2160
    TRUSTED_PROXY_IPS: list[str] = []

    # --- Infrastructure ---
    S3_BUCKET_NAME: str = ""
    ENCRYPTION_KEY: str = Field(default_factory=lambda: os.getenv("ENCRYPTION_KEY", ""))
    SENTRY_DSN: str = ""

    # --- External AI APIs ---
    OPENAI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    TAVILY_API_KEY: SecretStr | None = None
    TAVILY_TIMEOUT_SECONDS: float = 8.0
    BRAVE_SEARCH_API_KEY: str = ""

    # --- Telephony Providers ---
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_NUMBER: str = ""

    VONAGE_API_KEY: str = ""
    VONAGE_API_SECRET: str = ""
    VONAGE_APP_ID: str = ""
    VONAGE_PRIVATE_KEY_PATH: str = "/app/private.key"
    SIGNALWIRE_PROJECT_ID: str = ""
    SIGNALWIRE_AUTH_TOKEN: str = ""
    SIGNALWIRE_SPACE_URL: str = ""

    # --- Meta / WhatsApp (Separated Messaging Bot & Admin Bot Tokens) ---
    META_ACCESS_TOKEN: str = ""
    META_ADMIN_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = "my_secure_token"
    WHATSAPP_APP_SECRET: str = ""
    WHATSAPP_WELCOME_TEMPLATE: str = Field(default="lead_welcome_he")
    WHATSAPP_DIAGNOSTIC_TEMPLATE: str = Field(default="pre_call_diagnosis_he")
    WHATSAPP_VALUE_DROP_TEMPLATE: str = Field(default="post_call_value_drop_he")
    WHATSAPP_REMINDER_TEMPLATE: str = Field(default="appointment_reminder_he")
    VALUE_DROP_DELAY_SECONDS: int = Field(default=86400)
    GRAPH_API_VERSION: str = "v21.0"

    @property
    def messaging_access_token(self) -> str:
        """Return the token used by the customer-facing WhatsApp messaging bot."""
        return (self.META_ACCESS_TOKEN or "").strip()

    @property
    def admin_access_token(self) -> str:
        """
        Return META_ADMIN_ACCESS_TOKEN when configured, falling back to META_ACCESS_TOKEN.
        Used for WhatsApp Business Account and phone asset management tasks (Admin Bot).
        """
        return (self.META_ADMIN_ACCESS_TOKEN or "").strip() or (
            self.META_ACCESS_TOKEN or ""
        ).strip()

    # --- Email (SMTP) & Alerts ---
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = ""
    MAIL_FROM: str = "noreply@localhost"
    MAIL_PORT: int = 587
    MAIL_SERVER: str = "smtp-relay.brevo.com"
    ADMIN_EMAIL: str = ""
    ALERT_WEBHOOK_URL: str = ""
    ALERT_WEBHOOK_SECRET: str = ""
    DEFAULT_MONTHLY_TOKEN_QUOTA: int = 500_000

    # --- Billing (Meshulam / Grow) ---
    MESHULAM_USER_ID: str = "MOCK_USER"
    MESHULAM_API_KEY: str = "MOCK_API_KEY"
    MESHULAM_PAGE_CODE: str = "MOCK_PAGE_CODE"

    # --- AI Advanced V2 Workflow Graph ---
    ENABLE_WORKFLOW_GRAPH: bool = False


def validate_config(s: Settings) -> None:
    """Enforce fail-closed production invariants and warn on missing integrations."""
    if s.APP_ENV.strip().lower() == "production":
        for disk_env in (".env", ".env.test"):
            if Path(disk_env).is_file():
                raise ValueError(
                    f"Production configuration must not load secrets from a {disk_env} file"
                )
        if s.SECRET_KEY == "temporary_dev_key" or len(s.SECRET_KEY) < 32:
            raise ValueError(
                "Production SECRET_KEY must be externally supplied and at least 32 characters"
            )
        if not s.ENCRYPTION_KEY.strip():
            raise ValueError("Production ENCRYPTION_KEY must be set")
        if "leadflow_secret" in s.DATABASE_URL:
            raise ValueError("Production DATABASE_URL must not use default development credentials")
        if s.ALLOWED_HOSTS.strip() == "*":
            raise ValueError("Production ALLOWED_HOSTS must not be wildcard '*'")
        if not s.BASE_URL.startswith("https://"):
            raise ValueError("Production BASE_URL must enforce HTTPS")
        if s.WHATSAPP_VERIFY_TOKEN == "my_secure_token":
            raise ValueError("Production WHATSAPP_VERIFY_TOKEN must not use the default value")
        if not s.WHATSAPP_APP_SECRET:
            raise ValueError("Production WHATSAPP_APP_SECRET must be set")

    if not (s.GOOGLE_API_KEY or s.OPENAI_API_KEY):
        logger.warning("No AI engines configured (GOOGLE_API_KEY and OPENAI_API_KEY are empty).")

    if not s.WHATSAPP_APP_SECRET:
        logger.warning(
            "WHATSAPP_APP_SECRET is empty; Meta POST signature verification will reject traffic."
        )

    if not (s.messaging_access_token and s.WHATSAPP_PHONE_ID):
        logger.warning(
            "META_ACCESS_TOKEN or WHATSAPP_PHONE_ID missing; WhatsApp messaging calls will fail."
        )

    if not s.META_ADMIN_ACCESS_TOKEN:
        logger.warning(
            "META_ADMIN_ACCESS_TOKEN is not set; falling back to META_ACCESS_TOKEN for WABA/phone management."
        )


try:
    settings = Settings()
    if settings.APP_ENV.strip().lower() == "production":
        validate_config(settings)
except Exception as exc:
    logger.critical("Configuration initialization failed: %s", exc)
    raise
