"""S4-23 (#328): the approved strategy configuration, from the database's own approval functions to
the bot's answer and the permission gate, as ``risk_login``. The clock of the service is frozen.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import configuration
from riskengine.app import create_app
from riskengine.checks import PreTrade
from sqlalchemy import Engine, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_practice_db import FILTERS, LIMITS, Practice
from test_pre_trade import BOUNDS
from test_risk_service_db import (  # noqa: F401 - fixtures and helpers of the service DB tests
    BACKEND,
    NOW,
    new_account,
    owner,
    platform_clear,
    request,
    risk_url,
    rows,
)

D = Decimal
PATH = "/v1/strategy-configurations"
STRATEGY = "ema_rsi_trend"
PARAMS = {"stop_distance": "0.02", "lookback": "14"}
SECOND = timedelta(seconds=1)


class Account:
    """An account with an owner who proposes and approves through the real functions."""

    def __init__(self, engine: Engine, account: uuid.UUID | None = None) -> None:
        self.engine = engine
        self.id = account or new_account(engine)
        with engine.begin() as conn:
            self.user = conn.execute(
                text(
                    "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash) VALUES"
                    " (encode(sha256(convert_to(:e, 'UTF8')), 'hex'), decode('01', 'hex'),"
                    " decode(repeat('00', 12), 'hex'), 'not-a-real-hash') RETURNING id"
                ),
                {"e": f"{uuid.uuid4().hex}@example.invalid"},
            ).scalar_one()
        self.run(
            "INSERT INTO account_memberships (account_id, user_id, role)"
            " VALUES (:a, :u, 'account_owner')"
        )

    def run(self, sql: str, **params: Any) -> list[Any]:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "SELECT set_config('app.account_id', :a, true),"
                    " set_config('app.user_id', :u, true)"
                ),
                {"a": str(self.id), "u": str(self.user)},
            )
            result = conn.execute(text(sql), {"a": self.id, "u": self.user, **params})
            return list(result.all()) if result.returns_rows else []

    def propose(  # noqa: PLR0913 - one argument per configuration field
        self,
        allocation: str = "0.25",
        *,
        strategy: str = STRATEGY,
        pairs: tuple[str, ...] = ("BTC/USDT",),
        params: Mapping[str, str] = PARAMS,
        increasing: bool = True,
        timeframe: str = "5m",
    ) -> tuple[uuid.UUID, str]:
        digest = configuration.config_hash(
            configuration.Configuration(
                strategy, 0, pairs, D(allocation), {k: D(v) for k, v in params.items()}, timeframe
            )
        )
        ((config, _version),) = self.run(
            "SELECT * FROM strategy_config_propose(:u, :a, :s, CAST(:p AS jsonb), :pairs,"
            " CAST(:q AS numeric), :i, :h, :t)",
            s=strategy,
            p=json.dumps(dict(params)),
            pairs=list(pairs),
            q=allocation,
            i=increasing,
            h=digest,
            t=timeframe,
        )
        return config, digest

    def approve(self, proposed: tuple[uuid.UUID, str]) -> datetime:
        ((result, effective),) = self.run(
            "SELECT result, effective_at FROM strategy_config_approve(:u, :a, :c, :h, :x)",
            c=proposed[0],
            h=proposed[1],
            x="b" * 64,
        )
        assert result == "approved"
        assert isinstance(effective, datetime)
        return effective

    def in_force(self, allocation: str = "0.25", **kw: Any) -> uuid.UUID:
        """Propose, approve, and move the approval two days back (as the table owner)."""
        proposed = self.propose(allocation, **kw)
        self.approve(proposed)
        self.run(
            "UPDATE config_approvals SET approved_at = approved_at - interval '2 days',"
            " effective_at = approved_at - interval '2 days' WHERE config_id = :c",
            c=proposed[0],
        )
        return proposed[0]

    def approve_now(self, allocation: str) -> uuid.UUID:
        """A reduction: in force at once."""
        proposed = self.propose(allocation, increasing=False)
        self.approve(proposed)
        return proposed[0]


@pytest.fixture
def account(owner: Engine, platform_clear: None) -> Account:  # noqa: F811
    return Account(owner)


@pytest.fixture
def service(risk_url: str, platform_clear: None) -> Iterator[Any]:  # noqa: F811
    """``service(moment)``: a client of the service whose clock reads ``moment``."""
    opened: list[TestClient] = []

    def at(moment: datetime = NOW, **kw: Any) -> TestClient:
        engine = create_async_engine(risk_url, poolclass=NullPool)
        app = create_app(engine, TEST_KEY, environment=paper, now=lambda: moment, **kw)
        opened.append(signing_client(app, backend_options=BACKEND))
        return opened[-1].__enter__()

    yield at
    for client in opened:
        client.__exit__(None, None, None)


def ask(client: TestClient, account_id: uuid.UUID) -> dict[str, Any]:
    request_id = str(uuid.uuid4())
    answer = client.post(PATH, json={"account_id": str(account_id), "request_id": request_id})
    assert answer.status_code == 200, answer.text
    out: dict[str, Any] = answer.json()
    assert out.pop("request_id") == request_id
    return out


def versions(client: TestClient, account_id: uuid.UUID) -> list[int]:
    out = ask(client, account_id)
    assert out["invalid"] == 0
    return [c["version"] for c in out["configurations"]]


def test_the_approved_configuration_is_handed_to_the_bot(service: Any, account: Account) -> None:
    account.in_force(pairs=("ETH/USDT", "BTC/USDT"))
    assert ask(service(), account.id) == {
        "configurations": [
            {
                "strategy": STRATEGY,
                "version": 1,
                "pairs": ["BTC/USDT", "ETH/USDT"],
                "allocation": "0.25",
                "params": PARAMS,
                "timeframe": "5m",
            }
        ],
        "invalid": 0,
    }


def test_nothing_approved_is_an_empty_answer(service: Any, account: Account) -> None:
    account.propose()  # proposed, never approved
    assert ask(service(NOW + timedelta(days=30)), account.id) == {
        "configurations": [],
        "invalid": 0,
    }


def test_a_risk_increase_waits_24_hours(service: Any, account: Account) -> None:
    effective = account.approve(account.propose())
    assert versions(service(effective - SECOND), account.id) == []
    assert versions(service(effective + SECOND), account.id) == [1]


def test_a_cancelled_increase_never_takes_effect(service: Any, account: Account) -> None:
    account.in_force()
    pending = account.propose("0.5")
    effective = account.approve(pending)
    assert account.run("SELECT strategy_config_cancel(:u, :a, :c)", c=pending[0]) == [
        ("cancelled",)
    ]
    assert versions(service(effective + timedelta(days=30)), account.id) == [1]


@pytest.mark.parametrize("size", configuration.TIMEFRAMES)
def test_the_approved_candle_size_is_handed_over(service: Any, account: Account, size: str) -> None:
    account.in_force(timeframe=size)
    (found,) = ask(service(), account.id)["configurations"]
    assert found["timeframe"] == size


def test_a_withdrawn_configuration_is_no_longer_handed_over(service: Any, account: Account) -> None:
    """TD-48: cash at once and for good; with two strategies in force the other one stays."""
    account.in_force("0.5")
    current = account.approve_now("0.25")
    account.in_force(strategy="range_mean_reversion")
    clock = datetime.now(UTC) + SECOND
    before = ask(service(clock), account.id)["configurations"]
    assert [c["strategy"] for c in before] == [STRATEGY, "range_mean_reversion"]
    ((result,),) = account.run(
        "SELECT result FROM strategy_config_withdraw(:u, :a, :c, :x)", c=current, x="b" * 64
    )
    assert result == "withdrawn"
    for moment in (clock + SECOND * 5, clock + timedelta(days=30)):
        after = ask(service(moment), account.id)
        assert [c["strategy"] for c in after["configurations"]] == ["range_mean_reversion"]
        assert after["invalid"] == 0


def test_an_older_pending_increase_never_replaces_a_newer_reduction(
    service: Any, account: Account
) -> None:
    """The second review of #197, seen by the bot."""
    account.in_force("0.05")
    pending = account.approve(account.propose("0.5"))
    reduced = account.approve(account.propose("0.04", increasing=False))
    for moment in (reduced + SECOND, pending + SECOND, pending + timedelta(days=30)):
        assert versions(service(moment), account.id) == [3]


@pytest.mark.parametrize(
    "tampering",
    [
        "allocation = 0.9",
        'params = \'{"stop_distance": "0.09", "lookback": "14"}\'',
        'params = \'{"stop_distance": 0.02, "lookback": "14"}\'',
        'params = \'{"stop_distance": "wide", "lookback": "14"}\'',
        "pairs = ARRAY['BNB/USDT']",
        "strategy = 'another'",
        "timeframe = '1h'",
        "timeframe = NULL",
    ],
)
def test_a_row_that_is_not_what_was_approved_is_never_used(
    service: Any, account: Account, tampering: str
) -> None:
    config = account.in_force()
    account.run(f"UPDATE strategy_configs SET {tampering} WHERE id = :c", c=config)  # noqa: S608
    assert ask(service(), account.id) == {"configurations": [], "invalid": 1}


def test_a_changed_newest_row_never_brings_the_older_one_back(
    service: Any, account: Account
) -> None:
    account.in_force()
    newest = account.approve_now("0.2")
    assert versions(service(datetime.now(UTC) + SECOND), account.id) == [2]
    account.run("UPDATE strategy_configs SET allocation = 0.9 WHERE id = :c", c=newest)
    found = ask(service(datetime.now(UTC) + SECOND), account.id)
    assert found == {"configurations": [], "invalid": 1}


def test_a_change_during_the_decision_counts(owner: Engine, risk_url: str) -> None:  # noqa: F811
    """Version 1 passes the first decision; a reduction is approved before the one under the
    lock. The entry names a configuration that is no longer in force, so it is refused."""
    desk = Practice(owner, risk_url).start()
    account = Account(owner, desk.account)
    account.in_force()
    decided: list[bool | None] = []

    def adjust(pre: PreTrade) -> PreTrade:
        effective = pre.gate_inputs.config_effective
        decided.append(effective)
        if len(decided) == 1:
            account.approve_now("0.2")
        return replace(pre, gate_stub_pass=effective is True, stop_bounds=BOUNDS)

    engine = create_async_engine(risk_url, poolclass=NullPool)
    app = create_app(
        engine, TEST_KEY, environment=paper, limits=LIMITS, practice_filters=FILTERS, adjust=adjust
    )
    desk.client = signing_client(app)
    answer = desk.ask(strategy=STRATEGY, config_version="1")
    assert decided == [True, False]
    assert answer["decision"] == "refuse"
    assert "strategy_config_not_effective" in answer["reasons"]
    assert desk.ask(strategy=STRATEGY, config_version="2")["decision"] == "approve"


def test_another_accounts_configuration_is_never_seen(
    service: Any,
    account: Account,
    owner: Engine,  # noqa: F811
) -> None:
    account.in_force()
    other = Account(owner)
    client = service()
    assert versions(client, other.id) == []
    other.in_force("0.10", strategy="range_mean_reversion")
    assert [c["strategy"] for c in ask(client, account.id)["configurations"]] == [STRATEGY]


def test_a_disabled_account_gets_nothing(service: Any, account: Account) -> None:
    account.in_force()
    account.run("UPDATE accounts SET status = 'disabled' WHERE id = :a")
    body = {"account_id": str(account.id), "request_id": str(uuid.uuid4())}
    answer = service().post(PATH, json=body)
    assert (answer.status_code, answer.json()) == (403, {"reasons": ["account_disabled"]})


def test_the_risk_service_cannot_change_a_configuration(risk_url: str, account: Account) -> None:  # noqa: F811
    import psycopg  # noqa: PLC0415

    config = account.in_force()
    plain = risk_url.replace("postgresql+psycopg://", "postgresql://", 1)
    for sql in (
        "UPDATE strategy_configs SET allocation = 1 WHERE id = %s",
        "DELETE FROM config_approvals WHERE config_id = %s",
        "SELECT strategy_config_cancel(%s, NULL, NULL)",
        "SELECT strategy_config_withdraw(%s, NULL, NULL, NULL)",
    ):
        with (
            psycopg.connect(plain) as conn,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            conn.execute(sql, (config,))


def test_the_gate_sees_the_version_in_force(service: Any, account: Account) -> None:
    """The bot names strategy, version and pair; the gate learns whether all three are in force."""
    account.in_force()
    seen: list[PreTrade] = []

    def note(pre: PreTrade) -> PreTrade:
        seen.append(pre)
        return pre

    client = service(adjust=note)
    wrong = "strategy_config_not_effective"
    for changes, effective in (
        ({}, True),
        ({"config_version": "2"}, False),
        ({"config_version": "none"}, False),
        ({"strategy": "range_mean_reversion"}, False),
        ({"symbol": "ETH/USDT"}, False),
    ):
        asked = {"config_version": "1", "symbol": "BTC/USDT", **changes}
        answer = client.post("/v1/approvals", json=request(account.id, **asked))
        assert answer.json()["decision"] == "refuse"
        assert seen[-1].gate_inputs.config_effective is effective, changes
        assert (wrong in configuration_reasons(seen[-1])) is not effective


def configuration_reasons(pre: PreTrade) -> tuple[str, ...]:
    from riskengine.gate import evaluate  # noqa: PLC0415

    return evaluate(pre.gate, pre.gate_inputs)
