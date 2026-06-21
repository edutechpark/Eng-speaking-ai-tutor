"""Application configuration loaded from environment (.env).

Uses pydantic-settings. Keep this module free of heavy imports so it can be
imported cheaply at startup. Agent/core logic does NOT import this module
directly — values are injected — so the core stays unit-testable without env.

``validate_for_env`` is a pure function that enforces stricter requirements
when ``APP_ENV=prod``: missing API keys, default DATABASE_URL, or wildcard
CORS_ORIGINS will fail fast at startup with a clear list of problems.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Reasonable Phase 1 limits — tighter than FastAPI's defaults.
MAX_REQUEST_BYTES_DEFAULT = 2 * 1024 * 1024     # 2 MiB (cap voice uploads etc.)
RATE_LIMIT_PER_IP_DEFAULT = 120                  # /min for /api/*
RATE_LIMIT_WINDOW_SECONDS_DEFAULT = 60.0


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Anthropic / model routing
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    model_realtime: str = Field(default="claude-haiku-4-5", alias="MODEL_REALTIME")
    model_balanced: str = Field(default="claude-sonnet-4-6", alias="MODEL_BALANCED")
    model_deep: str = Field(default="claude-opus-4-7", alias="MODEL_DEEP")

    # Speech providers
    stt_provider: str = Field(default="stub", alias="STT_PROVIDER")
    tts_provider: str = Field(default="stub", alias="TTS_PROVIDER")
    pronunciation_provider: str = Field(default="stub", alias="PRONUNCIATION_PROVIDER")
    deepgram_api_key: str = Field(default="", alias="DEEPGRAM_API_KEY")
    azure_speech_key: str = Field(default="", alias="AZURE_SPEECH_KEY")
    azure_speech_region: str = Field(default="koreacentral", alias="AZURE_SPEECH_REGION")
    elevenlabs_api_key: str = Field(default="", alias="ELEVENLABS_API_KEY")

    # Data stores
    # STORAGE_BACKEND: "memory" (default, no persistence) | "sqlite" | "postgres"
    storage_backend: str = Field(default="memory", alias="STORAGE_BACKEND")
    database_url: str = Field(
        default="postgresql+asyncpg://tutor:tutor@localhost:5432/tutor",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # App
    app_env: str = Field(default="dev", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")

    # Security limits
    max_request_bytes: int = Field(
        default=MAX_REQUEST_BYTES_DEFAULT, alias="MAX_REQUEST_BYTES",
    )
    rate_limit_per_ip: int = Field(
        default=RATE_LIMIT_PER_IP_DEFAULT, alias="RATE_LIMIT_PER_IP",
    )
    rate_limit_window_seconds: float = Field(
        default=RATE_LIMIT_WINDOW_SECONDS_DEFAULT, alias="RATE_LIMIT_WINDOW_SECONDS",
    )

    # Optional CSP — leave empty to omit the header.
    content_security_policy: str = Field(default="", alias="CONTENT_SECURITY_POLICY")

    # Web Push (VAPID). Leave keys empty to disable push entirely (factory
    # returns None, daily CLI no-ops).
    vapid_public_key: str = Field(default="", alias="VAPID_PUBLIC_KEY")
    vapid_private_key: str = Field(default="", alias="VAPID_PRIVATE_KEY")
    vapid_subject: str = Field(
        default="mailto:admin@example.com", alias="VAPID_SUBJECT",
    )

    # Auth — magic-link + JWT. Empty JWT_SECRET disables auth entirely
    # (current_learner_id always returns "anon"). Set a strong secret in prod.
    jwt_secret: str = Field(default="", alias="JWT_SECRET")
    # Dev convenience: when true, /api/auth/request-magic-link returns the
    # token directly in its response so you can paste it into /verify without
    # an email provider. MUST be false in prod.
    expose_magic_link_token: bool = Field(
        default=True, alias="EXPOSE_MAGIC_LINK_TOKEN",
    )

    # Email — used to deliver magic links.
    #   EMAIL_PROVIDER: "console" (default; logs to stdout) | "smtp"
    email_provider: str = Field(default="console", alias="EMAIL_PROVIDER")
    email_from: str = Field(default="", alias="EMAIL_FROM")
    smtp_host: str = Field(default="", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_use_starttls: bool = Field(default=True, alias="SMTP_USE_STARTTLS")
    # Used to build the clickable magic-link URL the user receives via email.
    app_base_url: str = Field(default="http://localhost:5173", alias="APP_BASE_URL")
    # Magic-link TTL in minutes — surfaced to the email template so the body
    # tells the user how long they have. Stored in seconds in the service.
    magic_link_ttl_minutes: int = Field(default=15, alias="MAGIC_LINK_TTL_MINUTES")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def validate_for_env(settings: Settings) -> List[str]:
    """Return a list of validation problems. Empty list means OK.

    Pure function — testable without mutating env. ``main`` calls this at
    startup and raises if non-empty so production fails loudly on misconfig.
    """
    problems: List[str] = []
    if settings.app_env != "prod":
        return problems          # dev/test allowed to run with stub defaults

    if not settings.anthropic_api_key:
        problems.append("ANTHROPIC_API_KEY is required when APP_ENV=prod")

    # The defaults are local-only — prod must explicitly set these.
    if "localhost" in settings.database_url:
        problems.append(
            "DATABASE_URL must not point at localhost in prod (set the real host)"
        )
    if "localhost" in settings.redis_url:
        problems.append("REDIS_URL must not point at localhost in prod")

    if not settings.cors_origin_list:
        problems.append("CORS_ORIGINS must be set in prod (no empty allow-list)")
    if "*" in settings.cors_origin_list:
        problems.append("CORS_ORIGINS must not contain '*' in prod (use explicit origins)")

    # If a paid voice provider is selected, the key must be present (otherwise
    # the factory silently falls back to stub — fine in dev, not in prod).
    if settings.stt_provider == "deepgram" and not settings.deepgram_api_key:
        problems.append("STT_PROVIDER=deepgram needs DEEPGRAM_API_KEY in prod")
    if settings.tts_provider == "elevenlabs" and not settings.elevenlabs_api_key:
        problems.append("TTS_PROVIDER=elevenlabs needs ELEVENLABS_API_KEY in prod")
    if settings.pronunciation_provider == "azure" and not settings.azure_speech_key:
        problems.append("PRONUNCIATION_PROVIDER=azure needs AZURE_SPEECH_KEY in prod")

    # Auth safety in prod.
    if not settings.jwt_secret:
        problems.append("JWT_SECRET is required when APP_ENV=prod")
    if settings.expose_magic_link_token:
        problems.append(
            "EXPOSE_MAGIC_LINK_TOKEN must be false in prod "
            "(use a real email provider to deliver the token)"
        )

    # Email delivery in prod.
    if settings.email_provider == "console":
        problems.append(
            "EMAIL_PROVIDER=console must NOT be used in prod "
            "(magic links would only be logged, never delivered)"
        )
    if settings.email_provider == "smtp" and (not settings.smtp_host or
                                              not settings.email_from):
        problems.append("EMAIL_PROVIDER=smtp needs SMTP_HOST + EMAIL_FROM in prod")

    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
