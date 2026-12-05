"""Typed settings, read from the environment only (no ``.env`` file is ever loaded).

A missing or invalid required setting stops the process at start. The error names the setting and
never echoes its value, because values such as ``DATABASE_URL`` carry credentials.
"""

from __future__ import annotations

import base64
import binascii
import sys
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "API_"
DATABASE_SCHEMES = ("postgresql+psycopg://",)
REDIS_SCHEMES = ("redis://", "rediss://")
EXIT_BAD_SETTINGS = 2
TOTP_KEK_BYTES = 32  # AES-256
MIN_HMAC_KEY_BYTES = 32


def decode_totp_kek(value: SecretStr) -> bytes:
    """The TOTP key-encryption key: standard base64 of exactly 32 bytes. Never echoes the value."""
    try:
        raw = base64.b64decode(value.get_secret_value(), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("must be standard base64") from None
    if len(raw) != TOTP_KEK_BYTES:
        raise ValueError(f"must decode to exactly {TOTP_KEK_BYTES} bytes")
    return raw


def _check_totp_kek(value: SecretStr) -> SecretStr:
    decode_totp_kek(value)
    return value


def _check_hmac_key(value: SecretStr) -> SecretStr:
    if len(value.get_secret_value().encode("utf-8")) < MIN_HMAC_KEY_BYTES:
        raise ValueError(f"must be at least {MIN_HMAC_KEY_BYTES} bytes")
    return value


class AuthSecrets(BaseSettings):
    """The two auth secrets (S2-03). Shared by the API and the bootstrap CLI."""

    model_config = SettingsConfigDict(
        env_file=None, case_sensitive=False, extra="ignore", frozen=True
    )

    # Unprefixed, like DATABASE_URL: the bootstrap CLI reads the same variables.
    totp_kek: SecretStr = Field(validation_alias="TOTP_KEK")
    auth_hmac_key: SecretStr = Field(validation_alias="AUTH_HMAC_KEY")

    _totp_kek = field_validator("totp_kek")(_check_totp_kek)
    _hmac_key = field_validator("auth_hmac_key")(_check_hmac_key)

    @property
    def totp_kek_bytes(self) -> bytes:
        return decode_totp_kek(self.totp_kek)

    @property
    def auth_hmac_key_bytes(self) -> bytes:
        return self.auth_hmac_key.get_secret_value().encode("utf-8")


class Settings(BaseSettings):
    """Every value the API reads from its environment."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=None,
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    # Unprefixed on purpose: Alembic (db/migrations/env.py) already reads DATABASE_URL.
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")
    redis_url: SecretStr = Field(validation_alias="REDIS_URL")
    totp_kek: SecretStr = Field(validation_alias="TOTP_KEK")
    auth_hmac_key: SecretStr = Field(validation_alias="AUTH_HMAC_KEY")
    # "local" is the only environment that serves the OpenAPI docs. The default is the strictest.
    env: Literal["local", "test", "production"] = "production"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    migrations_dir: Path = Path("db/migrations")
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=2.0)

    @field_validator("database_url")
    @classmethod
    def _database_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(DATABASE_SCHEMES):
            raise ValueError("must use the postgresql+psycopg:// scheme")  # never the value
        return value

    @field_validator("redis_url")
    @classmethod
    def _redis_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(REDIS_SCHEMES):
            raise ValueError("must use the redis:// or rediss:// scheme")
        return value

    _totp_kek = field_validator("totp_kek")(_check_totp_kek)
    _hmac_key = field_validator("auth_hmac_key")(_check_hmac_key)

    @property
    def docs_enabled(self) -> bool:
        return self.env == "local"

    @property
    def auth_secrets(self) -> AuthSecrets:
        return AuthSecrets.model_validate(
            {"TOTP_KEK": self.totp_kek, "AUTH_HMAC_KEY": self.auth_hmac_key}
        )


def env_name(loc: str) -> str:
    """The environment variable name for a validation error location (alias or field name)."""
    for name, info in Settings.model_fields.items():
        alias = info.validation_alias if isinstance(info.validation_alias, str) else None
        if loc in (name, alias):
            return alias or f"{ENV_PREFIX}{name.upper()}"
    return loc


def invalid_setting_names(error: ValidationError) -> list[str]:
    """Environment variable names that failed validation, without their values."""
    return sorted({env_name(str(err["loc"][0])) for err in error.errors() if err["loc"]})


def load_settings() -> Settings:
    """Build settings from the process environment, or exit the process.

    On failure, writes one line naming the bad settings to stderr and exits with status 2.
    """
    try:
        return Settings()  # type: ignore[call-arg]  # required values come from the environment
    except ValidationError as error:
        names = ", ".join(invalid_setting_names(error))
        print(f"tradeapi: missing or invalid setting(s): {names}", file=sys.stderr)  # noqa: T201
        raise SystemExit(EXIT_BAD_SETTINGS) from None
