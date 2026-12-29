"""Settings: required values, validation, and errors that never echo a value."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from tradeapi.settings import EXIT_BAD_SETTINGS, Settings, env_name, load_settings

from .conftest import AUTH_HMAC_KEY, DB_URL, make_settings


def test_missing_required_settings_exit_with_names_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exited:
        load_settings()
    assert exited.value.code == EXIT_BAD_SETTINGS
    err = capsys.readouterr().err
    assert "DATABASE_URL" in err
    assert "REDIS_URL" in err


def test_invalid_database_url_names_setting_but_not_value(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://someone:value-that-must-not-leak@host/db")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    with pytest.raises(SystemExit):
        load_settings()
    err = capsys.readouterr().err
    assert "DATABASE_URL" in err
    assert "value-that-must-not-leak" not in err
    assert "REDIS_URL" not in err


def test_invalid_redis_url_is_rejected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("REDIS_URL", "http://not-redis")
    with pytest.raises(SystemExit):
        load_settings()
    assert "REDIS_URL" in capsys.readouterr().err


def test_invalid_optional_setting_uses_prefixed_name(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("API_ENV", "staging-debug")
    with pytest.raises(SystemExit):
        load_settings()
    err = capsys.readouterr().err
    assert "API_ENV" in err
    assert "staging-debug" not in err


def test_defaults_are_the_strictest(settings_env: None) -> None:
    settings = load_settings()
    assert settings.env == "production"
    assert settings.docs_enabled is False
    assert settings.log_level == "INFO"
    assert settings.readiness_timeout_seconds == 2.0
    assert settings.migrations_dir == Path("db/migrations")


def test_secrets_are_hidden_in_repr(settings_env: None) -> None:
    settings = load_settings()
    assert "placeholder-pw" not in repr(settings)
    assert "placeholder-pw" not in str(settings.model_dump())
    assert settings.database_url.get_secret_value() == DB_URL


def test_environment_values_are_read(monkeypatch: pytest.MonkeyPatch, settings_env: None) -> None:
    monkeypatch.setenv("API_ENV", "local")
    monkeypatch.setenv("API_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("API_READINESS_TIMEOUT_SECONDS", "0.5")
    settings = load_settings()
    assert settings.docs_enabled is True
    assert settings.log_level == "WARNING"
    assert settings.readiness_timeout_seconds == 0.5


@pytest.mark.parametrize("timeout", ["0", "-1", "2.5"])
def test_readiness_timeout_is_bounded_to_two_seconds(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, timeout: str
) -> None:
    monkeypatch.setenv("API_READINESS_TIMEOUT_SECONDS", timeout)
    with pytest.raises(SystemExit):
        load_settings()


def test_no_dotenv_file_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".env").write_text(f"DATABASE_URL={DB_URL}\nREDIS_URL=redis://x:6379/0\n")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        load_settings()
    assert "DATABASE_URL" in capsys.readouterr().err


def test_settings_are_immutable() -> None:
    settings = make_settings()
    with pytest.raises(ValidationError):
        settings.env = "local"


def test_env_name_mapping() -> None:
    assert env_name("DATABASE_URL") == "DATABASE_URL"
    assert env_name("database_url") == "DATABASE_URL"
    assert env_name("env") == "API_ENV"
    assert env_name("unknown") == "unknown"


def test_model_fields_cover_documented_variables() -> None:
    assert set(Settings.model_fields) == {
        "database_url",
        "redis_url",
        "env",
        "log_level",
        "migrations_dir",
        "readiness_timeout_seconds",
        "totp_kek",
        "auth_hmac_key",
        "webauthn_rp_id",  # S2-05
        "webauthn_rp_name",
        "webauthn_origins",
        "web_origins",  # S2-07
        "trusted_proxies",  # TD-03
        "pii_kek",  # TD-07
        "freqtrade_dryrun_account_id",  # S2-08
        "freqtrade_api_url",
        "freqtrade_api_username",
        "freqtrade_api_password",
        "risk_health_url",  # S2-17
        "session_absolute_minutes",  # TD-32
        "session_idle_minutes",
        "trading_mode",  # S2-16
        "engine_config",
        "risk_config",  # S4-17
        "public_origin",  # S6-18
        "mail_mailbox",
        "mail_mode",
    }


# TD-40: compose passes an unset optional value as an empty string.
OPTIONAL_LOCAL = (
    "WEB_ORIGINS",
    "WEBAUTHN_RP_ID",
    "WEBAUTHN_RP_NAME",
    "WEBAUTHN_ORIGINS",
    "FREQTRADE_DRYRUN_ACCOUNT_ID",
    "FREQTRADE_API_URL",
    "API_MAIL_MODE",
    "API_MAIL_MAILBOX",
    "API_PUBLIC_ORIGIN",
)


def test_an_empty_optional_setting_is_the_same_as_an_unset_one(
    monkeypatch: pytest.MonkeyPatch, settings_env: None
) -> None:
    for name in OPTIONAL_LOCAL:
        monkeypatch.delenv(name, raising=False)
    unset = load_settings()
    for name in OPTIONAL_LOCAL:
        monkeypatch.setenv(name, "")
    assert load_settings() == unset
    assert unset.webauthn is None
    assert unset.web_origins == ()
    assert unset.freqtrade_dryrun_account_id is None


def test_an_empty_required_secret_is_still_refused(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TOTP_KEK", "")
    with pytest.raises(SystemExit):
        load_settings()
    assert "TOTP_KEK" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["WEB_ORIGINS", "WEBAUTHN_ORIGINS"])
def test_localhost_origins_are_refused_in_production(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, name: str
) -> None:
    monkeypatch.setenv("API_ENV", "production")
    monkeypatch.setenv("WEBAUTHN_RP_ID", "example.org")
    monkeypatch.setenv("WEBAUTHN_ORIGINS", "https://example.org")
    monkeypatch.setenv(name, "http://localhost:3000")
    with pytest.raises(SystemExit):
        load_settings()


# Auth secrets (S2-03) ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TOTP_KEK", "not base64 at all!"),
        ("TOTP_KEK", "c2hvcnQta2V5LXZhbHVlLW11c3Qtbm90LWxlYWs="),  # base64, but not 32 bytes
        ("AUTH_HMAC_KEY", "too-short-value-must-not-leak"),
    ],
)
def test_invalid_auth_secret_names_setting_but_not_value(
    monkeypatch: pytest.MonkeyPatch,
    settings_env: None,
    capsys: pytest.CaptureFixture[str],
    name: str,
    value: str,
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit):
        load_settings()
    err = capsys.readouterr().err
    assert name in err
    assert value not in err
    assert "must-not-leak" not in err


def test_missing_auth_secrets_are_named(
    monkeypatch: pytest.MonkeyPatch, settings_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TOTP_KEK")
    monkeypatch.delenv("AUTH_HMAC_KEY")
    with pytest.raises(SystemExit):
        load_settings()
    err = capsys.readouterr().err
    assert "TOTP_KEK" in err
    assert "AUTH_HMAC_KEY" in err


def test_auth_secrets_decode_and_stay_hidden(settings_env: None) -> None:
    settings = load_settings()
    secrets = settings.auth_secrets
    assert secrets.totp_kek_bytes == bytes(32)
    assert secrets.auth_hmac_key_bytes == AUTH_HMAC_KEY.encode()
    assert AUTH_HMAC_KEY not in repr(settings)
    assert AUTH_HMAC_KEY not in repr(secrets)
