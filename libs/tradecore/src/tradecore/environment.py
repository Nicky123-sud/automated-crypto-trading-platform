"""Which trading environment this is, verified from the configuration (S2-16, #277). Pure.

:func:`verify` compares the declared mode (``TRADING_MODE``) with what is really configured and
answers ``development``, ``testnet`` or ``paper``, or ``unverified`` with reasons. Anything unset,
unknown, unreadable or inconsistent is ``unverified``; no input can produce a live mode. It never
contacts an exchange, never sees a key, and its reasons are fixed words: never a host, URL or value.

The API serves the answer (Part A); the risk service will refuse entries on it (Part B).
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal, cast
from urllib.parse import urlsplit

__all__ = [
    "MARKET_DATA_HOSTS",
    "REASONS",
    "TESTNET_HOSTS",
    "TESTNET_NAME",
    "Environment",
    "Facts",
    "Mode",
    "exchange_urls",
    "verify",
]

Mode = Literal["development", "testnet", "paper", "unverified"]
TESTNET_NAME: Final = "Binance Spot Testnet"
TESTNET_HOSTS: Final = frozenset({"testnet.binance.vision"})
MARKET_DATA_HOSTS: Final = frozenset({"data-api.binance.vision"})  # public prices; takes no order
PRODUCTION_DOMAINS: Final = ("binance.com", "binance.us")
DEVELOPMENT_DEPLOYMENTS: Final = frozenset({"local", "test"})
DECLARED: Final = frozenset({"development", "testnet", "paper"})
_URL: Final = re.compile(r"[a-z]+://\S+", re.IGNORECASE)
_BARE_HOST: Final = re.compile(r"([a-z0-9-]+\.)+[a-z]{2,}\.?(:\d+)?(/\S*)?", re.IGNORECASE)
_DOTTED: Final = re.compile(r"(?:[a-z0-9-]+\.)+[a-z0-9-]+\.?", re.IGNORECASE)
_NUMBER: Final = re.compile(r"-?\d+\.\d+")

REASONS: Final = {
    "mode_unset": "TRADING_MODE is not set",
    "mode_unknown": "TRADING_MODE is not development, testnet or paper",
    "production_host": "a production exchange host is configured",
    "exchange_host_not_allowed": "an exchange host that is not approved is configured",
    "market_data_host_unset": "no market-data host is set, so the production default would be used",
    "order_endpoint_configured": "paper trading has an exchange order endpoint configured",
    "testnet_not_configured": "no testnet exchange host is configured",
    "engine_config_unreadable": "the bot's configuration cannot be read",
    "engine_config_refused": "the bot's configuration does not pass the start guard",
    "deployment_not_development": "development is declared in a production deployment",
    "check_failed": "the check itself failed",
}


@dataclass(frozen=True)
class Facts:
    declared: str | None  # TRADING_MODE
    deployment: str  # API_ENV: local, test or production
    engine_config: Mapping[str, Any] | None  # the bot's configuration; None if unreadable
    guard_problems: Sequence[str] | None  # engine/guard's findings; None if it could not run
    exchange_urls: Sequence[str] = ()  # any other exchange URL the service is configured with


@dataclass(frozen=True)
class Environment:
    mode: Mode
    reasons: tuple[str, ...] = ()
    exchange: str | None = None

    @property
    def verified(self) -> bool:
        return self.mode != "unverified"


def _texts(config: object) -> Iterator[str]:
    """Every text value in ``config``, however deep and whatever its key."""
    if isinstance(config, Mapping):
        for value in config.values():
            yield from _texts(value)
    elif isinstance(config, list | tuple):
        for value in config:
            yield from _texts(value)
    elif isinstance(config, str):
        yield config.strip()


def exchange_urls(config: object) -> Iterator[str]:
    """Every value in ``config`` that is a URL or a bare host name: what a client would use."""
    for value in _texts(config):
        if _URL.fullmatch(value):
            yield value
        elif _BARE_HOST.fullmatch(value):
            yield f"//{value}"


def _mentioned(config: object) -> Iterator[str]:
    """Every address inside any text of ``config``, with or without a scheme. Only ever a reason
    to refuse: a comment that names the right host must not stand in for the setting."""
    for value in _texts(config):
        yield from _URL.findall(value)
        yield from (f"//{n}" for n in _DOTTED.findall(value) if not _NUMBER.fullmatch(n))


def _names_production(config: object) -> bool:
    """Does any text in ``config``, key or value, contain a production exchange host?

    Wherever and however it is written: the URL reading above needs a well-formed address."""
    if isinstance(config, Mapping):
        return any(_names_production(key) or _names_production(v) for key, v in config.items())
    if isinstance(config, list | tuple):
        return any(_names_production(value) for value in config)
    return isinstance(config, str) and any(d in config.casefold() for d in PRODUCTION_DOMAINS)


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        return ""


def _is_production(host: str) -> bool:
    """Any host of the production exchange, its futures and margin hosts included."""
    return any(host == d or host.endswith("." + d) for d in PRODUCTION_DOMAINS)


def _host_problems(hosts: Sequence[str]) -> list[str]:
    found = []
    if any(_is_production(h) for h in hosts):
        found.append("production_host")
    if any(h not in TESTNET_HOSTS | MARKET_DATA_HOSTS and not _is_production(h) for h in hosts):
        found.append("exchange_host_not_allowed")
    return found


def _paper(facts: Facts, hosts: Sequence[str]) -> list[str]:
    found = []
    if facts.engine_config is None or facts.guard_problems is None:
        found.append("engine_config_unreadable")
    elif facts.guard_problems or facts.engine_config.get("dry_run") is not True:
        found.append("engine_config_refused")
    elif not any(h in MARKET_DATA_HOSTS for h in hosts):
        found.append("market_data_host_unset")
    if any(h in TESTNET_HOSTS for h in hosts):
        found.append("order_endpoint_configured")
    return found


def _testnet(facts: Facts, hosts: Sequence[str]) -> list[str]:
    if facts.engine_config is None:
        return ["engine_config_unreadable"]
    if not any(h in TESTNET_HOSTS for h in hosts):
        return ["testnet_not_configured"]
    return ["exchange_host_not_allowed"] if any(h not in TESTNET_HOSTS for h in hosts) else []


def verify(facts: Facts) -> Environment:
    """The verified environment, or ``unverified`` with every reason found."""
    if not facts.declared:
        return Environment("unverified", ("mode_unset",))
    section = (facts.engine_config or {}).get("exchange")
    hosts = [_host(url) for url in (*exchange_urls(section), *facts.exchange_urls)]
    problems = ["production_host"] if _names_production(facts.engine_config) else []
    problems += _host_problems([*hosts, *(_host(url) for url in _mentioned(section))])
    paper, testnet = _paper(facts, hosts), _testnet(facts, hosts)
    match facts.declared:
        case "paper":
            problems += paper
        case "testnet":
            problems += testnet
        case "development":
            if facts.deployment not in DEVELOPMENT_DEPLOYMENTS:
                problems.append("deployment_not_development")
            problems += paper if paper and testnet else []
        case _:
            problems.append("mode_unknown")
    if problems:
        return Environment("unverified", tuple(dict.fromkeys(problems)))
    on_testnet = any(h in TESTNET_HOSTS for h in hosts)
    return Environment(cast("Mode", facts.declared), (), TESTNET_NAME if on_testnet else None)
