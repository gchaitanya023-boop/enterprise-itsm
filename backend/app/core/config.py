from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Values come from environment variables or the root .env file."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    postgres_user: str = "itsm"
    postgres_password: str = ""
    postgres_db: str = "itsm"
    db_host: str = "localhost"
    db_port: int = 5433


settings = Settings()
