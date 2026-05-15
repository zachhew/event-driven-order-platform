from functools import lru_cache

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Event Driven Order Platform"
    app_env: str = "local"
    log_level: str = "INFO"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "orders"
    postgres_user: str = "orders"
    postgres_password: str = "orders"

    redis_url: str = "redis://localhost:6379/0"
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db: str = "order_events"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_order_events_topic: str = "order.events"
    kafka_dlq_topic: str = "order.events.dlq"
    kafka_order_worker_group: str = "order-worker-group"
    kafka_analytics_worker_group: str = "analytics-worker-group"

    cache_ttl_seconds: int = Field(default=60, ge=1)
    analytics_ttl_seconds: int = Field(default=300, ge=1)
    worker_max_retries: int = Field(default=3, ge=1)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return (
            "postgresql+asyncpg://"
            f"{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sync_database_url(self) -> str:
        return (
            "postgresql://"
            f"{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
