"""S2-16 (#277): only a declared mode that the configuration proves is ever verified."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from engine.guard.validate_config import problems
from hypothesis import given
from hypothesis import strategies as st

from tradecore.environment import REASONS, TESTNET_NAME, Environment, Facts, exchange_urls, verify

ROOT = Path(__file__).resolve().parents[3]
PAPER: dict[str, Any] = json.loads((ROOT / "engine/config/config.dry-run.json").read_text())
TESTNET_URL = "https://testnet.binance.vision/api"


def with_url(url: str | None) -> dict[str, Any]:
    config = copy.deepcopy(PAPER)
    config["exchange"]["ccxt_config"] = {"urls": {"api": {"public": url}}} if url else {}
    return config


def check(
    declared: str | None, config: dict[str, Any] | None = PAPER, deployment: str = "production"
) -> Environment:
    return verify(Facts(declared, deployment, config, None if config is None else problems(config)))


def test_the_repositorys_own_bot_configuration_is_paper_trading() -> None:
    assert check("paper") == Environment("paper")
    assert check("development", deployment="local") == Environment("development")
    assert check("paper").verified


def test_a_testnet_configuration_verifies_as_testnet_only() -> None:
    config = with_url(TESTNET_URL)
    assert check("testnet", config) == Environment("testnet", (), TESTNET_NAME)
    assert check("development", config, "test").exchange == TESTNET_NAME
    assert check("paper", config).reasons == (
        "market_data_host_unset",
        "order_endpoint_configured",
    )
    assert check("testnet").reasons == ("testnet_not_configured",)


@pytest.mark.parametrize("declared", ["live", "production", "Paper", " paper", "unverified", "x"])
def test_any_other_mode_is_unverified(declared: str) -> None:
    assert check(declared).reasons == ("mode_unknown",)


@pytest.mark.parametrize("declared", [None, ""])
def test_no_mode_is_unverified(declared: str | None) -> None:
    assert check(declared) == Environment("unverified", ("mode_unset",))


@pytest.mark.parametrize("declared", ["development", "testnet", "paper"])
@pytest.mark.parametrize(
    "host",
    [
        "api.binance.com",
        "api3.binance.com",
        "fapi.binance.com",
        "API.BINANCE.COM.",
        "api.binance.us",
    ],
)
@pytest.mark.parametrize("form", ["https://{}/api/v3", "wss://{}:9443", "{}", "{}:443/x"])
def test_a_production_host_anywhere_is_unverified(declared: str, host: str, form: str) -> None:
    config = copy.deepcopy(PAPER)
    config["exchange"]["ccxt_config"]["options"]["deep"] = [{"any": form.format(host)}]
    found = check(declared, config, "local")
    assert not found.verified and "production_host" in found.reasons
    other = verify(Facts(declared, "local", PAPER, [], [f"https://{host}"]))
    assert "production_host" in other.reasons


@pytest.mark.parametrize("declared", ["development", "testnet", "paper"])
@pytest.mark.parametrize(
    "extra",
    [
        {"exchange": {"deep": ["go https://api.binance.com"]}},
        {"exchange": {"deep": "https:api.binance.com"}},
        {"exchange": {"deep": "//api.binance.com"}},
        {"exchange": {"deep": "api.binance.com?x=1"}},
        {"exchange": {"API.Binance.com": 1}},
        {"webhook": {"url": "https://api.binance.us/hook"}},
        {"api.binance.com": None},
    ],
)
def test_a_production_host_in_any_text_is_unverified(declared: str, extra: dict[str, Any]) -> None:
    config = PAPER | extra
    if "exchange" in extra:
        config["exchange"] = PAPER["exchange"] | extra["exchange"]
    assert "production_host" in check(declared, config, "local").reasons


@pytest.mark.parametrize("url", ["1.2.3.4:443", "go https://x.example", "//x.example", "x.io?a=1"])
def test_an_address_in_any_form_in_the_exchange_section_is_unverified(url: str) -> None:
    config = with_url("https://data-api.binance.vision/api/v3")
    config["exchange"]["extra"] = url
    assert "exchange_host_not_allowed" in check("paper", config).reasons


@pytest.mark.parametrize(
    "url", ["https://testnet.binance.vision.evil.example", "https://binance.com.evil", "http://[x"]
)
def test_a_host_that_is_not_approved_is_unverified(url: str) -> None:
    config = with_url("https://data-api.binance.vision/api/v3")
    config["exchange"]["extra"] = url
    for mode in ("paper", "testnet"):
        assert "exchange_host_not_allowed" in check(mode, config).reasons


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"dry_run": False}, "engine_config_refused"),
        ({"dry_run": "true"}, "engine_config_refused"),
        ({"force_entry_enable": True}, "engine_config_refused"),
        ({"exchange": None}, "engine_config_refused"),
    ],
)
def test_a_configuration_the_start_guard_refuses_is_unverified(
    change: dict[str, Any], reason: str
) -> None:
    assert check("paper", PAPER | change).reasons == (reason,)
    assert reason in check("development", PAPER | change, "local").reasons


def test_the_exchanges_default_host_is_not_accepted_in_silence() -> None:
    """Without a market-data host Freqtrade would use the production one."""
    config = with_url(None)
    assert "data-api.binance.vision" in config["exchange"]["$comment"]  # words are no setting
    assert check("paper", config).reasons == ("market_data_host_unset",)


def test_an_unreadable_configuration_is_unverified() -> None:
    for mode in ("paper", "testnet"):
        assert check(mode, None).reasons == ("engine_config_unreadable",)
    assert verify(Facts("paper", "local", PAPER, None)).reasons == ("engine_config_unreadable",)


def test_development_never_verifies_in_a_production_deployment() -> None:
    assert check("development").reasons == ("deployment_not_development",)


JSON = st.recursive(
    st.none() | st.booleans() | st.text(max_size=20) | st.sampled_from([TESTNET_URL, "api.x.com"]),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=5), inner),
    max_leaves=10,
)


@given(
    declared=st.none()
    | st.text(max_size=12)
    | st.sampled_from(["paper", "testnet", "development"]),
    deployment=st.sampled_from(["local", "test", "production", "x"]),
    dry_run=st.sampled_from([True, False, None, "true"]),
    exchange=JSON | st.just(PAPER["exchange"]),
    guard=st.none() | st.lists(st.just("a finding"), max_size=1),
)
def test_nothing_verifies_without_every_check(
    declared: str | None, deployment: str, dry_run: Any, exchange: Any, guard: list[str] | None
) -> None:
    config = {"dry_run": dry_run, "exchange": exchange}
    found = verify(Facts(declared, deployment, config, guard))
    assert found.verified is (not found.reasons)
    assert set(found.reasons) <= set(REASONS)
    if found.verified:
        assert found.mode == declared
        assert found.mode in {"development", "testnet", "paper"}
        hosts = " ".join(exchange_urls(exchange))
        assert "testnet.binance.vision" in hosts or (dry_run is True and guard == [])
