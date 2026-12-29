"""Migration tests against a real TimescaleDB (S1-05).

Needs DATABASE_URL for an owner/superuser connection to an empty database. Without it the tests
skip, unless REQUIRE_DB=1 (set in CI), in which case they fail.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
URL = os.environ.get("DATABASE_URL")

if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def as_app(conn: Connection) -> None:
    """trading_app acting on platform rows (S2-02: RLS needs app.scope for account_id IS NULL)."""
    conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
    conn.execute(text("SET LOCAL ROLE trading_app"))


# Normalised to LF so the hash is the same on Windows and Linux checkouts.
BASELINE_SHA256 = "8028eda28504e014f44b09bbcec62eeee4ff42116421f9f8d467de6dc4847e41"
BASELINE = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0001_baseline.py"
# S2-03: 0002 is frozen too now that 0003 builds on it (the file as merged in 84010b4).
ACCOUNTS_SHA256 = "d0ec0ca85deebc1cabfb1bd6000816a8fbba9532a1ac1831036d4dcdba4b0605"
ACCOUNTS = BASELINE.with_name("0002_accounts_auth.py")
# S2-04: 0003 is frozen too now that 0004 builds on it (the file as merged in f6b8ec2).
AUTH_HARDENING_SHA256 = "cdc44ab79c45caf88adb26962e6773a5ab2f3b98b735f5d899ad898ef6a88c19"
AUTH_HARDENING = BASELINE.with_name("0003_auth_hardening.py")
# S2-06: 0004 is frozen too now that 0005 builds on it (the file as submitted in PR #137).
USERS_LOOKUP_SHA256 = "c1376ba79f063cc788ae72f38b4a77f77cc844b701a08037928b3dc5332f987b"
USERS_LOOKUP = BASELINE.with_name("0004_users_lookup.py")
# S2-05: 0005 is frozen too now that 0006 builds on it (the file as merged in 813c498).
AUDIT_CHAIN_SHA256 = "e88898b51d9372848d62e6d1e0f567916ef7dd021e054ba61d704a21bacf3bd1"
AUDIT_CHAIN = BASELINE.with_name("0005_audit_hash_chain.py")
# TD-03: 0006 is frozen too now that 0007 builds on it (the file as merged in 399f644). Not a
# secret: the public SHA-256 of a committed file (gitleaks' generic-api-key rule matches "auth" in
# the name WEBAUTHN, hence the inline allow).
WEBAUTHN_SHA256 = (
    "0ee816fb582279da9836edba31d04199987e95f42e2ea3d98a9834c942849a61"  # gitleaks:allow
)
WEBAUTHN = BASELINE.with_name("0006_webauthn_stepup.py")
# S2-13a: 0007 (TD-03, login devices) is frozen too now that 0008 builds on it.
LOGIN_DEVICES_SHA256 = "ac35ca602ae5f97c15bdac55e563528d0c844ce90f2a5654f8d34d20884e94ed"
LOGIN_DEVICES = BASELINE.with_name("0007_login_devices.py")
# TD-07: 0008 (S2-13a) is frozen too now that 0009 builds on it.
INVITATIONS_SHA256 = "08fc669f37bb397b24cf772ec54502dbf5bd44620e41879091201e4a3a5bd20c"
INVITATIONS = BASELINE.with_name("0008_invitations_user_admin.py")
# S2-14a: 0009 (TD-07) is frozen too now that 0010 builds on it (0010 re-reads erase_user_data).
CRYPTO_SHREDDING_SHA256 = "6c8177388044fd41835b7fcb7e9606267e30f571a7b82a54eabdb12e47217ac1"
CRYPTO_SHREDDING = BASELINE.with_name("0009_crypto_shredding.py")
# S4-02: 0010 (S2-14a) is frozen too now that 0011 builds on it. Not a secret: the public
# SHA-256 of a committed file (gitleaks' generic-api-key rule matches "KEYS" in the name).
EXCHANGE_KEYS_SHA256 = (
    "ba6e950437064d78fd1fc128fe25ce4f3bd396dccb71e706c2676852215db9c8"  # gitleaks:allow
)
EXCHANGE_KEYS = BASELINE.with_name("0010_exchange_keys.py")
# S3-10: 0011 (S4-02) is frozen too now that 0012 builds on it.
RISK_SERVICE_SHA256 = "2f55b0bdd33f277a17266ee3edc4b9b960cfb6ee68c1347e9893b4b5a211dc38"
RISK_SERVICE = BASELINE.with_name("0011_risk_service.py")
# S3-09a: 0012 (S3-10) is frozen too now that 0014 builds on it.
RESEARCH_STORE_SHA256 = "a04329a70e6cfd1a6dfa3259a612b473841b294a0646edf48bb165d323e75eb9"
RESEARCH_STORE = BASELINE.with_name("0012_research_store.py")
# S3-09a: 0013 (S4-07a) is frozen too now that 0014 builds on it.
PERSISTENT_HALT_SHA256 = "29cacabe57bde90dd59f9cb40a1a90b55d437c49586c5bd0176759e47fa3b32d"
PERSISTENT_HALT = BASELINE.with_name("0013_persistent_halt.py")
# S4-03: 0014 (S3-09a, merged as ac77dd7) is frozen too now that 0015 builds on it.
STRATEGY_CONFIG_SHA256 = "435d059343b2cb625c8e05e9358a8e9c96f15231fa2669cce0673187dbf0a39b"
STRATEGY_CONFIG = BASELINE.with_name("0014_strategy_config.py")
# S4-05: 0015 (S4-03) is frozen too now that 0016 builds on it.
EQUITY_CAPITAL_SHA256 = "2a67b1a078681c156fcc9f58af9fccd39ab8564ef1ec13586c967366f7836824"
EQUITY_CAPITAL = BASELINE.with_name("0015_equity_capital.py")
# S4-10: 0016 (S4-05, merged as c9a1e39) is frozen too now that 0017 builds on it.
DAILY_LOSS_SHA256 = "d304b71b5106bbffbcf249fab5d80ba0e8b1fe6d641a672d8e13ee70f84d60c1"
DAILY_LOSS = BASELINE.with_name("0016_daily_loss.py")
# S4-16 Part A: 0017 (S4-10, merged as 1303026) is frozen too now that 0018 builds on it.
ORDERS_FILLS_SHA256 = "082ffc5c6548e21983094cda51af0952b4fb91db22a5535974aad81d4d5ac94f"
ORDERS_FILLS = BASELINE.with_name("0017_orders_fills.py")
# S4-12 Part A: 0018 (S4-16 Part A, merged as d51f879) is frozen too now that 0019 builds on it.
ORDERS_READ_SHA256 = "960454bc8226aa551091c88a8129bf6e2a1949ad9a8e91455f2c29e607f9c9eb"
ORDERS_READ = BASELINE.with_name("0018_orders_read_api.py")
# S4-06 Part A: 0020 (TD-35) is frozen too now that 0021 builds on it.
ORDERS_COLUMN_GRANT_SHA256 = "54ef8e8f53665a8373dfd06a5e23a0f9dd4260e8f04a8fdd711dcdbc5bf47200"
ORDERS_COLUMN_GRANT = BASELINE.with_name("0020_orders_column_grant.py")
# TD-33: 0021 (S4-06 Part A, merged as 0945660) is frozen too now that 0022 builds on it.
NOT_TRADING_SHA256 = "aa0dbe7c67eab86ed57acb33e9ce0ac019d972ba087a70ed5fa3eb15150f88c4"
NOT_TRADING = BASELINE.with_name("0021_not_trading_because.py")
# S4-13 Part A: 0022 (TD-33) is frozen too now that 0023 builds on it.
RISK_ACCOUNT_SHA256 = "c183913242caf13fc24696ddccd1b81205d1f3c1417fabbb2ab369f6f68d6b6f"
RISK_ACCOUNT = BASELINE.with_name("0022_risk_account_active.py")
# S4-22: 0023 (S4-13 Part A) and 0024 (S4-20, S4-21, merged as 2e81675) are frozen too.
LEDGER_SHA256 = "51c2cc8c7a9f73106f7234966fd70d2fcf9cdc36b7075219e5d2e238c87c5ad7"
LEDGER = BASELINE.with_name("0023_capital_ledger_sweep.py")
PRACTICE_ACCOUNT_SHA256 = "d4bb2123223fd44b9f224f4eea1eee47bed36054d4472b3b4da0a572534c47cc"
PRACTICE_ACCOUNT = BASELINE.with_name("0024_practice_account.py")
# S3-14: 0026 (S4-22) is frozen too now that 0025 builds on it (0025 was merged after it).
PRACTICE_ORDERS_SHA256 = "5f153303d004d3b6b37492e04326b924ac78295686ef582d5be7131786661516"
PRACTICE_ORDERS = BASELINE.with_name("0026_practice_orders.py")
# S4-23: 0025 (S3-14) is frozen too now that 0027 builds on it.
CANDLE_TIMEFRAMES_SHA256 = "6be85c28d7faa18cc58d1b66d7d88009689147500031dd3d015951cf3a2e9965"
CANDLE_TIMEFRAMES = BASELINE.with_name("0025_candle_timeframes.py")
# TD-32: 0027 (S4-23), 0028 (TD-48, TD-49) and 0029 (TD-42, TD-45) are frozen too now that
# 0030 builds on them.
RISK_CONFIGURATION_SHA256 = "615773558f027de726bc828a21e16ad1e066675edcb8127903896ee425f27d0f"
RISK_CONFIGURATION = BASELINE.with_name("0027_risk_reads_configuration.py")
WITHDRAWAL_SHA256 = "ed895b28c8b46537bdecaf5d9d579a6172a8c9ec94d207e93d7ae42dd2ff3f10"
WITHDRAWAL = BASELINE.with_name("0028_withdraw_and_candle_size.py")
PRACTICE_BOOKS_SHA256 = "a108a906e0514ad09e7eb6f950ec0c96aabee8d5bff39bfe65cc4363117eb307"
PRACTICE_BOOKS = BASELINE.with_name("0029_practice_books_recovery.py")
# TD-31: 0030 (TD-32) is frozen too now that 0031 builds on it.
SESSION_LIFETIME_SHA256 = "a8fd6c84710c34f7391d1cf4e415f41880014875b5be1bf73dcda826983a78e4"
SESSION_LIFETIME = BASELINE.with_name("0030_session_lifetime.py")
# TD-54: 0031 (TD-31) is frozen too now that 0032 builds on it.
CREDENTIAL_CHANGE_SHA256 = "541028902d79b445b6b427875aa4816c31108b76c83e5998c22ad31f36ef084d"
CREDENTIAL_CHANGE = BASELINE.with_name("0031_password_change.py")
# S4-26: 0032 (TD-54) is frozen too now that 0033 builds on it. Not a secret: the public SHA-256
# of a committed file.
RESET_LINK_SHA256 = "4e1a3b66e251a74a40685d0f7a146acfe2332e32f462b9f726fe7811bcc553b4"
RESET_LINK = BASELINE.with_name("0032_password_reset_link.py")
# S6-16: 0033 (S4-26) is frozen too now that 0034 builds on it.
TRADING_SIGNALS_SHA256 = "60785e7f1e4aa3013e6f763c7b5c3be9a23463382958b09b0b2ef23aaec72a92"
TRADING_SIGNALS = BASELINE.with_name("0033_trading_signals.py")
# S6-16 Part B: 0034 (Part A) is frozen too now that 0035 builds on it.
ALERTS_SHA256 = "3a8734f00e3325c8e3879398d30891d57f049e2ab3f31a45adbbceeffac877b0"
ALERTS = BASELINE.with_name("0034_heartbeats_alerts.py")
# TD-60: 0035 (S6-16 Part B) is frozen too now that 0036 builds on it.
ALERT_NOTICES_SHA256 = "4c3eed000c86a45193c1776c6e54200d99823bbe105658afd06eaf84a9cf56ea"
ALERT_NOTICES = BASELINE.with_name("0035_alert_notices.py")
# S4-17: 0036 (TD-60) is frozen too now that 0037 builds on it.
APPROVE_AFTER_LOCK_SHA256 = "037985fb4a0dfb94c515cbb412aa4bc71a58f4587fb249e1207ba69b457145ac"
APPROVE_AFTER_LOCK = BASELINE.with_name("0036_approve_after_lock.py")
# S3-15: 0037 (S4-17) is frozen too now that 0038 builds on it.
RISK_STATUS_READS = BASELINE.with_name("0037_risk_status_reads.py")
RISK_STATUS_READS_SHA256 = "245e6386ea5fb0912cc15160638b92b389ea04d0ffedb2c820a659e111efe2b7"
# S4-28: 0038 (S3-15) is frozen too now that 0039 builds on it.
MARKET_DATA_STATUS = BASELINE.with_name("0038_market_data_status.py")
MARKET_DATA_STATUS_SHA256 = "f3f11b917a25599e7c90bf7b6cb45e2e34f846000f1292abb813d5ae3e5576cb"
# S4-13 Part C: 0039 (S4-28) is frozen too now that 0040 builds on it.
GATE_MARKET_INPUTS = BASELINE.with_name("0039_gate_market_inputs.py")
GATE_MARKET_INPUTS_SHA256 = "0ae39929e325bf9aa9ed7b2fc7afb03a970fb94e72cd2bd67bbaa3771c75c5d4"
# TD-65: 0040 (S4-13 Part C) is frozen too now that 0041 builds on it.
CAPITAL_READS = BASELINE.with_name("0040_capital_reads.py")
CAPITAL_READS_SHA256 = "03ee29a0feaa781cd42cc2cc0b68cffad1a95f2d5a7a7257d80e714389750aa9"
# TD-64: 0041 (TD-65) is frozen too now that 0042 builds on it.
CANDLE_SILENCE = BASELINE.with_name("0041_candle_silence.py")
CANDLE_SILENCE_SHA256 = "6fd86949e82d12bee2370a176f8ee61745856d6c5c5af9ee37944fc831af7874"
# TD-68: 0042 (TD-64) is frozen too now that 0043 builds on it.
PLATFORM_HALTS = BASELINE.with_name("0042_platform_halts.py")
PLATFORM_HALTS_SHA256 = "d13e090eeb43e74847512c50ec1eb2852fdf6c83398935e680680de1aac8a773"
# TD-69: 0043 (TD-68) is frozen too now that 0044 builds on it.
VIEWER_ACCESS = BASELINE.with_name("0043_viewer_access.py")
VIEWER_ACCESS_SHA256 = "291dfcf6788966ca861c07cc7479c137ee28bd9fcbf6f564a00dd30226460465"
# TD-70: 0044 (TD-69) is frozen too now that 0046 builds on it.
EXCHANGE_RULES = BASELINE.with_name("0044_exchange_rules.py")
EXCHANGE_RULES_SHA256 = "bb66142f9de2a0b4f40f44ead5bad1da61237684be83c008d139d1058ac2485e"
# TD-67: 0046 (TD-70) is frozen too now that 0045 builds on it.
LOST_AUTHENTICATOR = BASELINE.with_name("0046_lost_authenticator.py")
LOST_AUTHENTICATOR_SHA256 = "1198b171c654b557c93bbd76bd052f5574ad723a63515dfeb7105edc0fd4123f"
# TD-75: 0045 (TD-67) is frozen too now that 0047 builds on it.
ACCOUNT_LIMITS = BASELINE.with_name("0045_account_risk_limits.py")
ACCOUNT_LIMITS_SHA256 = "f87179cdb05fc326af9cda63f676d454f1ef85697e50140e3bbc04c3649627dc"
# S4-28: 0047 (TD-75) is frozen too now that 0050 builds on it.
UNUSED_APPROVALS = BASELINE.with_name("0047_unused_approvals.py")
UNUSED_APPROVALS_SHA256 = "b056a98284d50176f268dafc95541f40c046ea4f8c6a9ed18d9385a7720ab816"
# TD-31 Part B: 0050 (S4-28) is frozen too now that 0048 builds on it.
EQUITY_DAY_LOWS = BASELINE.with_name("0050_equity_day_lows.py")
EQUITY_DAY_LOWS_SHA256 = "5be8ae352ed5cdd1d3acd101df72a5510310a53b0ca9ed4bcf8545b10b56ddd3"
# S4-28: 0048 (TD-31 Part B) is frozen too now that 0051 builds on it.
LEAK_NOTICE = BASELINE.with_name("0048_leaked_password_notice.py")
LEAK_NOTICE_SHA256 = "0c89e16c7a5c019958456bea0b7d353d378257d27decb08a671961999f9352cb"
# TD-31 Part C: 0051 (S4-28) is frozen too now that 0049 builds on it.
G2_RECORDS = BASELINE.with_name("0051_g2_records.py")
G2_RECORDS_SHA256 = "d9532b2e77f9d9920a831834e5693fb70ca00ba743fd033f680b0439440b9ca3"
# S2-24: 0049 (TD-31 Part C) is frozen too now that 0052 builds on it.
SIGN_IN_NOTICES = BASELINE.with_name("0049_sign_in_notices.py")
SIGN_IN_NOTICES_SHA256 = "c3b22a5dda2d0ba5a99ad01f0cc598bf9c7bbf332e720abc07c70178dd435f73"
# S2-25: 0052 (S2-24) is frozen too now that 0053 builds on it.
PLATFORM_ACCOUNTS = BASELINE.with_name("0052_platform_accounts.py")
PLATFORM_ACCOUNTS_SHA256 = "c74a71fa13583d61e9ea5e14c16a17e7b3322c5fe796c550541c1f223fe7cdb4"
# S6-18: 0053 (S2-25) is frozen too now that 0054 builds on it.
OPEN_INVITATIONS = BASELINE.with_name("0053_open_invitations.py")
OPEN_INVITATIONS_SHA256 = "5aef824a250e3b32eecb5a0e9616af82d255b229ca96a92026bd282994b37825"
# S2-26: 0054 (S6-18) is frozen too now that 0055 builds on it.
FORGOTTEN_EMAIL = BASELINE.with_name("0054_forgotten_password_email.py")
FORGOTTEN_EMAIL_SHA256 = "eb0f39ce4ff306256fcf3ed8120007f18a08c6735542bc1986d85735f1c8cd38"

# Everything that defines the public schema's shape: columns (in order), constraints, indexes,
# triggers, table and column grants, RLS flags, policies, function bodies and role attributes.
SCHEMA_SHAPE = """
SELECT 'column', format('%s.%s #%s %s null=%s default=%s', table_name, column_name,
       ordinal_position, data_type, is_nullable, column_default)
  FROM information_schema.columns WHERE table_schema = 'public'
UNION ALL SELECT 'constraint', format('%s.%s %s', conrelid::regclass, conname,
       pg_get_constraintdef(oid)) FROM pg_constraint WHERE connamespace = 'public'::regnamespace
UNION ALL SELECT 'index', indexdef FROM pg_indexes WHERE schemaname = 'public'
UNION ALL SELECT 'trigger', format('%s.%s', tgrelid::regclass, tgname)
  FROM pg_trigger WHERE NOT tgisinternal
UNION ALL SELECT 'grant', format('%s %s %s', grantee, table_name, privilege_type)
  FROM information_schema.role_table_grants WHERE table_schema = 'public'
UNION ALL SELECT 'column grant', format('%s %s.%s %s', grantee, table_name, column_name,
       privilege_type) FROM information_schema.column_privileges WHERE table_schema = 'public'
UNION ALL SELECT 'rls', format('%s %s %s', relname, relrowsecurity, relforcerowsecurity)
  FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
UNION ALL SELECT 'policy', format('%s.%s', polrelid::regclass, polname) FROM pg_policy
UNION ALL SELECT 'function', format('%s %s', proname, md5(prosrc))
  FROM pg_proc WHERE pronamespace = 'public'::regnamespace
UNION ALL SELECT 'role', format('%s super=%s bypassrls=%s login=%s', rolname, rolsuper,
       rolbypassrls, rolcanlogin) FROM pg_roles
  WHERE rolname IN ('trading_app', 'api_app', 'risk_app', 'feed_app', 'market_app', 'research_app',
                    'verdict_app')
ORDER BY 1, 2
"""


def schema_shape() -> list[tuple[str, str]]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        rows = [(str(kind), str(item)) for kind, item in connection.execute(text(SCHEMA_SHAPE))]
    engine.dispose()
    return rows


def owner_execute(sql: str, **params: object) -> list[tuple[object, ...]]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as connection:
        result = connection.execute(text(sql), params)
        rows = [tuple(r) for r in result] if result.returns_rows else []
    engine.dispose()
    return rows


def test_round_trip() -> None:
    command.downgrade(alembic_config(), "base")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0001")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0002")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0003")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0004")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0005")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0006")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0007")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0008")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0009")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0010")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0011")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0012")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0013")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0014")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0015")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "0016")
    command.upgrade(alembic_config(), "head")


def test_research_store_migration_is_unchanged() -> None:
    content = RESEARCH_STORE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RESEARCH_STORE_SHA256


def test_equity_capital_migration_is_unchanged() -> None:
    content = EQUITY_CAPITAL.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == EQUITY_CAPITAL_SHA256


def test_downgrade_of_the_daily_loss_pause_restores_the_previous_shape_exactly() -> None:
    """S4-05: 0016's downgrade drops the pause table, both functions and the lateness column."""
    previous = "0015"  # S4-03
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_strategy_config_migration_is_unchanged() -> None:
    content = STRATEGY_CONFIG.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == STRATEGY_CONFIG_SHA256


def test_downgrade_of_the_strategy_configs_restores_the_previous_shape_exactly() -> None:
    """S3-09a: 0014's downgrade drops both tables, the four functions and their grants."""
    previous = "0013"  # S4-07a
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_market_data_tables_restores_the_previous_shape_exactly() -> None:
    """S3-15: 0038's downgrade drops its two tables and the market role, and no market data."""
    previous = "0037"
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
        assert owner_execute("SELECT 1 FROM pg_roles WHERE rolname = 'market_app'") == []
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_practice_books_recovery_restores_the_previous_shape_exactly() -> None:
    """TD-42, TD-45: 0029's downgrade brings back 0024's fill function and drops the feed role."""
    previous = "0028"
    body = "SELECT md5(prosrc) FROM pg_proc WHERE proname = 'practice_fill_record'"
    command.downgrade(alembic_config(), previous)
    try:
        before, function = schema_shape(), owner_execute(body)
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before and owner_execute(body) != function
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before and owner_execute(body) == function
        assert owner_execute("SELECT 1 FROM pg_roles WHERE rolname = 'feed_app'") == []
    finally:
        command.upgrade(alembic_config(), "head")


def test_risk_service_migration_is_unchanged() -> None:
    content = RISK_SERVICE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RISK_SERVICE_SHA256


def test_downgrade_restores_the_0011_shape_exactly() -> None:
    """S3-10: 0012's downgrade drops the research tables, the trigger function and the role."""
    command.downgrade(alembic_config(), "0011")
    try:
        at_0011 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0011  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0011")
        assert schema_shape() == at_0011
    finally:
        command.upgrade(alembic_config(), "head")


def test_persistent_halt_migration_is_unchanged() -> None:
    content = PERSISTENT_HALT.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PERSISTENT_HALT_SHA256


def test_downgrade_of_equity_and_capital_restores_the_previous_shape_exactly() -> None:
    """S4-03: 0015's downgrade drops both tables, both triggers, the five functions and grants."""
    previous = "0014"  # S3-09a
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_halt_functions_restores_the_previous_shape_exactly() -> None:
    """S4-07a: 0013's downgrade drops the five halt functions (and so their grants)."""
    previous = "0012"  # S3-10
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_exchange_keys_migration_is_unchanged() -> None:
    content = EXCHANGE_KEYS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == EXCHANGE_KEYS_SHA256


def test_downgrade_restores_the_0010_shape_exactly() -> None:
    """S4-02: 0011's downgrade drops risk_approvals and risk_app and revokes its grants."""
    command.downgrade(alembic_config(), "0010")
    try:
        at_0010 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0010  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0010")
        assert schema_shape() == at_0010
    finally:
        command.upgrade(alembic_config(), "head")


def test_crypto_shredding_migration_is_unchanged() -> None:
    content = CRYPTO_SHREDDING.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CRYPTO_SHREDDING_SHA256


def test_downgrade_restores_the_0009_shape_exactly() -> None:
    """S2-14a: 0010's downgrade drops the exchange-key tables and functions and restores 0009's
    erase_user_data."""
    command.downgrade(alembic_config(), "0009")
    try:
        at_0009 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0009  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0009")
        assert schema_shape() == at_0009
    finally:
        command.upgrade(alembic_config(), "head")


def test_invitations_migration_is_unchanged() -> None:
    content = INVITATIONS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == INVITATIONS_SHA256


def test_downgrade_restores_the_0008_shape_exactly() -> None:
    """TD-07: 0009's downgrade decrypts back, rebuilds users in its 0002 column order and restores
    the 0004 and 0008 function bodies."""
    command.downgrade(alembic_config(), "0008")
    try:
        at_0008 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0008  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0008")
        assert schema_shape() == at_0008
    finally:
        command.upgrade(alembic_config(), "head")


def test_login_devices_migration_is_unchanged() -> None:
    content = LOGIN_DEVICES.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == LOGIN_DEVICES_SHA256


def test_downgrade_restores_the_0007_shape_exactly() -> None:
    """S2-13a: 0008's downgrade drops the functions and the three invitation columns, and gives
    api_app back SELECT on invitations."""
    command.downgrade(alembic_config(), "0007")
    try:
        at_0007 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0007  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0007")
        assert schema_shape() == at_0007
    finally:
        command.upgrade(alembic_config(), "head")


def test_webauthn_migration_is_unchanged() -> None:
    content = WEBAUTHN.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == WEBAUTHN_SHA256


def test_downgrade_restores_the_0006_shape_exactly() -> None:
    """TD-03: 0007's downgrade drops login_devices, the device column and auth_device_valid."""
    command.downgrade(alembic_config(), "0006")
    try:
        at_0006 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0006  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0006")
        assert schema_shape() == at_0006
    finally:
        command.upgrade(alembic_config(), "head")


def test_audit_chain_migration_is_unchanged() -> None:
    content = AUDIT_CHAIN.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == AUDIT_CHAIN_SHA256


def test_downgrade_restores_the_0005_shape_exactly() -> None:
    """S2-05: 0006's downgrade drops the challenges table and the new columns, and gives
    api_app back SELECT only on webauthn_credentials (the 0003 grant)."""
    command.downgrade(alembic_config(), "0005")
    try:
        at_0005 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0005  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0005")
        assert schema_shape() == at_0005
    finally:
        command.upgrade(alembic_config(), "head")


def test_users_lookup_migration_is_unchanged() -> None:
    content = USERS_LOOKUP.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == USERS_LOOKUP_SHA256


def test_downgrade_restores_the_0004_shape_exactly() -> None:
    """S2-06: 0005's downgrade drops the chain and restores the 0003 record_auth_event body."""
    command.downgrade(alembic_config(), "0004")
    try:
        at_0004 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0004  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0004")
        assert schema_shape() == at_0004
    finally:
        command.upgrade(alembic_config(), "head")


def test_auth_hardening_migration_is_unchanged() -> None:
    content = AUTH_HARDENING.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == AUTH_HARDENING_SHA256


def test_downgrade_restores_the_0003_shape_exactly() -> None:
    """S2-04: 0004's downgrade gives back api_app's SELECT on users and drops both functions."""
    command.downgrade(alembic_config(), "0003")
    try:
        at_0003 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0003  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0003")
        assert schema_shape() == at_0003
    finally:
        command.upgrade(alembic_config(), "head")


def test_baseline_migration_is_unchanged() -> None:
    content = BASELINE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == BASELINE_SHA256


def test_accounts_migration_is_unchanged() -> None:
    content = ACCOUNTS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ACCOUNTS_SHA256


def test_downgrade_restores_the_0002_shape_exactly() -> None:
    """S2-03: 0003's downgrade puts back every 0002 grant, policy, column and function."""
    command.downgrade(alembic_config(), "0002")
    try:
        at_0002 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0002  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0002")
        assert schema_shape() == at_0002
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_restores_the_0001_shape_exactly() -> None:
    command.downgrade(alembic_config(), "0001")
    try:
        at_0001 = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != at_0001  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0001")
        assert schema_shape() == at_0001
        assert owner_execute("SELECT id, halted, level FROM halt_state") == [(1, True, "L2")]
    finally:
        command.upgrade(alembic_config(), "head")


def test_upgrade_backfills_existing_rows_and_keeps_the_halt_as_the_platform_row() -> None:
    command.downgrade(alembic_config(), "0001")
    try:
        owner_execute(
            "INSERT INTO capital_ledger (entry_type, amount, currency)"
            " VALUES ('deposit', 10.5, 'USDT');"
            " INSERT INTO risk_events (event_type, severity) VALUES ('probe', 'info');"
            " UPDATE halt_state SET reason = 'kept across 0002' WHERE id = 1"
        )
        command.upgrade(alembic_config(), "head")
        owner_account = owner_execute("SELECT id FROM accounts WHERE display_name = 'owner'")
        assert len(owner_account) == 1
        (account_id,) = owner_account[0]
        assert owner_execute("SELECT account_id FROM capital_ledger") == [(account_id,)]
        assert owner_execute("SELECT account_id FROM risk_events") == [(account_id,)]
        halts = owner_execute(
            "SELECT account_id, halted, reason FROM halt_state ORDER BY account_id NULLS FIRST"
        )
        assert halts == [
            (None, True, "kept across 0002"),
            (account_id, True, "new account: halted until the owner clears it"),
        ]
    finally:
        command.downgrade(alembic_config(), "0001")
        owner_execute("TRUNCATE capital_ledger, risk_events")
        command.upgrade(alembic_config(), "head")


def test_hypertables_exist(conn: Connection) -> None:
    rows = conn.execute(
        text("SELECT hypertable_name FROM timescaledb_information.hypertables ORDER BY 1")
    ).scalars()
    assert list(rows) == ["candles", "orderbook_snapshots", "public_trades"]


def test_starts_halted(conn: Connection) -> None:
    rows = conn.execute(text("SELECT halted FROM halt_state")).scalars().all()
    assert rows == [True, True]  # the platform row and the owner account's row
    platform = conn.execute(text("SELECT halted FROM halt_state WHERE account_id IS NULL"))
    assert platform.scalar_one() is True


@pytest.mark.parametrize("table", ["audit_log", "risk_events", "capital_ledger"])
@pytest.mark.parametrize(
    "statement",
    ["UPDATE {table} SET details = '{{}}'::jsonb", "DELETE FROM {table}", "TRUNCATE {table}"],
)
def test_app_role_cannot_change_history(conn: Connection, table: str, statement: str) -> None:
    as_app(conn)
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text(statement.format(table=table)))


def test_app_role_can_append_audit(conn: Connection) -> None:
    as_app(conn)
    # S2-06: each upgrade writes a platform genesis row, so count the change, not the total.
    before = conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one()
    conn.execute(text("INSERT INTO audit_log (actor, action) VALUES ('test', 'append')"))
    assert conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one() == before + 1


def test_app_role_can_set_but_not_clear_halt(conn: Connection) -> None:
    as_app(conn)
    updated = conn.execute(
        text("UPDATE halt_state SET reason = 'engine re-asserted halt' WHERE account_id IS NULL")
    )
    assert updated.rowcount == 1
    with pytest.raises(DBAPIError, match="only the owner role may clear the halt"):
        conn.execute(text("UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL"))


def test_owner_can_clear_halt(conn: Connection) -> None:
    conn.execute(
        text("UPDATE halt_state SET halted = FALSE, set_by = 'owner' WHERE account_id IS NULL")
    )
    platform = conn.execute(text("SELECT halted FROM halt_state WHERE account_id IS NULL"))
    assert platform.scalar_one() is False


def test_app_role_cannot_delete_halt_row(conn: Connection) -> None:
    as_app(conn)
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text("DELETE FROM halt_state"))


def test_candle_numeric_round_trip_and_checks(conn: Connection) -> None:
    insert = text(
        "INSERT INTO candles"
        " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
        " VALUES ('binance', 'BTC/USDT', '1m', '2026-01-01T00:00Z', :o, :h, :l, :c, :v)"
    )
    values = {
        "o": Decimal("60000.10"),
        "h": Decimal("60010.5"),
        "l": Decimal("59990"),
        "c": Decimal("60005.123456789012345678"),
        "v": Decimal("1.5"),
    }
    conn.execute(insert, values)
    close = conn.execute(text("SELECT close FROM candles")).scalar_one()
    assert close == Decimal("60005.123456789012345678")
    nested = conn.begin_nested()
    with pytest.raises(DBAPIError, match="check constraint"):
        conn.execute(insert, {**values, "h": Decimal("1")})
    nested.rollback()


def test_duplicate_candle_is_rejected(conn: Connection) -> None:
    row = (
        "INSERT INTO candles"
        " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
        " VALUES ('binance', 'ETH/USDT', '1h', '2026-01-01T00:00Z', 1, 1, 1, 1, 0)"
    )
    conn.execute(text(row))
    with pytest.raises(DBAPIError, match="duplicate key"):
        conn.execute(text(row))


def test_daily_loss_migration_is_unchanged() -> None:
    content = DAILY_LOSS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == DAILY_LOSS_SHA256


def test_orders_fills_migration_is_unchanged() -> None:
    content = ORDERS_FILLS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ORDERS_FILLS_SHA256


def test_orders_read_migration_is_unchanged() -> None:
    content = ORDERS_READ.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ORDERS_READ_SHA256


def test_orders_column_grant_migration_is_unchanged() -> None:
    content = ORDERS_COLUMN_GRANT.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ORDERS_COLUMN_GRANT_SHA256


def test_not_trading_because_migration_is_unchanged() -> None:
    content = NOT_TRADING.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == NOT_TRADING_SHA256


def test_risk_account_active_migration_is_unchanged() -> None:
    content = RISK_ACCOUNT.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RISK_ACCOUNT_SHA256


def test_ledger_migration_is_unchanged() -> None:
    content = LEDGER.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == LEDGER_SHA256


def test_practice_account_migration_is_unchanged() -> None:
    content = PRACTICE_ACCOUNT.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PRACTICE_ACCOUNT_SHA256


def test_practice_orders_migration_is_unchanged() -> None:
    content = PRACTICE_ORDERS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PRACTICE_ORDERS_SHA256


def test_candle_timeframes_migration_is_unchanged() -> None:
    content = CANDLE_TIMEFRAMES.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CANDLE_TIMEFRAMES_SHA256


def test_risk_configuration_migration_is_unchanged() -> None:
    content = RISK_CONFIGURATION.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RISK_CONFIGURATION_SHA256


def test_withdrawal_migration_is_unchanged() -> None:
    content = WITHDRAWAL.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == WITHDRAWAL_SHA256


def test_practice_books_migration_is_unchanged() -> None:
    content = PRACTICE_BOOKS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PRACTICE_BOOKS_SHA256


def test_session_lifetime_migration_is_unchanged() -> None:
    content = SESSION_LIFETIME.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == SESSION_LIFETIME_SHA256


def test_password_change_migration_is_unchanged() -> None:
    content = CREDENTIAL_CHANGE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CREDENTIAL_CHANGE_SHA256


def test_password_reset_link_migration_is_unchanged() -> None:
    content = RESET_LINK.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RESET_LINK_SHA256


def test_trading_signals_migration_is_unchanged() -> None:
    content = TRADING_SIGNALS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == TRADING_SIGNALS_SHA256


def test_alerts_migration_is_unchanged() -> None:
    assert hashlib.sha256(ALERTS.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == ALERTS_SHA256


def test_alert_notices_migration_is_unchanged() -> None:
    content = ALERT_NOTICES.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ALERT_NOTICES_SHA256


def test_approve_after_lock_migration_is_unchanged() -> None:
    content = APPROVE_AFTER_LOCK.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == APPROVE_AFTER_LOCK_SHA256


def test_risk_status_reads_migration_is_unchanged() -> None:
    content = RISK_STATUS_READS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == RISK_STATUS_READS_SHA256


def test_market_data_status_migration_is_unchanged() -> None:
    content = MARKET_DATA_STATUS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == MARKET_DATA_STATUS_SHA256


def test_gate_market_inputs_migration_is_unchanged() -> None:
    content = GATE_MARKET_INPUTS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == GATE_MARKET_INPUTS_SHA256


def test_capital_reads_migration_is_unchanged() -> None:
    content = CAPITAL_READS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CAPITAL_READS_SHA256


def test_candle_silence_migration_is_unchanged() -> None:
    content = CANDLE_SILENCE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CANDLE_SILENCE_SHA256


def test_platform_halts_migration_is_unchanged() -> None:
    content = PLATFORM_HALTS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PLATFORM_HALTS_SHA256


def test_viewer_access_migration_is_unchanged() -> None:
    content = VIEWER_ACCESS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == VIEWER_ACCESS_SHA256


def test_exchange_rules_migration_is_unchanged() -> None:
    content = EXCHANGE_RULES.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == EXCHANGE_RULES_SHA256


def test_lost_authenticator_migration_is_unchanged() -> None:
    content = LOST_AUTHENTICATOR.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == LOST_AUTHENTICATOR_SHA256


def test_g2_records_migration_is_frozen_by_hash() -> None:
    content = G2_RECORDS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == G2_RECORDS_SHA256


def test_sign_in_notices_migration_is_frozen_by_hash() -> None:
    content = SIGN_IN_NOTICES.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == SIGN_IN_NOTICES_SHA256


def test_downgrade_of_the_sign_in_notices_restores_the_previous_shape_exactly() -> None:
    """TD-31 Part C: 0049's downgrade drops its table, its index and its three functions."""
    command.downgrade(alembic_config(), "0051")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0051")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_equity_day_lows_migration_is_frozen_by_hash() -> None:
    content = EQUITY_DAY_LOWS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == EQUITY_DAY_LOWS_SHA256


def test_leaked_password_notice_migration_is_frozen_by_hash() -> None:
    content = LEAK_NOTICE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == LEAK_NOTICE_SHA256


def test_platform_accounts_migration_is_frozen_by_hash() -> None:
    content = PLATFORM_ACCOUNTS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == PLATFORM_ACCOUNTS_SHA256


def test_open_invitations_migration_is_frozen_by_hash() -> None:
    content = OPEN_INVITATIONS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == OPEN_INVITATIONS_SHA256


def test_forgotten_password_email_migration_is_frozen_by_hash() -> None:
    content = FORGOTTEN_EMAIL.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == FORGOTTEN_EMAIL_SHA256


def test_downgrade_of_the_machine_alerts_restores_the_previous_shape_exactly() -> None:
    """S2-26: 0055's downgrade drops its three functions."""
    command.downgrade(alembic_config(), "0054")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0054")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_open_invitations_restores_the_previous_shape_exactly() -> None:
    """S2-25: 0053's downgrade drops its two functions, its check and its column."""
    command.downgrade(alembic_config(), "0052")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0052")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_read_of_every_account_restores_the_previous_shape_exactly() -> None:
    """S2-24: 0052's downgrade drops its one function."""
    command.downgrade(alembic_config(), "0049")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0049")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_forgotten_password_email_restores_the_previous_shape_exactly() -> None:
    """S6-18: 0054's downgrade ends the links sent by email, which 0053 could not hold."""
    command.downgrade(alembic_config(), "0053")
    user = str(uuid.uuid4())
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        owner_execute(
            "INSERT INTO users (id, email_hash, email_ct, email_nonce, password_hash)"
            " VALUES (:u, repeat('e', 64), decode('01', 'hex'), decode(repeat('00', 12), 'hex'),"
            " 'x')",
            u=user,
        )
        owner_execute(
            "INSERT INTO password_resets (user_id, token_hash, created_by, expires_at)"
            " VALUES (:u, repeat('e', 64), NULL, now() + interval '30 minutes')",
            u=user,
        )
        command.downgrade(alembic_config(), "0053")
        assert schema_shape() == before
        links = "SELECT count(*) FROM password_resets WHERE user_id = :u"
        assert owner_execute(links, u=user) == [(0,)]
    finally:
        command.upgrade(alembic_config(), "head")
        owner_execute("DELETE FROM users WHERE id = :u", u=user)


def test_downgrade_of_the_g2_records_restores_the_previous_shape_exactly() -> None:
    """S4-28: 0051's downgrade drops its two tables, its functions and the role."""
    command.downgrade(alembic_config(), "0048")
    try:
        before = schema_shape()
        assert owner_execute("SELECT 1 FROM pg_roles WHERE rolname = 'verdict_app'") == []
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0048")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_leaked_password_notice_restores_the_previous_shape_exactly() -> None:
    """TD-31 Part B: 0048's downgrade drops its one column."""
    command.downgrade(alembic_config(), "0050")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0050")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_unused_approvals_migration_is_frozen_by_hash() -> None:
    content = UNUSED_APPROVALS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == UNUSED_APPROVALS_SHA256


def test_the_equity_day_lows_are_filled_and_the_downgrade_restores_the_previous_shape() -> None:
    """S4-28: 0050 fills in the days from before; its downgrade drops the table and the trigger."""
    command.downgrade(alembic_config(), "0047")
    try:
        before = schema_shape()
        [(account,)] = owner_execute(
            "INSERT INTO accounts (display_name) VALUES ('days') RETURNING id"
        )
        for kind, equity, at in (
            ("periodic", 990, "2026-12-01T23:59:59Z"),
            ("periodic", 980, "2026-12-01T00:00:00Z"),
            ("start_of_day", 970, "2026-12-01T00:00:00Z"),
            ("periodic", 995, "2026-12-02T00:00:00Z"),
        ):
            owner_execute(
                "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day,"  # noqa: S608
                f" source) VALUES ('{account}', '{kind}', {equity}, '{at}', '{at[:10]}',"
                " 'simulated')"
            )
        command.upgrade(alembic_config(), "head")
        assert owner_execute(
            "SELECT trading_day::text, lowest::int FROM equity_day_lows"  # noqa: S608
            f" WHERE account_id = '{account}' ORDER BY 1"
        ) == [("2026-12-01", 980), ("2026-12-02", 995)]
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0047")
        assert schema_shape() == before
        owner_execute(f"DELETE FROM equity_snapshots WHERE account_id = '{account}'")  # noqa: S608
    finally:
        command.upgrade(alembic_config(), "head")


def test_account_limits_migration_is_frozen_by_hash() -> None:
    content = ACCOUNT_LIMITS.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == ACCOUNT_LIMITS_SHA256


def test_downgrade_of_the_unused_approvals_restores_the_previous_shape_exactly() -> None:
    """TD-75: 0047's downgrade drops its table, its triggers and functions, and gives
    ``practice_exposure`` back word for word."""
    command.downgrade(alembic_config(), "0045")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0045")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_account_limits_restores_the_previous_shape_exactly() -> None:
    """TD-67: 0045's downgrade drops its table, its trigger and its functions."""
    command.downgrade(alembic_config(), "0046")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0046")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_lost_authenticator_link_restores_the_previous_shape_exactly() -> None:
    """TD-70: 0046's downgrade drops its two tables, its column, trigger and functions, and gives
    the two functions of 0032 back word for word."""
    command.downgrade(alembic_config(), "0044")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0044")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_exchange_rules_restores_the_previous_shape_exactly() -> None:
    """TD-69: 0044's downgrade drops its table and the new kind of alert."""
    command.downgrade(alembic_config(), "0043")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0043")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_viewer_access_restores_the_previous_shape_exactly() -> None:
    """TD-68: 0043's downgrade drops its table, its trigger and its functions, and gives
    ``account_set_viewer`` back to the API."""
    allowed = (
        "SELECT has_function_privilege('api_app',"
        " 'account_set_viewer(uuid, uuid, text, boolean)', 'EXECUTE')"
    )
    assert owner_execute(allowed) == [(False,)]
    command.downgrade(alembic_config(), "0042")
    try:
        before = schema_shape()
        assert owner_execute(allowed) == [(True,)]
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0042")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_access_from_before_the_list_gets_a_line_without_an_address() -> None:
    """TD-68: a membership that is older than 0043 can be seen and ended, but its address cannot
    be sealed by a migration."""
    command.downgrade(alembic_config(), "0042")
    try:
        [(viewer,)] = owner_execute(
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash) VALUES"
            " (repeat('7e', 32), decode('00', 'hex'), decode(repeat('00', 12), 'hex'), 'h')"
            " RETURNING id"
        )
        [(account,)] = owner_execute(
            "INSERT INTO accounts (display_name) VALUES ('earlier') RETURNING id"
        )
        owner_execute(
            "INSERT INTO account_memberships (account_id, user_id, role, created_at)"  # noqa: S608
            f" VALUES ('{account}', '{viewer}', 'viewer', '2026-12-20T00:00:00Z')"
        )
        command.upgrade(alembic_config(), "head")
        assert owner_execute(
            "SELECT viewer_id, email_hash, email_ct, earlier, granted_at::date::text"  # noqa: S608
            f" FROM viewer_access WHERE account_id = '{account}'"
        ) == [(viewer, "7e" * 32, None, True, "2026-12-20")]
        owner_execute(f"DELETE FROM viewer_access WHERE account_id = '{account}'")  # noqa: S608
        owner_execute(f"DELETE FROM account_memberships WHERE user_id = '{viewer}'")  # noqa: S608
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_candle_silence_restores_the_previous_shape_exactly() -> None:
    """TD-65: 0041's downgrade drops its function and the services' read of one column."""
    command.downgrade(alembic_config(), "0040")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0040")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_capital_reads_restores_the_previous_shape_exactly() -> None:
    """S4-13 Part C: 0040's downgrade drops its two functions and touches nothing else."""
    command.downgrade(alembic_config(), "0039")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0039")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_gate_market_inputs_restores_the_previous_shape_exactly() -> None:
    """S4-28: 0039's downgrade drops its two tables and the risk service's read of the candles."""
    command.downgrade(alembic_config(), "0038")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), "0038")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_risk_reads_restores_the_previous_shape_exactly() -> None:
    """S4-17: 0037's downgrade drops its four functions, its index, its column and the pauses'
    grant, and gives ``practice_order_list_begin`` its earlier body back."""
    signature = "practice_order_list_begin(uuid,timestamptz)"
    body = f"SELECT pg_get_functiondef('{signature}'::regprocedure)"
    after = owner_execute(body)
    command.downgrade(alembic_config(), "0036")
    try:
        before, listed = schema_shape(), owner_execute(body)
        assert listed != after
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0036")
        assert (schema_shape(), owner_execute(body)) == (before, listed)
        command.downgrade(alembic_config(), "0025")
        command.upgrade(alembic_config(), "0036")  # as 0026 itself wrote it
        assert owner_execute(body) == listed
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_approval_after_the_lock_restores_the_function_exactly() -> None:
    """TD-60: 0036 changes one function and nothing else."""
    signature = "strategy_config_approve(uuid,uuid,uuid,text,text)"
    body = f"SELECT pg_get_functiondef('{signature}'::regprocedure)"
    after = owner_execute(body)
    command.downgrade(alembic_config(), "0035")
    try:
        before, shape = owner_execute(body), schema_shape()
        assert before != after
        command.upgrade(alembic_config(), "head")
        assert owner_execute(body) == after
        command.downgrade(alembic_config(), "0035")
        assert (owner_execute(body), schema_shape()) == (before, shape)
        command.downgrade(alembic_config(), "0027")
        command.upgrade(alembic_config(), "0035")  # as 0028 itself wrote it
        assert owner_execute(body) == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_alert_notices_restores_the_previous_shape_exactly() -> None:
    """S6-16 Part B: 0035's downgrade drops its table, columns and functions, and gives
    ``alert_raise`` its earlier body back."""
    command.downgrade(alembic_config(), "0034")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0034")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_alerts_restores_the_previous_shape_exactly() -> None:
    """S6-16: 0034's downgrade drops its three tables and seven functions."""
    command.downgrade(alembic_config(), "0033")
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), "0033")
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_trading_signals_restores_the_previous_shape_exactly() -> None:
    """S4-26: 0033's downgrade drops its table and two functions."""
    previous = "0032"  # TD-54
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_password_reset_link_restores_the_previous_shape_exactly() -> None:
    """TD-54: 0032's downgrade drops its table, trigger and functions."""
    previous = "0031"  # TD-31
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_password_change_restores_the_previous_shape_exactly() -> None:
    """TD-31: 0031's downgrade drops its one function."""
    previous = "0030"  # TD-32
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_session_lifetime_restores_the_previous_shape_exactly() -> None:
    """TD-32: 0030's downgrade drops its three columns, trigger and grant."""
    previous = "0029"  # TD-42, TD-45
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_a_seven_day_session_is_cut_to_twelve_hours_by_the_migration() -> None:
    """TD-32 (A67): sessions from before 0030 get the new limit too."""
    command.downgrade(alembic_config(), "0029")
    try:
        owner_execute(
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
            " VALUES (repeat('3', 64), '\\x01', decode(repeat('00', 12), 'hex'), 'h')"
        )
        owner_execute(
            "INSERT INTO sessions (id_hash, user_id, role_context, expires_at) SELECT"
            " repeat('3', 64), id, 'viewer', now() + interval '7 days' FROM users"
            " WHERE email_hash = repeat('3', 64)"
        )
        command.upgrade(alembic_config(), "head")
        limit = "SELECT expires_at - created_at FROM sessions WHERE id_hash = repeat('3', 64)"
        assert owner_execute(limit) == [(timedelta(hours=12),)]
    finally:
        command.upgrade(alembic_config(), "head")
        owner_execute("DELETE FROM sessions WHERE id_hash = repeat('3', 64)")
        owner_execute("DELETE FROM users WHERE email_hash = repeat('3', 64)")


def test_downgrade_of_the_candle_timeframes_restores_the_previous_shape_exactly() -> None:
    """S3-14: 0025's downgrade puts the four-timeframe check back."""
    previous = "0026"  # S4-22
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


@pytest.mark.parametrize("timeframe", ["15m", "4h"])
def test_the_candle_downgrade_refuses_to_drop_rows(timeframe: str) -> None:
    row = (
        "INSERT INTO candles (exchange, symbol, timeframe, open_time, open, high, low, close,"
        " volume) VALUES ('test-0025', 'BTC/USDT', :tf, '2026-01-01T00:00Z', 1, 1, 1, 1, 0)"
    )
    engine = create_engine(str(URL))
    try:
        with engine.begin() as conn:
            conn.execute(text(row), {"tf": timeframe})
        with pytest.raises(DBAPIError, match="15m or 4h rows"):
            command.downgrade(alembic_config(), "0026")
        with engine.begin() as conn:
            gone = conn.execute(text("DELETE FROM candles WHERE exchange = 'test-0025'"))
            assert gone.rowcount == 1  # still there: nothing was deleted by the refusal
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM candles WHERE exchange = 'test-0025'"))
        engine.dispose()
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_practice_orders_restores_the_previous_shape_exactly() -> None:
    """S4-22: 0026's downgrade drops its table, functions and the API's grants."""
    previous = "0024"  # S4-20, S4-21
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_sweep_ledger_restores_the_previous_shape_exactly() -> None:
    """S4-13 Part A: 0023's downgrade drops its index, policy and two functions; the ledger's
    rows are kept."""
    previous = "0022"  # TD-33
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_risk_account_active_restores_the_previous_shape_exactly() -> None:
    """TD-33: 0022's downgrade drops the function and its grant."""
    previous = "0021"  # S4-06 Part A
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_not_trading_because_restores_the_previous_shape_exactly() -> None:
    """S4-06 Part A: 0021's downgrade drops the function and its grant."""
    previous = "0020"  # TD-35
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_orders_column_grant_restores_the_previous_shape_exactly() -> None:
    """TD-35: 0020's downgrade gives api_app back 0018's table-level SELECT, exactly."""
    previous = "0019"  # S4-12 Part A
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_reconciliation_restores_the_previous_shape_exactly() -> None:
    """S4-12 Part A: 0019's downgrade drops the runs table, its function, trigger and view."""
    previous = "0018"  # S4-16 Part A
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_orders_read_grant_restores_the_previous_shape_exactly() -> None:
    """S4-16 Part A: 0018's downgrade takes back api_app's SELECT on orders and fills."""
    previous = "0017"  # S4-10
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_orders_and_fills_restores_the_previous_shape_exactly() -> None:
    """S4-10: 0017's downgrade drops the three tables, the four functions and the trigger."""
    previous = "0016"  # S4-05
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before  # the comparison below is not vacuous
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")


def test_downgrade_of_the_read_of_every_halt_restores_the_previous_shape_exactly() -> None:
    """TD-64: 0042's downgrade drops its one function."""
    previous = "0041"
    command.downgrade(alembic_config(), previous)
    try:
        before = schema_shape()
        command.upgrade(alembic_config(), "head")
        assert schema_shape() != before
        command.downgrade(alembic_config(), previous)
        assert schema_shape() == before
    finally:
        command.upgrade(alembic_config(), "head")
