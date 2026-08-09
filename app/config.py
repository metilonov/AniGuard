from functools import lru_cache
import os
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    bot_token: str = Field(alias="BOT_TOKEN")
    webapp_url: str = Field(default="https://aniguard.bothost.tech/panel", alias="WEBAPP_URL")
    admin_url: str = Field(default="https://aniguard.bothost.tech/admin", alias="ADMIN_URL")
    data_dir: Path = Field(default=Path("/app/data"), alias="DATA_DIR")
    database_url: str = Field(
        default="sqlite+aiosqlite:////app/data/aniguard.db",
        alias="DATABASE_URL",
    )
    admin_ids: Annotated[set[int], NoDecode] = Field(default_factory=set, alias="ADMIN_IDS")
    recovery_chat_ids: Annotated[set[int], NoDecode] = Field(default_factory=set, alias="RECOVERY_CHAT_IDS")
    dev_mode: bool = Field(default=False, alias="DEV_MODE")
    dev_access_token: str = Field(default="", alias="DEV_ACCESS_TOKEN")
    init_data_max_age: int = Field(default=3600, alias="INIT_DATA_MAX_AGE")
    admin_auth_max_age: int = Field(default=900, alias="ADMIN_AUTH_MAX_AGE")
    payment_payload_max_age: int = Field(default=172800, alias="PAYMENT_PAYLOAD_MAX_AGE")
    max_request_body_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_REQUEST_BODY_BYTES")
    host: str = Field(default="0.0.0.0", alias="HOST")  # nosec B104 - веб-сервер обязан слушать интерфейс контейнера
    port: int = Field(default=3000, alias="PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Open-source intelligence / moderation integrations
    intelligence_enabled: bool = Field(default=True, alias="INTELLIGENCE_ENABLED")
    intelligence_heavy_enabled: bool = Field(default=False, alias="INTELLIGENCE_HEAVY_ENABLED")
    intelligence_ocr_enabled: bool = Field(default=True, alias="INTELLIGENCE_OCR_ENABLED")
    intelligence_fuzzy_threshold: float = Field(default=88.0, alias="INTELLIGENCE_FUZZY_THRESHOLD")
    intelligence_toxicity_threshold: float = Field(default=0.88, alias="INTELLIGENCE_TOXICITY_THRESHOLD")
    intelligence_semantic_spam_threshold: float = Field(default=0.78, alias="INTELLIGENCE_SEMANTIC_SPAM_THRESHOLD")
    intelligence_block_threshold: float = Field(default=0.90, alias="INTELLIGENCE_BLOCK_THRESHOLD")
    sentence_transformer_model: str = Field(default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", alias="SENTENCE_TRANSFORMER_MODEL")
    fasttext_model_path: str = Field(default="", alias="FASTTEXT_MODEL_PATH")
    redis_url: str = Field(default="", alias="REDIS_URL")
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")
    sentry_environment: str = Field(default="production", alias="SENTRY_ENVIRONMENT")
    sentry_traces_sample_rate: float = Field(default=0.05, alias="SENTRY_TRACES_SAMPLE_RATE")

    # AniGuard V5.5 moderation/runtime tuning
    moderation_v2_enabled: bool = Field(default=True, alias="MODERATION_V2_ENABLED")
    moderation_worker_count: int = Field(default=1, alias="MODERATION_WORKER_COUNT")
    moderation_worker_queue_size: int = Field(default=32, alias="MODERATION_WORKER_QUEUE_SIZE")
    moderation_worker_timeout_seconds: float = Field(default=25.0, alias="MODERATION_WORKER_TIMEOUT_SECONDS")
    risk_warn_threshold: float = Field(default=35.0, alias="RISK_WARN_THRESHOLD")
    risk_delete_threshold: float = Field(default=55.0, alias="RISK_DELETE_THRESHOLD")
    risk_mute_threshold: float = Field(default=75.0, alias="RISK_MUTE_THRESHOLD")
    risk_quarantine_threshold: float = Field(default=90.0, alias="RISK_QUARANTINE_THRESHOLD")
    risk_mute_seconds: int = Field(default=1800, alias="RISK_MUTE_SECONDS")
    risk_quarantine_seconds: int = Field(default=3600, alias="RISK_QUARANTINE_SECONDS")
    anti_raid_v2_enabled: bool = Field(default=True, alias="ANTI_RAID_V2_ENABLED")
    anti_raid_v2_lock_threshold: float = Field(default=75.0, alias="ANTI_RAID_V2_LOCK_THRESHOLD")
    anti_raid_v2_lock_seconds: int = Field(default=300, alias="ANTI_RAID_V2_LOCK_SECONDS")
    alembic_auto_migrate: bool = Field(default=True, alias="ALEMBIC_AUTO_MIGRATE")

    # AniGuard 6.0 — Модерация 4.0
    russian_ui_strict: bool = Field(default=True, alias="RUSSIAN_UI_STRICT")
    moderation_v4_enabled: bool = Field(default=True, alias="MODERATION_V4_ENABLED")
    moderation_shadow_mode: bool = Field(default=False, alias="MODERATION_SHADOW_MODE")
    moderation_protection_level: str = Field(default="обычный", alias="MODERATION_PROTECTION_LEVEL")
    moderation_newcomer_hours: int = Field(default=24, alias="MODERATION_NEWCOMER_HOURS")
    anti_raid_v4_enabled: bool = Field(default=True, alias="ANTI_RAID_V4_ENABLED")
    anti_raid_v4_lock_seconds: int = Field(default=300, alias="ANTI_RAID_V4_LOCK_SECONDS")

    # BotHost limits. Runtime usage is collected from this container's cgroup
    # and served to the browser through AniGuard's own domain/API.
    bothost_ram_limit_mb: int = Field(default=2048, alias="BOTHOST_RAM_LIMIT_MB")
    bothost_cpu_limit: float = Field(default=4.0, alias="BOTHOST_CPU_LIMIT")
    bothost_disk_limit_gb: float = Field(default=15.0, alias="BOTHOST_DISK_LIMIT_GB")
    bothost_project_dir: Path = Field(default=Path("/app"), alias="BOTHOST_PROJECT_DIR")
    bothost_disk_scan_interval_seconds: float = Field(default=60.0, alias="BOTHOST_DISK_SCAN_INTERVAL_SECONDS")
    resource_poll_interval_seconds: float = Field(default=1.0, alias="RESOURCE_POLL_INTERVAL_SECONDS")
    resource_persist_interval_seconds: int = Field(default=10, alias="RESOURCE_PERSIST_INTERVAL_SECONDS")
    resource_history_days: int = Field(default=7, alias="RESOURCE_HISTORY_DAYS")

    # Currency conversion for the owner dashboard. USD/BYN is refreshed from
    # the National Bank of Belarus; the Star-to-USD coefficient stays
    # configurable because Telegram settlement values can change.
    telegram_star_usd_rate: float = Field(default=0.013, alias="TELEGRAM_STAR_USD_RATE")
    nbrb_usd_rate_url: str = Field(
        default="https://api.nbrb.by/exrates/rates/431",
        alias="NBRB_USD_RATE_URL",
    )
    usd_byn_fallback: float = Field(default=3.3, alias="USD_BYN_FALLBACK")
    fx_refresh_seconds: int = Field(default=3600, alias="FX_REFRESH_SECONDS")

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def persistent_sqlite_path(cls, value):
        """Keep SQLite in Bothost's persistent /app/data directory.

        Older AniGuard releases used ./aniguard.db in the application root.
        Bothost rebuilds that directory on every deploy, so transparently map
        the old default to the persistent data directory. Explicit external
        PostgreSQL/MySQL URLs and custom absolute SQLite paths are untouched.
        """
        raw = str(value or "").strip()
        legacy_values = {
            "",
            "sqlite+aiosqlite:///./aniguard.db",
            f"sqlite+aiosqlite:///{BASE_DIR / 'aniguard.db'}",
        }
        if raw in legacy_values:
            data_dir = Path(os.getenv("DATA_DIR", "/app/data"))
            return f"sqlite+aiosqlite:///{data_dir / 'aniguard.db'}"
        return raw

    @field_validator("admin_ids", "recovery_chat_ids", mode="before")
    @classmethod
    def parse_admin_ids(cls, value):
        if value in (None, ""):
            return set()
        if isinstance(value, int):
            return {value}
        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned.startswith("[") and cleaned.endswith("]"):
                cleaned = cleaned[1:-1]
            return {int(item.strip()) for item in cleaned.split(",") if item.strip()}
        if isinstance(value, (list, tuple, set)):
            return {int(item) for item in value}
        raise ValueError("Значение должно содержать один или несколько числовых Telegram ID")

    @field_validator("bothost_disk_scan_interval_seconds")
    @classmethod
    def minimum_disk_scan_interval(cls, value: float) -> float:
        return max(10.0, float(value))

    @field_validator("resource_poll_interval_seconds")
    @classmethod
    def minimum_resource_interval(cls, value: float) -> float:
        # One second is the highest supported refresh rate for this project.
        return max(1.0, float(value))

    @field_validator("fx_refresh_seconds")
    @classmethod
    def minimum_fx_refresh(cls, value: int) -> int:
        return max(300, int(value))

    @field_validator("resource_persist_interval_seconds")
    @classmethod
    def minimum_persist_interval(cls, value: int) -> int:
        return max(5, int(value))

    @field_validator("webapp_url", "admin_url")
    @classmethod
    def strip_public_url(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_security_settings(self):
        if self.dev_mode and len(self.dev_access_token) < 24:
            raise ValueError("При DEV_MODE=true задайте DEV_ACCESS_TOKEN длиной не менее 24 символов")
        if not self.dev_mode:
            for label, value in (("WEBAPP_URL", self.webapp_url), ("ADMIN_URL", self.admin_url)):
                if not str(value).casefold().startswith("https://"):
                    raise ValueError(f"{label} в production должен использовать HTTPS")

        self.init_data_max_age = max(60, min(int(self.init_data_max_age), 7200))
        self.admin_auth_max_age = max(60, min(int(self.admin_auth_max_age), 1800))
        self.payment_payload_max_age = max(300, min(int(self.payment_payload_max_age), 7 * 86400))
        self.max_request_body_bytes = max(64 * 1024, min(int(self.max_request_body_bytes), 25 * 1024 * 1024))
        return self


@lru_cache

def get_settings() -> Settings:
    return Settings()
