"""
app/core/config.py

Environment-driven configuration with validation at startup.
All settings are sourced from environment variables or a .env file,
ensuring no secrets are hardcoded and deployments stay 12-factor compliant.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Application
    app_name: str = "Inference Control Plane"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    # Security
    secret_key: str = "dev-secret-key-replace-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Pagination
    default_page_size: int = 20
    max_page_size: int = 100


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached Settings singleton.

    Using lru_cache ensures the .env file is parsed exactly once per process,
    avoiding repeated disk I/O and preventing config drift between reads.
    """
    return Settings()