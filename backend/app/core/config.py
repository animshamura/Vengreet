from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "sqlite:///./dev.db"
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    bcrypt_rounds: int = 12
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    login_rate_limit_per_minute: int = 20
    redis_url: str = ""  # set when running more than one API process
    cors_origins: str = "http://localhost:3000"

    # Messaging
    max_outbound_per_vendor_per_day: int = 20
    default_reply_hours: int = 24
    inbound_webhook_secret: str = ""  # empty = inbound webhook disabled
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    # Twilio SMS and voice. The public base URL must be HTTPS and exactly match
    # the URL Twilio called, because request signatures are URL-sensitive.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_sms_from: str = ""
    twilio_voice_from: str = ""
    twilio_webhook_base_url: str = ""

    max_calls_per_vendor_per_day: int = 3

    # Optional LLM for reading replies the rules can't (labels only; never takes actions)
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"

    # Monitoring
    monitor_interval_minutes: int = 0  # 0 = in-process scheduler disabled (use scripts/run_monitor.py or POST /monitoring/run)
    doc_expiry_warning_days: int = 30
    inactive_vendor_days: int = 60
    health_window_days: int = 90
    health_min_samples: int = 3  # observations needed before a behavioural component counts toward the score
    health_healthy_min: int = 80
    health_watch_min: int = 60

    @model_validator(mode="after")
    def _prod_guard(self):
        if self.environment == "production" and (
            self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32
        ):
            raise ValueError("JWT_SECRET must be set to a strong value (>=32 chars) in production")
        return self


settings = Settings()
