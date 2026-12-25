"""S4-23 (#328): the approved configuration without a database."""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from risk_signing import TEST_KEY
from riskengine import auth
from riskengine.app import MAX_BODY_BYTES, create_app
from riskengine.checks import ExposureCaps, PreTrade
from riskengine.configuration import Configuration, InForce, _parse, applied, config_hash
from riskengine.contracts import ApprovalRequest

from tradeapi.strategies import classify

D = Decimal
PATH = "/v1/strategy-configurations"
FOUND = Configuration(
    "trend_ema_rsi",
    3,
    ("BTC/USDT", "ETH/USDT"),
    D("0.5"),
    {"ema_fast": D(12), "atr_mult": D("2")},
    "1h",
)
CAPS = PreTrade(caps=ExposureCaps(D("0.30"), D("0.60")))


def asked(**changes: Any) -> ApprovalRequest:
    fields = {
        "request_id": str(uuid.uuid4()),
        "account_id": str(uuid.uuid4()),
        "strategy": "trend_ema_rsi",
        "config_version": "3",
        "symbol": "BTC/USDT",
        "side": "buy",
        "entry_price": "100.00",
        "stop_price": "98.00",
        "signal_ts": "2026-12-25T00:00:00+00:00",
    }
    return ApprovalRequest.model_validate(fields | changes)


numbers = st.decimals("-1000000", "1000000", places=6)


@given(
    allocation=st.decimals("0.0001", "1", places=4),
    params=st.dictionaries(st.from_regex(r"[a-z][a-z0-9]{0,5}", fullmatch=True), numbers),
    pairs=st.lists(st.sampled_from(classify.PAIRS), min_size=1, unique=True),
    timeframe=st.none() | st.sampled_from(classify.TIMEFRAMES),
)
def test_the_hash_is_the_one_the_owner_approved(
    allocation: Decimal, params: dict[str, Decimal], pairs: list[str], timeframe: str | None
) -> None:
    proposed = classify.ConfigContent(tuple(sorted(pairs)), allocation, params, timeframe)
    found = Configuration("trend_ema_rsi", 1, tuple(pairs), allocation, params, timeframe)
    assert found.candle_size == proposed.candle_size
    assert config_hash(found) == classify.config_hash("trend_ema_rsi", proposed)


def row(**changes: Any) -> Any:
    fields: dict[str, Any] = {
        "strategy": FOUND.strategy,
        "version": FOUND.version,
        "pairs": list(FOUND.pairs),
        "allocation": FOUND.allocation,
        "params": {k: str(v) for k, v in FOUND.params.items()},
        "timeframe": FOUND.timeframe,
        "config_hash": config_hash(FOUND),
    }
    return SimpleNamespace(**(fields | changes))


def test_a_row_is_read_exactly() -> None:
    assert _parse(row()) == FOUND


def test_an_approval_from_before_candle_sizes_is_read_as_5m() -> None:
    old = replace(FOUND, timeframe=None)
    found = _parse(row(timeframe=None, config_hash=config_hash(old)))
    assert found == old and found.candle_size == "5m"
    # Naming the size afterwards, or taking it away, is not what was approved.
    assert _parse(row(timeframe="5m", config_hash=config_hash(old))) is None
    assert _parse(row(timeframe=None)) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"pairs": []},
        {"pairs": ["DOGE/USDT"]},
        {"allocation": D(0)},
        {"allocation": D("1.01")},
        {"params": {"ema_fast": 12, "atr_mult": "2"}},
        {"params": {"ema_fast": "twelve", "atr_mult": "2"}},
        {"params": {"ema_fast": "NaN", "atr_mult": "2"}},
        {"timeframe": "4h"},
        {"timeframe": "1m", "config_hash": config_hash(replace(FOUND, timeframe="1m"))},
        {"config_hash": "0" * 64},
    ],
)
def test_an_invalid_or_changed_row_is_never_used(changes: dict[str, Any]) -> None:
    assert _parse(row(**changes)) is None


@pytest.mark.parametrize(
    ("changes", "effective"),
    [
        ({}, True),
        ({"config_version": "2"}, False),
        ({"strategy": "range_mean_reversion"}, False),
        ({"symbol": "BNB/USDT"}, False),
    ],
)
def test_a_request_must_name_what_is_in_force(changes: dict[str, Any], effective: bool) -> None:
    pre = applied(CAPS, asked(**changes), InForce((FOUND,)))
    assert pre.gate_inputs.config_effective is effective


@pytest.mark.parametrize(
    ("allocation", "pair", "total"),
    [("0.1", "0.1", "0.1"), ("0.5", "0.30", "0.5"), ("1", "0.30", "0.60")],
)
def test_the_allocation_only_lowers_the_caps(allocation: str, pair: str, total: str) -> None:
    found = replace(FOUND, allocation=D(allocation))
    caps = applied(CAPS, asked(), InForce((found,))).caps
    assert caps == ExposureCaps(D(pair), D(total))
    assert applied(PreTrade(), asked(), InForce((found,))).caps is None  # never adds a cap


def post(raw: bytes, *, key: bytes = TEST_KEY) -> tuple[int, Any]:
    app = create_app(None, TEST_KEY)
    headers = auth.signed_headers(key, "POST", PATH, raw)
    with TestClient(app) as client:
        answer = client.post(PATH, content=raw, headers=headers)
    expected = auth.response_signature(
        TEST_KEY, PATH, headers[auth.SIGNATURE_HEADER], answer.content
    )
    assert answer.headers[auth.RESPONSE_SIGNATURE_HEADER] == expected
    return answer.status_code, answer.json()


def test_every_refusal_is_signed_and_names_no_configuration() -> None:
    body = json.dumps({"account_id": str(uuid.uuid4()), "request_id": str(uuid.uuid4())}).encode()
    assert post(body, key=b"x" * 40) == (401, {"reasons": ["unauthenticated"]})
    assert post(b"{}") == (400, {"reasons": ["invalid_request", "malformed_body"]})
    assert post(b"x" * (MAX_BODY_BYTES + 1)) == (413, {"reasons": ["body_too_large"]})
    assert post(body) == (503, {"reasons": ["internal_error"]})  # no database
