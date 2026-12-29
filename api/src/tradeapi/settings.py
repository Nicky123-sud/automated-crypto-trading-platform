"""Typed settings, read from the environment only (no ``.env`` file is ever loaded).

A missing or invalid required setting stops the process at start. The error names the setting and
never echoes its value, because values such as ``DATABASE_URL`` carry credentials.
"""

from __future__ import annotations

import base64
import binascii
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from tradeapi.auth.sessions import SessionLimits
from tradeapi.client_ip import Network, parse_networks

ENV_PREFIX = "API_"
DATABASE_SCHEMES = ("postgresql+psycopg://",)
REDIS_SCHEMES = ("redis://", "rediss://")
EXIT_BAD_SETTINGS = 2
TOTP_KEK_BYTES = 32  # AES-256
MIN_HMAC_KEY_BYTES = 32
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})


@dataclass(frozen=True)
class WebAuthnConfig:
    """The relying party for WebAuthn (S2-05). Origins and RP ID come only from settings."""

    rp_id: str
    rp_name: str
    origins: tuple[str, ...]


def _check_rp_id(value: str | None, env: str) -> str | None:
    if value is None:
        return None
    if not value or value != value.strip().lower() or "/" in value or ":" in value:
        raise ValueError("must be a bare lower-case host name")
    if env == "production" and value in LOCAL_HOSTS:
        raise ValueError("must not be localhost in production")
    return value


def _check_web_origin(origin: str, env: str) -> str:
    """scheme://host[:port], https only (http only for localhost outside production)."""
    parts = urlsplit(origin)
    host = parts.hostname or ""
    if parts.path or parts.query or parts.fragment or parts.username or not host:
        raise ValueError("each origin must be scheme://host[:port] only")
    local_http = parts.scheme == "http" and host in LOCAL_HOSTS and env != "production"
    if parts.scheme != "https" and not local_http:
        raise ValueError("origins must use https (http only for localhost outside production)")
    return origin


def _check_origins(origins: tuple[str, ...], rp_id: str | None, env: str) -> tuple[str, ...]:
    """Each origin is scheme://host[:port], on the RP ID or a subdomain of it.

    ``https`` only, except ``http://localhost`` outside production. Never echoes a value.
    """
    if bool(origins) != bool(rp_id):
        raise ValueError("set WEBAUTHN_RP_ID and WEBAUTHN_ORIGINS together, or neither")
    for origin in origins:
        parts = urlsplit(origin)
        host = parts.hostname or ""
        if parts.path or parts.query or parts.fragment or parts.username or not host:
            raise ValueError("each origin must be scheme://host[:port] only")
        local_http = parts.scheme == "http" and host in LOCAL_HOSTS and env != "production"
        if parts.scheme != "https" and not local_http:
            raise ValueError("origins must use https (http only for localhost outside production)")
        if rp_id is None or not (host == rp_id or host.endswith("." + rp_id)):
            raise ValueError("each origin host must be the RP ID or a subdomain of it")
    return origins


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
    """The auth secrets (S2-03) and the personal-data KEK (TD-07); shared by the API and CLI."""

    model_config = SettingsConfigDict(
        env_file=None, case_sensitive=False, extra="ignore", frozen=True
    )

    # Unprefixed, like DATABASE_URL: the bootstrap CLI reads the same variables.
    totp_kek: SecretStr = Field(validation_alias="TOTP_KEK")
    auth_hmac_key: SecretStr = Field(validation_alias="AUTH_HMAC_KEY")
    # TD-07: wraps every user's data key; standard base64 of 32 bytes, separate from TOTP_KEK.
    pii_kek: SecretStr = Field(validation_alias="PII_KEK")

    _totp_kek = field_validator("totp_kek")(_check_totp_kek)
    _hmac_key = field_validator("auth_hmac_key")(_check_hmac_key)
    _pii_kek = field_validator("pii_kek")(_check_totp_kek)  # same format and checks

    @property
    def totp_kek_bytes(self) -> bytes:
        return decode_totp_kek(self.totp_kek)

    @property
    def pii_kek_bytes(self) -> bytes:
        return decode_totp_kek(self.pii_kek)

    @property
    def auth_hmac_key_bytes(self) -> bytes:
        return self.auth_hmac_key.get_secret_value().encode("utf-8")


class Settings(BaseSettings):
    """Every value the API reads from its environment."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=None,
        # TD-40: compose passes an unset optional value as an empty string. Empty means "not set":
        # an optional feature stays off, and an empty required secret is still a missing setting.
        env_ignore_empty=True,
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    # Unprefixed on purpose: Alembic (db/migrations/env.py) already reads DATABASE_URL.
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")
    redis_url: SecretStr = Field(validation_alias="REDIS_URL")
    totp_kek: SecretStr = Field(validation_alias="TOTP_KEK")
    auth_hmac_key: SecretStr = Field(validation_alias="AUTH_HMAC_KEY")
    # TD-07: wraps every user's data key; standard base64 of 32 bytes, separate from TOTP_KEK.
    pii_kek: SecretStr = Field(validation_alias="PII_KEK")
    # "local" is the only environment that serves the OpenAPI docs. The default is the strictest.
    env: Literal["local", "test", "production"] = "production"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    migrations_dir: Path = Path("db/migrations")
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=2.0)
    # WebAuthn relying party (S2-05). Unset: the WebAuthn and step-up routes answer 503.
    webauthn_rp_id: str | None = Field(default=None, validation_alias="WEBAUTHN_RP_ID")
    webauthn_rp_name: str = Field(
        default="Trading platform", min_length=1, max_length=64, validation_alias="WEBAUTHN_RP_NAME"
    )
    webauthn_origins: Annotated[tuple[str, ...], NoDecode] = Field(
        default=(), validate_default=True, validation_alias="WEBAUTHN_ORIGINS"
    )
    # Browser origins allowed to open the API's WebSockets (S2-07). Unset: every WebSocket is
    # refused (4403), because the Origin check is the WebSocket's CSRF protection.
    web_origins: Annotated[tuple[str, ...], NoDecode] = Field(
        default=(), validation_alias="WEB_ORIGINS"
    )
    # TD-03: proxies whose X-Forwarded-For is believed, as comma-separated IPs or CIDRs (host bits
    # zero). Empty (the default): the socket peer is the client and forwarded headers are ignored.
    # In compose this is the web container's address only (infra/compose/compose.yaml).
    trusted_proxies: Annotated[tuple[Network, ...], NoDecode] = Field(
        default=(), validation_alias="TRUSTED_PROXIES"
    )
    # TD-32 (A67): how long a sign-in lasts. The defaults are also the maximums: a deployment may
    # only shorten them. (API_SESSION_ABSOLUTE_MINUTES, API_SESSION_IDLE_MINUTES)
    session_absolute_minutes: int = Field(default=720, ge=5, le=720)
    session_idle_minutes: int = Field(default=30, ge=5, le=30)
    # The one local dry-run Freqtrade bot (S2-08): bound to at most one account. Every other
    # account's portfolio and metrics are "unavailable", never zero. Unset: all unavailable.
    freqtrade_dryrun_account_id: UUID | None = Field(
        default=None, validation_alias="FREQTRADE_DRYRUN_ACCOUNT_ID"
    )
    freqtrade_api_url: str | None = Field(default=None, validation_alias="FREQTRADE_API_URL")
    freqtrade_api_username: str = Field(default="", validation_alias="FREQTRADE_API_USERNAME")
    freqtrade_api_password: SecretStr = Field(
        default=SecretStr(""), validation_alias="FREQTRADE_API_PASSWORD"
    )

    # S2-17: the risk service's liveness URL, read by the health page. No key: it answers only "ok".
    risk_health_url: str | None = Field(default=None, validation_alias="RISK_HEALTH_URL")

    # S2-16: the declared environment and the bot's configuration it is checked against. Any text is
    # accepted here: an unknown or missing value answers "unverified", it never stops the API.
    trading_mode: str | None = Field(default=None, validation_alias="TRADING_MODE")
    engine_config: Path | None = Field(default=None, validation_alias="TRADEPLAT_ENGINE_CONFIG")
    # S4-17: the limits file the risk service enforces, to show them. Unreadable: shown as unknown.
    risk_config: Path | None = Field(default=None, validation_alias="TRADEPLAT_RISK_CONFIG")

    # S6-18: emails about a forgotten or changed password. Off unless switched on. "mailbox" writes
    # them to a file, for development and tests only: it holds working links, so production refuses
    # it. The order matters: mail_mode is checked against the two before it.
    public_origin: str | None = None  # what the links start with; never taken from a request
    mail_mailbox: Path | None = None
    mail_mode: Literal["off", "mailbox"] = Field(default="off")

    @property
    def session_limits(self) -> SessionLimits:
        return SessionLimits(
            absolute=timedelta(minutes=self.session_absolute_minutes),
            idle=timedelta(minutes=self.session_idle_minutes),
        )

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
    _pii_kek = field_validator("pii_kek")(_check_totp_kek)  # same format and checks

    @field_validator("webauthn_rp_id")
    @classmethod
    def _rp_id(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _check_rp_id(value, str(info.data.get("env", "production")))

    @field_validator("webauthn_origins", "web_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):  # comma-separated in the environment
            return tuple(o.strip() for o in value.split(",") if o.strip())
        return value

    @field_validator("webauthn_origins")
    @classmethod
    def _origins(cls, value: tuple[str, ...], info: ValidationInfo) -> tuple[str, ...]:
        env = str(info.data.get("env", "production"))
        if "webauthn_rp_id" not in info.data:  # the RP ID itself failed validation
            return value
        return _check_origins(value, info.data["webauthn_rp_id"], env)

    @field_validator("freqtrade_api_url")
    @classmethod
    def _freqtrade_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username:
            raise ValueError("must be http(s)://host[:port] without credentials")
        return value.rstrip("/")

    @field_validator("risk_health_url")
    @classmethod
    def _risk_health_url(cls, value: str | None) -> str | None:
        parts = urlsplit(value or "")
        if value is not None and (
            parts.scheme != "http" or not parts.hostname or parts.username or parts.query
        ):
            raise ValueError("must be http://host[:port]/path without credentials")
        return value

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def _trusted_proxies(cls, value: object) -> object:
        if isinstance(value, str):  # comma-separated in the environment
            return parse_networks(value.split(","))
        return value

    @field_validator("public_origin")
    @classmethod
    def _public_origin(cls, value: str | None, info: ValidationInfo) -> str | None:
        env = str(info.data.get("env", "production"))
        return None if value is None else _check_web_origin(value, env)

    @field_validator("mail_mode")
    @classmethod
    def _mail_mode(cls, value: str, info: ValidationInfo) -> str:
        if value == "off":
            return value
        if info.data.get("env") not in {"local", "test"}:
            raise ValueError("the mailbox file is refused in production")
        if info.data.get("public_origin") is None or info.data.get("mail_mailbox") is None:
            raise ValueError("needs API_PUBLIC_ORIGIN and API_MAIL_MAILBOX")
        return value

    @field_validator("web_origins")
    @classmethod
    def _web_origins(cls, value: tuple[str, ...], info: ValidationInfo) -> tuple[str, ...]:
        env = str(info.data.get("env", "production"))
        return tuple(_check_web_origin(origin, env) for origin in value)

    @property
    def webauthn(self) -> WebAuthnConfig | None:
        if self.webauthn_rp_id is None:
            return None
        return WebAuthnConfig(self.webauthn_rp_id, self.webauthn_rp_name, self.webauthn_origins)

    @property
    def docs_enabled(self) -> bool:
        return self.env == "local"

    @property
    def auth_secrets(self) -> AuthSecrets:
        return AuthSecrets.model_validate(
            {
                "TOTP_KEK": self.totp_kek,
                "AUTH_HMAC_KEY": self.auth_hmac_key,
                "PII_KEK": self.pii_kek,
            }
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
