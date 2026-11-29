"""Application settings, read from environment variables / .env (prefix KAIZEN_)."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KAIZEN_", env_file=".env", extra="ignore")

    env: Literal["dev", "prod", "test"] = "prod"
    secret_key: SecretStr = Field(min_length=32)
    database_url: str = "sqlite:///./data/kaizen.db"
    tz: str = "UTC"

    host: str = "127.0.0.1"
    port: int = 8000
    # Host header allow-list (protects against DNS rebinding). Wildcards like *.ts.net allowed.
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1", "*.ts.net"]

    cookie_secure: bool = True
    session_idle_days: int = Field(default=30, ge=1, le=365)
    session_absolute_days: int = Field(default=90, ge=1, le=730)

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, v: object) -> object:
        if isinstance(v, str):
            return [h.strip() for h in v.split(",") if h.strip()]
        return v

    @field_validator("tz")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo

        ZoneInfo(v)  # raises if unknown
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
