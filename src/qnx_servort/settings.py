"""The only module that reads environment variables."""

from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from qnx_servort.errors import ValidationError

LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env")

    log_level: str = "INFO"
    native_bin_path: str | None = None

    @field_validator("native_bin_path", mode="before")
    @classmethod
    def empty_bin_path_is_unset(cls, value: Any) -> Any:
        # `.env.example` ships `APP_NATIVE_BIN_PATH=`; empty must mean
        # "discover the binary", not a literal empty path that errors.
        if isinstance(value, str) and not value.strip():
            return None
        return value


def load_settings() -> Settings:
    """Load settings from the environment; an unknown log level is a `ValidationError`."""
    settings = Settings()
    level = settings.log_level.strip().upper()
    if level not in LOG_LEVELS:
        raise ValidationError(
            f"APP_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}; got {settings.log_level!r}"
        )
    return settings.model_copy(update={"log_level": level})
