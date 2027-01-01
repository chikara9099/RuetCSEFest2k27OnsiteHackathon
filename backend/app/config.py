"""Every setting comes from the environment. Nothing else reads environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    city_url: str = "http://127.0.0.1:12027"
    city_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    brain: Literal["fake", "real"] = "fake"
    learning: bool = True  # learn from officers' corrections: the points, and lessons for the AI judge
    learning_limits: bool = True  # one point at most, and an officer counts once for each kind of case
    database_url: str = "postgresql+asyncpg://golden:change-me@127.0.0.1:5435/golden"
    commit_sha: str = "dev"
    admin_email: str = ""  # the portal's first admin, made by app.portal.setup
    admin_password: SecretStr = SecretStr("")


@lru_cache
def get_settings() -> Settings:
    return Settings()
