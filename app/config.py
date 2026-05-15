from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # База данных
    DATABASE_URL: str = "postgresql+asyncpg://gas_user:gas_pass@db:5432/gas_db"
    DATABASE_URL_SYNC: str = "postgresql://gas_user:gas_pass@db:5432/gas_db"

    # Redis / Celery
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"

    # Приложение
    APP_TITLE: str = "Device Statistics Service"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Кэшированное получение настроек (синглтон)."""
    return Settings()


settings = get_settings()
