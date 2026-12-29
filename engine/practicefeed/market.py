"""The permission gate's market data, asked once for everybody (S4-28 step 2, #426; ADR-019).

A round is one public order book of 1,000 levels per approved pair and one ``exchangeInfo`` for all
of them, from Binance's public market-data host, without a key. ``riskengine.market`` decides on it.

- **One round for all feeds.** A feed asks only after it claimed the round in ``market_rounds``;
  the others skip it.
- **A round is a whole.** One request without a usable answer makes the round unhealthy for every
  pair, and a pair without a usable book has none. The round before it is not kept.
- **Told to slow down, everybody stops.** On 429 or 418 nothing is stored and no feed asks again
  until the time the exchange names, also after a restart. After 30 seconds the inputs are too old
  and entries are refused. No other host is tried: a ban would also reach the bot's exits, which
  use the same address.
- **The order rules (TD-69).** The same ``exchangeInfo`` answer holds each pair's price step,
  quantity step and minimums. They are stored for ``riskengine.exchange_rules``, which compares
  them with ours. A value that is missing or malformed is stored as missing. Without an answer
  nothing is stored, and what is stored grows too old.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Final
from urllib.parse import quote, urlencode

import structlog
from riskengine.contracts import PAIRS
from riskengine.exchange_rules import Published, write_rules
from riskengine.market import Book, Round, write_round
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from engine.recorder.binance_public import REST_BASE_URL

__all__ = [
    "Answer",
    "Market",
    "RateLimitedError",
    "book_from",
    "fetch",
    "rules_from",
    "trading_from",
]

LEVELS: Final = 1000
GAP_SECONDS: Final = 9  # just under the feed's 10: a round that is a little early still counts
HTTP_TIMEOUT_SECONDS: Final = 5
MAX_ANSWER_BYTES: Final = 1 << 20  # a book of 1,000 levels is about 70 KB
MIN_WAIT_SECONDS: Final = 60
MAX_WAIT_SECONDS: Final = 3 * 86_400  # the longest ban Binance documents
NAMES: Final = {pair.replace("/", ""): pair for pair in PAIRS}

log = structlog.get_logger("practicefeed")


class RateLimitedError(Exception):
    """The exchange asks for silence (429), or answers no more because it was ignored (418)."""

    def __init__(self, wait_seconds: int) -> None:
        super().__init__(f"rate limited for {wait_seconds} s")
        self.wait_seconds = wait_seconds


@dataclass(frozen=True)
class Answer:
    body: bytes
    weight: int | None  # request units this address used in the last minute, as the exchange counts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _whole(header: str | None) -> int | None:
    return int(header) if header is not None and header.isascii() and header.isdigit() else None


def fetch(url: str) -> Answer:
    """GET without a key and without following a redirect. No answer raises ``OSError`` or
    ``ValueError``; a request to slow down raises :class:`RateLimitedError`."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(url, timeout=HTTP_TIMEOUT_SECONDS) as answer:
            body = bytes(answer.read(MAX_ANSWER_BYTES + 1))
            weight = _whole(answer.headers.get("X-MBX-USED-WEIGHT-1M"))
    except urllib.error.HTTPError as error:
        if error.code in {418, 429}:
            asked = _whole(error.headers.get("Retry-After")) or 0
            wait = min(max(asked, MIN_WAIT_SECONDS), MAX_WAIT_SECONDS)
            raise RateLimitedError(wait) from None
        raise
    except http.client.HTTPException as error:
        raise OSError(type(error).__name__) from None
    if len(body) > MAX_ANSWER_BYTES:
        raise ValueError("the answer is too large")
    return Answer(body, weight)


def book_from(raw: bytes) -> Book:
    """The book of one ``depth`` answer; anything unexpected in it raises ``ValueError``."""
    found = json.loads(raw)
    if not isinstance(found, dict):
        raise ValueError("depth: an object was expected")
    return Book.parse(found.get("bids"), found.get("asks"))


def trading_from(raw: bytes) -> dict[str, bool]:
    """Whether each approved pair is ``TRADING``, from one ``exchangeInfo`` answer. An answer that
    does not name every pair exactly once raises ``ValueError``."""
    found = json.loads(raw)
    rows = found.get("symbols") if isinstance(found, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("exchangeInfo: a list of pairs was expected")
    if sorted(str(row.get("symbol")) for row in rows) != sorted(NAMES):
        raise ValueError("exchangeInfo: exactly the approved pairs were expected")
    return {NAMES[row["symbol"]]: row.get("status") == "TRADING" for row in rows}


def rules_from(raw: bytes, at: datetime) -> dict[str, Published]:
    """The order rules of each approved pair, from an ``exchangeInfo`` answer that
    :func:`trading_from` accepts."""
    return {
        NAMES[row["symbol"]]: Published(
            at,
            tick_size=_rule(row, "PRICE_FILTER", "tickSize"),
            step_size=_rule(row, "LOT_SIZE", "stepSize"),
            min_qty=_rule(row, "LOT_SIZE", "minQty"),
            min_notional=_rule(row, "NOTIONAL", "minNotional"),
        )
        for row in json.loads(raw)["symbols"]
    }


def _rule(row: Mapping[str, object], kind: str, name: str) -> Decimal | None:
    """One positive value, or ``None`` if the answer does not say exactly one."""
    filters = row.get("filters")
    if not isinstance(filters, list):
        return None
    found = [one for one in filters if isinstance(one, dict) and one.get("filterType") == kind]
    value = found[0].get(name) if len(found) == 1 else None
    if not isinstance(value, str):  # a JSON number would be a float
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() and number > 0 else None


@dataclass(frozen=True)
class _Asked:
    rounds: Sequence[Round] = ()
    rules: Mapping[str, Published] = field(default_factory=dict)
    weight: int = 0  # the most request units used
    wait: int | None = None  # seconds of silence, if any answer asked for that


@dataclass
class Market:
    engine: AsyncEngine
    base: str = REST_BASE_URL
    get: Callable[[str], Answer] = fetch
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    gap_seconds: int = GAP_SECONDS

    async def quiet(self) -> bool:
        """Whether the exchange asked for a silence that is not over."""
        async with self.engine.connect() as conn:
            found = await conn.execute(
                text("SELECT quiet_until > clock_timestamp() FROM market_rounds")
            )
            return bool(found.scalar_one())

    async def silence(self, wait_seconds: int) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE market_rounds SET quiet_until ="
                    " greatest(quiet_until, clock_timestamp() + make_interval(secs => :wait))"
                ),
                {"wait": wait_seconds},
            )

    async def _claim(self) -> bool:
        """Take this round, unless another feed did or the exchange asked for silence. A claim from
        the future (the database's clock was moved back) never blocks."""
        async with self.engine.begin() as conn:
            found = await conn.execute(
                text(
                    "UPDATE market_rounds SET claimed_at = clock_timestamp()"
                    " WHERE quiet_until <= clock_timestamp()"
                    " AND (claimed_at <= clock_timestamp() - make_interval(secs => :gap)"
                    "  OR claimed_at > clock_timestamp()) RETURNING only_row"
                ),
                {"gap": self.gap_seconds},
            )
            return found.scalar_one_or_none() is not None

    async def round(self, *, priced: bool) -> bool:
        """Ask and store, if it is this feed's turn. ``priced`` says whether the prices of the same
        tick were answered for every pair. Returns whether a round was stored."""
        if not await self._claim():
            return False
        at = self.now()
        asked = await self._ask(at, priced=priced)
        if asked.wait is not None:
            log.warning("market_round_rate_limited", wait_seconds=asked.wait)
            await self.silence(asked.wait)
            return False
        async with self.engine.begin() as conn:
            await write_round(conn, asked.rounds)
            await write_rules(conn, asked.rules)
            await conn.execute(
                text(
                    "UPDATE market_rounds SET peak_day = (now() AT TIME ZONE 'UTC')::date,"
                    " peak_weight = CASE WHEN peak_day = (now() AT TIME ZONE 'UTC')::date"
                    " THEN greatest(peak_weight, :w) ELSE :w END"
                ),
                {"w": asked.weight},
            )
        healthy = all(one.answered and one.trading for one in asked.rounds)
        (log.info if healthy else log.warning)("market_round", healthy=healthy, weight=asked.weight)
        return True

    async def _ask(self, at: datetime, *, priced: bool) -> _Asked:
        """All requests at the same time."""
        symbols = json.dumps(list(NAMES), separators=(",", ":"))
        status = f"exchangeInfo?symbols={quote(symbols)}&showPermissionSets=false"
        paths = {
            pair: f"depth?{urlencode({'symbol': name, 'limit': LEVELS})}"
            for name, pair in NAMES.items()
        }
        answers = await asyncio.gather(
            *(
                asyncio.to_thread(self.get, f"{self.base}/api/v3/{path}")
                for path in (*paths.values(), status)
            ),
            return_exceptions=True,
        )
        waits = [a.wait_seconds for a in answers if isinstance(a, RateLimitedError)]
        if waits:
            return _Asked(wait=max(waits))
        trading = _parsed(answers[-1], trading_from, "exchangeInfo")
        rules: Mapping[str, Published] = {}
        if trading is not None and isinstance(answers[-1], Answer):
            rules = rules_from(answers[-1].body, at)
        books = {
            pair: _parsed(answer, book_from, pair)
            for pair, answer in zip(paths, answers[:-1], strict=True)
        }
        answered = priced and trading is not None and None not in books.values()
        states: Mapping[str, bool] = trading or {}
        rounds = [
            Round(pair, at, answered, states.get(pair, False), book) for pair, book in books.items()
        ]
        weights = [a.weight for a in answers if isinstance(a, Answer) and a.weight is not None]
        return _Asked(rounds, rules, max(weights, default=0))


def _parsed[T](answer: Answer | BaseException, parse: Callable[[bytes], T], what: str) -> T | None:
    """What the answer says, or ``None`` (logged) if there is none or it cannot be used."""
    try:
        if isinstance(answer, BaseException):
            raise answer
        return parse(answer.body)
    except (OSError, ValueError) as exc:
        log.warning("market_answer_unusable", asked=what, error_type=type(exc).__name__)
        return None
