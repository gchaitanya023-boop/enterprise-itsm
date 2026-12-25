from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Values come from environment variables or the root .env file."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,  # never print passwords in error messages
    )

    postgres_user: str = "itsm"
    postgres_password: str = ""
    postgres_db: str = "itsm"
    db_host: str = "localhost"
    db_port: int = 5433

    # Signs login tokens. There is no default, so the app cannot run without one.
    jwt_secret: str = Field(min_length=32)
    login_minutes: int = 60
    # Days on the dashboard start at midnight in this time zone.
    timezone: str = "Asia/Kolkata"
    cookie_secure: bool = False  # set to true once the site uses HTTPS


settings = Settings()
