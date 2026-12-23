"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized runtime configuration for the Travel Cache Engine."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Travel Cache Engine"
    app_version: str = "1.0.0"

    database_url: str = "postgresql+psycopg://travel_user:travel_pass@localhost:5432/travel_db"
    test_database_url: str = (
        "postgresql+psycopg://travel_user:travel_pass@localhost:5432/travel_test_db"
    )
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30

    redis_url: str = "redis://localhost:6379/0"
    test_redis_url: str = "redis://localhost:6379/1"
    redis_connect_timeout: float = 1.0
    redis_socket_timeout: float = 1.0
    redis_max_connections: int = 50

    cache_enabled: bool = True
    cache_namespace: str = "travel"
    cache_ttl_package: int = 300
    cache_ttl_list: int = 180
    cache_ttl_destination: int = 1800
    cache_ttl_popular_destination: int = 900
    cache_ttl_featured: int = 300
    cache_ttl_dashboard: int = 60
    cache_ttl_jitter_ratio: float = 0.1
    cache_lock_ttl_seconds: int = 3
    cache_lock_wait_seconds: float = 0.5

    default_language: str = "en"
    admin_api_key: str = "change-me-in-production"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
