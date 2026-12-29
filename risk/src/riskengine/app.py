"""The risk service (S4-02, ADR-003): one endpoint, fail closed everywhere.

- ``POST /v1/approvals``: validates the request against contract v1, reads the persistent halt
  (S4-07a; unreadable means refuse), the UTC day (S4-05: it first records that earlier days'
  pauses ended, then reads the start-of-day snapshot and today's pause) and the capital state
  (S4-03), runs the pipeline (which refuses everything until S4-04), records a daily-loss pause
  when the decision asks for one, records the decision in ``risk_approvals`` and answers it.
  An invalid body is a refusal with its reasons (recorded when the request names a valid account
  and request id; otherwise it cannot belong to an account and is only logged). A pipeline error
  is a refusal. If the decision cannot be recorded, the answer is 503 with a refusal body.
- ``POST /v1/halt-check`` (S4-09, TD-21; A1.3 option A, approved by the owner, 14 Dec 2026
  13:11 UTC; options B and C rejected): a read-only
  check the engine makes immediately before sending an entry. Body ``{"account_id": "<canonical
  uuid>", "request_id": "<canonical non-nil uuid>"}`` (TD-36: a fresh id per check), signed exactly
  like an approval (TD-17 headers and window, the TD-18 body limit before the signature). Answers
  200 ``{"halted": false, "reasons": [], "request_id": "<the same id>"}``; 200 ``{"halted": true,
  "reasons": ["platform_halt:L2", "account_halt:L1"], "request_id": "<the same id>"}`` (fixed words
  and the level only; the echo is inside the signed body); 503
  ``{"halted": true, "reasons": ["halt_unknown"]}`` when the halt cannot be read; 401
  ``unauthenticated``, 400 ``invalid_request``, 413 ``body_too_large``, each with ``halted: true``.
  It records nothing and never approves; a replay inside the window only reads the halt again.
  The owner's seven requirements: it reuses ``read_halt``; it never modifies halt state; answers
  are authenticated and bound to their request (F1 below); an unavailable, invalid or
  unverifiable answer rejects the entry (client side); the late check runs in
  ``confirm_trade_entry``; it records no approval row; the risk service stays the only halt
  authority.

- ``POST /v1/practice/fills`` (ADR-017): the bot reports one filled simulated order of a practice
  account, signed like an approval. 200 ``{"recorded": true, "result": "recorded" | "duplicate"}``;
  409 ``{"recorded": false, "reasons": ["<why>"]}`` when the books refuse it (the account is then
  halted at L2); 403 ``not_a_practice_account`` for any other account; 400, 401, 403, 413 and 503
  as above, always ``recorded: false``. It can never approve an entry.
- ``POST /v1/practice/orders`` (S4-22): the bot's complete list of open simulated orders, with the
  same rules and answers. An order missing from the list has closed.
- ``POST /v1/practice/closed-orders`` (TD-51): one exit order that closed without a fill, with the
  same rules and answers. It may have come and gone between two lists.
- ``POST /v1/practice/signals`` (S4-26): one entry signal of the bot and what became of it, with the
  same rules and answers, except that it never halts. It decides nothing.
- ``POST /v1/practice/unused-approvals`` (TD-75): the bot will not use the answer to one approval
  request, seen or not. That request is then never approved, and an approval already recorded no
  longer counts as exposure. 409 ``in_use`` if an order or a fill names it. It never halts and can
  only free room that nothing can fill.

S4-09 F1: every answer of every endpoint, refusals and errors included, carries
``X-Risk-Response-Signature`` (:func:`riskengine.auth.response_signature`, current key, bound to
the request's own ``X-Risk-Signature``). Contract v1, additive header.
- ``POST /v1/strategy-configurations`` (S4-23, ADR-018): the owner-approved strategy configurations
  in force for the account (:mod:`riskengine.configuration`), so the bot runs exactly those. The
  body, signature and refusals are the halt check's. 200 ``{"request_id": "<the same id>",
  "configurations": [{"strategy", "version", "pairs", "allocation", "params", "timeframe"}],
  "invalid": 0}``, numbers as Decimal strings; any other status carries only ``reasons``. Read-only,
  never logged.
- ``GET /health``: the process is up (the compose health check). ``GET /ready``: the database
  answers.

TD-17: every approval request must be signed with ``RISK_SERVICE_KEY`` (:mod:`riskengine.auth`);
an unsigned, wrongly signed or stale request is answered 401 with a refusal body and records
nothing. The service does not start without the key. ``/health`` and ``/ready`` stay open.
TD-20: during a rotation the previous key (``RISK_SERVICE_KEY_PREVIOUS``) is accepted too, and
counted as ``previous_key``.

TD-18: the body is never read past :data:`MAX_BODY_BYTES`, **before** the signature is checked.
A ``Content-Length`` over the limit is refused without reading; without one (chunked), or with
a false one, the stream is read in chunks and abandoned once the limit is passed. Either way the
answer is 413 ``body_too_large`` and nothing is recorded. The service holds at most the limit
plus one transport chunk.

TD-30: the contract accepts only its documented notations (:mod:`riskengine.contracts`). A body
with a duplicate key, at any depth, is ``malformed_body``. TD-34: a body nested deeply enough to
exhaust the JSON parser's recursion limit is ``malformed_body`` too. Within ``MAX_BODY_BYTES`` this
happens on CPython builds with a lower C recursion limit (Windows): the ``RecursionError`` is
caught with the ``ValueError``, so such a body is refused like any other malformed one instead of
reaching the catch-all (503 ``internal_error``).

TD-19: a refusal never carries an ``approval_id``, so a caller can never act on one; only an
``approve`` answer does. The log line keeps the recorded row's id for an investigation.

Internal network only: compose publishes no port. Nothing here logs a request body; log lines
carry ids, the decision, reasons and the latency.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import time
from bisect import bisect_left
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from riskengine import (
    auth,
    configuration,
    evidence,
    exchange_rules,
    losses,
    market,
    monitor,
    notify,
    practice,
)
from riskengine.capital import read_capital
from riskengine.checks import PreTrade
from riskengine.contracts import (
    PAIRS,
    ApprovalRequest,
    ApprovalResponse,
    PracticeClosedOrder,
    PracticeFill,
    PracticeHeartbeat,
    PracticeOrders,
    PracticeReport,
    PracticeSignal,
    PracticeUnusedApproval,
    canonical_uuid,
    unique_keys,
)
from riskengine.daily_loss import Daily, expire_pauses, pause, read_daily
from riskengine.environment import UNSET, environment_from_env
from riskengine.equity import utc
from riskengine.gate import GateConfig
from riskengine.halt import Halt, account_active, read_halt
from riskengine.limits import (
    CEILINGS,
    Limits,
    Values,
    limits_from_env,
    pre_trade,
    read_account_values,
    strictest,
)
from riskengine.pipeline import GATE_STAGE, HALT_UNKNOWN, Capital, Decision, decide_safely
from riskengine.reconciliation import Reconciliation, read_reconciliation
from riskengine.snapshots import newest_equity, older_than_fill
from riskengine.store import record
from tradecore.environment import Environment
from tradecore.money import SymbolRules

__all__ = ["LATENCY_BUCKETS_MS", "create_app", "create_app_from_env"]

INVALID_REQUEST: Final = "invalid_request"
UNRECORDED: Final = "decision_not_recorded"
INTERNAL_ERROR: Final = "internal_error"
UNAUTHENTICATED: Final = "unauthenticated"
ACCOUNT_MISMATCH: Final = "account_mismatch"  # TD-33: a key used for another account
ACCOUNT_DISABLED: Final = "account_disabled"  # TD-33: a key whose account the owner disabled
BODY_TOO_LARGE: Final = "body_too_large"
NOT_PRACTICE: Final = "not_a_practice_account"  # ADR-017: only a simulated account has books
MAX_BODY_BYTES: Final = 16_384
LATENCY_BUCKETS_MS: Final = (5, 10, 25, 50, 100, 250, 500, 1000)

log = structlog.get_logger("riskengine")


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(stream=sys.stdout, level=level, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
    )


def _refusal(reasons: list[str], status: int = 200) -> JSONResponse:
    body = ApprovalResponse(decision="refuse", reasons=reasons)
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


def _uuid(value: object) -> UUID | None:
    """The contract's own rule (TD-30): only a canonical id names a row, never another notation."""
    return canonical_uuid(value)


def _safe_fields(raw: Mapping[str, Any]) -> dict[str, object]:
    """What an invalid request may record: only values that pass their own allow-list."""
    fields: dict[str, object] = {}
    if raw.get("symbol") in PAIRS:
        fields["symbol"] = raw["symbol"]
    if raw.get("side") in ("buy", "sell"):
        fields["side"] = raw["side"]
    return fields


def _reasons(error: ValidationError) -> list[str]:
    fields = sorted({str(e["loc"][0]) for e in error.errors() if e["loc"]})
    return [INVALID_REQUEST] + [f"invalid:{name}" for name in fields]


class Latency:
    """A latency histogram (ms buckets), logged with every decision."""

    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()

    def observe(self, started_ns: int) -> tuple[int, str]:
        elapsed_ms = (time.perf_counter_ns() - started_ns) // 1_000_000
        index = bisect_left(LATENCY_BUCKETS_MS, elapsed_ms)
        bucket = (
            f"le_{LATENCY_BUCKETS_MS[index]}ms" if index < len(LATENCY_BUCKETS_MS) else "gt_1000ms"
        )
        self.counts[bucket] += 1
        return elapsed_ms, bucket


async def _bounded_body(request: Request, limit: int) -> bytes | None:
    """The body, or None as soon as it is known to exceed ``limit`` (TD-18).

    ``Content-Length`` over the limit is refused without reading a byte; the stream is then read
    in chunks and abandoned once the total passes the limit, whatever the header said."""
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > limit):
        return None
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def _watching(
    engine: AsyncEngine | None,
    filters: Mapping[str, SymbolRules],
    channel: notify.Channel | None,
) -> Callable[[FastAPI], contextlib.AbstractAsyncContextManager[None]]:
    """S6-16: the monitor runs from the service's start to its end."""

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if engine is None:
            yield
            return
        rounds = asyncio.create_task(monitor.Monitor(engine, filters, channel).run())
        yield
        rounds.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await rounds

    return lifespan


def create_app(  # noqa: PLR0913 - the database, the keys and the test clocks
    engine: AsyncEngine | None,
    key: bytes,
    *,
    previous_key: bytes | None = None,
    key_map: Mapping[str, auth.CallerKey] | None = None,
    clock: Callable[[], int] = auth.unix_seconds,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    limits: Limits | None = None,
    practice_filters: Mapping[str, SymbolRules] | None = None,
    environment: Callable[[], Environment] = lambda: UNSET,
    gate: GateConfig | None = GateConfig(),  # noqa: B008 - frozen: nothing approved
    adjust: Callable[[PreTrade], PreTrade] | None = None,
    since: datetime | None = None,
    watch: bool = False,
    channel: notify.Channel | None = None,
    deployed: evidence.Deployed | None = None,
) -> FastAPI:
    """The service. ``key`` is the caller-authentication key (TD-17); ``limits`` are the approved
    limits (S4-04 Part B; ``None``: every entry is refused) and ``practice_filters`` the exchange
    filters of practice orders (ADR-017). ``environment`` is read for every decision (S2-16;
    without it every entry is refused: unverified). ``gate`` holds the permission gate's approved
    thresholds; the production factory passes none until the owner approves them (#64).
    ``clock`` (authentication), ``now`` (the UTC day, equity freshness) and ``adjust`` (the
    pre-trade inputs, to reach checks behind a gate that has no approved threshold) are for tests:
    :func:`create_app_from_env` passes none of them, and a test checks that.
    ``since`` is when this service started: only a reconciliation
    that succeeded later counts (S6-14). ``None``, for tests, counts any fresh one. ``watch`` runs
    the monitor of the practice bots (S6-16) for as long as the service runs; ``channel`` also sends
    its alerts outside. ``deployed`` is the strategy code the bot runs, as this service sees it
    (S4-28); without it no strategy test counts."""
    if len(key) < auth.MIN_KEY_LENGTH:
        raise auth.ServiceKeyError(f"the service key must be at least {auth.MIN_KEY_LENGTH} bytes")
    if previous_key is not None and (
        len(previous_key) < auth.MIN_KEY_LENGTH or previous_key == key
    ):
        raise auth.ServiceKeyError("the previous key must be long enough and differ from the key")
    app = FastAPI(
        title="riskengine",
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        lifespan=_watching(engine, practice_filters or {}, channel) if watch else None,
    )
    latency = Latency()
    app.state.latency = latency
    app.state.auth_failures = Counter()
    app.state.previous_key_uses = 0
    app.state.too_large = 0

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready() -> JSONResponse:
        try:
            if engine is None:
                raise RuntimeError("no database configured")
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as exc:
            log.warning("not_ready", error_type=type(exc).__name__)
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    keys = _Keys(key, previous_key, clock, key_map)

    @app.post("/v1/approvals")
    async def approvals(request: Request) -> JSONResponse:
        return _signed(await _approvals(request), request, key)

    async def _approvals(request: Request) -> JSONResponse:
        started = time.perf_counter_ns()
        try:
            body = await _bounded_body(request, MAX_BODY_BYTES)
            if body is None:  # TD-18: before the signature, so no caller can make us buffer more
                app.state.too_large += 1
                log.warning("approval_body_too_large", refusals=app.state.too_large)
                return _refusal([INVALID_REQUEST, BODY_TOO_LARGE], status=413)
            incoming = auth.Incoming(request.method, request.url.path, request.headers, body)
            failure, used_previous = _authenticate(keys, incoming, request)
            if used_previous:  # TD-20: counted so a rotation can be seen to finish
                app.state.previous_key_uses += 1
                log.info("approval_previous_key", previous_key=app.state.previous_key_uses)
            if failure is not None:
                app.state.auth_failures[failure] += 1
                log.warning(
                    "approval_unauthenticated",
                    reason=failure,
                    failures=dict(app.state.auth_failures),
                )
                return _refusal([UNAUTHENTICATED], status=401)
            code = None if deployed is None else deployed.for_one_request()  # read once
            return await _approve(
                body,
                engine,
                latency,
                started,
                lambda: utc(now()),
                caller=_caller(request),
                inputs=_Inputs(limits, practice_filters or {}, adjust, since, gate, code),
                environment=environment(),
                failures=app.state.auth_failures,
            )
        except Exception as exc:
            log.error("approval_internal_error", error_type=type(exc).__name__)
            return _refusal([INTERNAL_ERROR], status=503)

    @app.post("/v1/halt-check")
    async def halt_check(request: Request) -> JSONResponse:
        answer = await _halt_check(request, app.state, keys, engine)
        return _signed(answer, request, key)

    @app.post("/v1/strategy-configurations")
    async def strategy_configurations(request: Request) -> JSONResponse:
        answer = await _configurations(request, app.state, keys, engine, utc(now()))
        return _signed(answer, request, key)

    _practice_routes(app, keys, engine)
    return app


def _practice_routes(app: FastAPI, keys: _Keys, engine: AsyncEngine | None) -> None:
    """A practice bot's reports (ADR-017)."""
    state, key = app.state, keys.key

    @app.post("/v1/practice/heartbeat")
    async def practice_heartbeat(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeHeartbeat, monitor.record_heartbeat
        )
        return _signed(answer, request, key)

    @app.post("/v1/practice/fills")
    async def practice_fills(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeFill, practice.record_fill
        )
        return _signed(answer, request, key)

    @app.post("/v1/practice/orders")
    async def practice_orders(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeOrders, practice.record_orders
        )
        return _signed(answer, request, key)

    @app.post("/v1/practice/closed-orders")
    async def practice_closed_orders(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeClosedOrder, practice.record_closed_order
        )
        return _signed(answer, request, key)

    @app.post("/v1/practice/unused-approvals")
    async def practice_unused_approvals(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeUnusedApproval, practice.record_unused
        )
        return _signed(answer, request, key)

    @app.post("/v1/practice/signals")
    async def practice_signals(request: Request) -> JSONResponse:
        answer = await _practice_report(
            request, state, keys, engine, PracticeSignal, practice.record_signal
        )
        return _signed(answer, request, key)


def _signed(answer: JSONResponse, request: Request, key: bytes) -> JSONResponse:
    """F1: sign the exact answer bytes, bound to the request it answers, with the current key.
    TD-33: an authenticated caller's answer is signed with that caller's own key."""
    caller = _caller(request)
    request_signature = request.headers.get(auth.SIGNATURE_HEADER, "")
    answer.headers[auth.RESPONSE_SIGNATURE_HEADER] = auth.response_signature(
        caller.current if caller is not None else key,
        request.url.path,
        request_signature,
        bytes(answer.body),
    )
    return answer


@dataclass(frozen=True)
class _Keys:
    """What authenticates a caller (TD-17, TD-20; TD-33: per-account keys when ``key_map``)."""

    key: bytes
    previous: bytes | None
    clock: Callable[[], int]
    key_map: Mapping[str, auth.CallerKey] | None = None


@dataclass(frozen=True)
class _Inputs:
    """Where the pre-trade inputs come from: the approved limits; ``adjust`` in tests only."""

    limits: Limits | None = None
    practice_filters: Mapping[str, SymbolRules] = field(default_factory=dict)
    adjust: Callable[[PreTrade], PreTrade] | None = None
    since: datetime | None = None
    gate: GateConfig | None = field(default_factory=GateConfig)
    deployed: evidence.Deployed | None = None

    def values(self, own: Values | None) -> Values | None:
        """TD-67: the stricter of the platform's limits and the account's own; ``None``: the
        account's are unreadable. Without a readable ``risk.toml`` the approved ceilings bound the
        day and the floor, and sizing refuses every entry (``risk_config_unknown``)."""
        if own is None:
            return None
        return strictest(CEILINGS if self.limits is None else self.limits.values, own)

    async def pre_trade(
        self,
        conn: AsyncConnection | None,
        request: ApprovalRequest,
        capital: Capital | None,
        now: datetime,
        own: Values | None,
    ) -> PreTrade:
        """ADR-017: a practice account's exposure and filters come from its own books. Any other
        account has no exposure source yet, so its entries are refused (``exposure_unknown``).
        S4-23: whether the request names the approved configuration in force. S4-28: what the
        market looks like now, for the permission gate; for a practice account only. Whether the
        strategy passed its test, for every account."""
        state = None if capital is None else capital.state
        marks = None
        values = self.values(own)
        limits = (
            None if self.limits is None or values is None else replace(self.limits, values=values)
        )
        pre = pre_trade(limits, state)
        if conn is not None and state is not None and state.label == practice.LABEL:
            books = await practice.read_books(conn, request.account_id)
            marks = await practice.read_marks(conn)
            found = practice.exposure(books, marks, now)
            pre = pre_trade(limits, state, exposure=found, rules=self.practice_filters)
            ours = self.practice_filters.get(request.symbol)
            if ours is not None:
                theirs = (await exchange_rules.read_rules(conn)).get(request.symbol)
                pre = replace(pre, rules_refusal=exchange_rules.refusal(ours, theirs, now))
        pre = replace(pre, gate=self.gate)
        if conn is not None:
            approved = await configuration.in_force(conn, request.account_id, now)
            pre = configuration.applied(pre, request, approved)
            named = configuration.named(request, approved)
            pre = await evidence.measured(conn, pre, request, named, self.deployed)
            if marks is not None and capital is not None:
                pre = await losses.measured(conn, pre, request.account_id, named)
                size = None if named is None else named.candle_size
                pre = await market.measured(
                    conn,
                    pre,
                    symbol=request.symbol,
                    size=size,
                    equity=capital.equity,
                    marks=marks,
                    now=now,
                )
        return pre if self.adjust is None else self.adjust(pre)


async def _inputs_of(  # noqa: PLR0913, PLR0917 - what one decision is made from
    engine: AsyncEngine | None,
    inputs: _Inputs,
    request: ApprovalRequest,
    capital: Capital | None,
    now: datetime,
    own: Values | None,
) -> PreTrade:
    """The pre-trade inputs; if the books or the approved configuration cannot be read, both stay
    unknown (refuse)."""
    if engine is None or capital is None:
        return await inputs.pre_trade(None, request, capital, now, own)
    try:
        async with engine.begin() as conn:
            return await inputs.pre_trade(conn, request, capital, now, own)
    except Exception as exc:
        log.error("pre_trade_inputs_unreadable", error_type=type(exc).__name__)
        return await inputs.pre_trade(None, request, capital, now, own)


def _authenticate(
    keys: _Keys, incoming: auth.Incoming, request: Request
) -> tuple[auth.AuthFailure | None, bool]:
    """TD-33: with a key map every request names its key id and the shared key is never
    accepted (no silent fallback); the authenticated caller is kept on the request."""
    if keys.key_map is None:
        return auth.authenticate(keys.key, incoming, previous=keys.previous, now=keys.clock)
    failure, caller, used_previous = auth.authenticate_caller(
        keys.key_map, incoming, now=keys.clock
    )
    request.state.caller = caller
    return failure, used_previous


def _caller(request: Request) -> auth.CallerKey | None:
    caller = getattr(request.state, "caller", None)
    return caller if isinstance(caller, auth.CallerKey) else None


async def _halt_check(  # noqa: PLR0911 - one fail-closed answer per refusal kind
    request: Request, state: Any, keys: _Keys, engine: AsyncEngine | None
) -> JSONResponse:
    """``POST /v1/halt-check``: the body limit, then the signature, then a read of the halt."""
    try:
        body = await _bounded_body(request, MAX_BODY_BYTES)
        if body is None:
            state.too_large += 1
            return _halt_answer([BODY_TOO_LARGE], status=413)
        incoming = auth.Incoming(request.method, request.url.path, request.headers, body)
        failure, used_previous = _authenticate(keys, incoming, request)
        if used_previous:
            state.previous_key_uses += 1
        if failure is not None:
            state.auth_failures[failure] += 1
            log.warning("halt_check_unauthenticated", reason=failure)
            return _halt_answer([UNAUTHENTICATED], status=401)
        ids = _halt_check_ids(body)
        if ids is None:
            return _halt_answer([INVALID_REQUEST, "malformed_body"], status=400)
        account_id, request_id = ids
        caller = _caller(request)
        if caller is not None and caller.account_id != account_id:  # TD-33: never another's
            state.auth_failures[ACCOUNT_MISMATCH] += 1
            log.warning("halt_check_account_mismatch")
            return _halt_answer([ACCOUNT_MISMATCH], status=403)
        # TD-38 K-4: in both modes, with or without a key map; unreadable raises, so 503.
        if not await _account_active(engine, account_id):
            state.auth_failures[ACCOUNT_DISABLED] += 1
            log.warning("halt_check_account_disabled")
            return _halt_answer([ACCOUNT_DISABLED], status=403)
        halt = await _halt_of(engine, account_id)
        if halt is None:
            return _halt_answer([HALT_UNKNOWN], status=503)
        # TD-36 (#267): the answer echoes the request's id inside the signed body, so an answer
        # captured for one check is refused by the bot for any other. Nothing is stored.
        return JSONResponse(
            {"halted": halt.halted, "reasons": list(halt.reasons()), "request_id": str(request_id)}
        )
    except Exception as exc:
        log.error("halt_check_internal_error", error_type=type(exc).__name__)
        return _halt_answer([HALT_UNKNOWN], status=503)


async def _configurations(  # noqa: PLR0911 - one answer per refusal kind
    request: Request, state: Any, keys: _Keys, engine: AsyncEngine | None, now: datetime
) -> JSONResponse:
    """``POST /v1/strategy-configurations``: what the account's bot may run now (S4-23)."""

    def refused(*reasons: str, status: int) -> JSONResponse:
        log.warning("configurations_refused", reason=reasons[-1])
        return JSONResponse({"reasons": list(reasons)}, status_code=status)

    try:
        body = await _bounded_body(request, MAX_BODY_BYTES)
        if body is None:
            state.too_large += 1
            return refused(BODY_TOO_LARGE, status=413)
        incoming = auth.Incoming(request.method, request.url.path, request.headers, body)
        failure, used_previous = _authenticate(keys, incoming, request)
        if used_previous:
            state.previous_key_uses += 1
        if failure is not None:
            state.auth_failures[failure] += 1
            return refused(UNAUTHENTICATED, status=401)
        ids = _halt_check_ids(body)
        if ids is None:
            return refused(INVALID_REQUEST, "malformed_body", status=400)
        account_id, request_id = ids
        caller = _caller(request)
        if caller is not None and caller.account_id != account_id:  # TD-33: never another's
            state.auth_failures[ACCOUNT_MISMATCH] += 1
            return refused(ACCOUNT_MISMATCH, status=403)
        if not await _account_active(engine, account_id):
            state.auth_failures[ACCOUNT_DISABLED] += 1
            return refused(ACCOUNT_DISABLED, status=403)
        if engine is None:
            raise RuntimeError("no database configured")
        async with engine.begin() as conn:
            found = await configuration.in_force(conn, account_id, now)
    except Exception as exc:
        log.error("configurations_unreadable", error_type=type(exc).__name__)
        return JSONResponse({"reasons": [INTERNAL_ERROR]}, status_code=503)
    if found.invalid:
        log.error("configuration_invalid", account_id=str(account_id), count=found.invalid)
    return JSONResponse(
        {
            "request_id": str(request_id),
            "configurations": [
                {
                    "strategy": c.strategy,
                    "version": c.version,
                    "pairs": list(c.pairs),
                    "allocation": format(c.allocation, "f"),
                    "params": {name: format(value, "f") for name, value in c.params.items()},
                    "timeframe": c.candle_size,
                }
                for c in found.configurations
            ],
            "invalid": found.invalid,
        }
    )


def _report_answer(reasons: list[str], *, status: int) -> JSONResponse:
    return JSONResponse({"recorded": False, "reasons": reasons}, status_code=status)


async def _practice_report[Report: PracticeReport](  # noqa: PLR0911, PLR0913, PLR0917 - one answer per refusal kind
    request: Request,
    state: Any,
    keys: _Keys,
    engine: AsyncEngine | None,
    contract: type[Report],
    record: Callable[[AsyncConnection, Report], Awaitable[str]],
) -> JSONResponse:
    """A practice account's report (fills, open orders): the body limit, the signature, the body,
    then the books."""
    try:
        body = await _bounded_body(request, MAX_BODY_BYTES)
        if body is None:
            state.too_large += 1
            return _report_answer([BODY_TOO_LARGE], status=413)
        incoming = auth.Incoming(request.method, request.url.path, request.headers, body)
        failure, used_previous = _authenticate(keys, incoming, request)
        if used_previous:
            state.previous_key_uses += 1
        if failure is not None:
            state.auth_failures[failure] += 1
            log.warning("practice_report_unauthenticated", reason=failure)
            return _report_answer([UNAUTHENTICATED], status=401)
        try:
            report = contract.model_validate(json.loads(body, object_pairs_hook=unique_keys))
        except (ValueError, RecursionError):  # pydantic's ValidationError is a ValueError
            return _report_answer([INVALID_REQUEST], status=400)
        caller = _caller(request)
        if caller is not None and caller.account_id != report.account_id:  # TD-33
            state.auth_failures[ACCOUNT_MISMATCH] += 1
            return _report_answer([ACCOUNT_MISMATCH], status=403)
        if engine is None:
            raise RuntimeError("no database configured")
        async with engine.begin() as conn:
            capital = await read_capital(conn, report.account_id)
            if capital is None or capital.label != practice.LABEL:
                return _report_answer([NOT_PRACTICE], status=403)
            outcome = await record(conn, report)
    except Exception as exc:
        log.error("practice_report_error", error_type=type(exc).__name__)
        return _report_answer([INTERNAL_ERROR], status=503)
    accepted = outcome in practice.ACCEPTED
    if accepted and contract is PracticeHeartbeat:  # four a minute: not worth a line each
        return JSONResponse({"recorded": True, "result": outcome})
    (log.info if accepted else log.error)(
        "practice_report",
        account_id=str(report.account_id),
        kind=contract.__name__,
        result=outcome,
    )
    if not accepted:
        return _report_answer([outcome], status=409)
    return JSONResponse({"recorded": True, "result": outcome})


def _halt_answer(reasons: list[str], *, status: int) -> JSONResponse:
    """Every answer but a readable, clear halt says ``halted: true`` (fail closed)."""
    return JSONResponse({"halted": True, "reasons": reasons}, status_code=status)


def _halt_check_ids(body: bytes) -> tuple[UUID, UUID] | None:
    """A halt-check body is exactly ``{"account_id": <uuid>, "request_id": <uuid>}`` (TD-36,
    #267), both canonical, lower-case and non-nil (TD-30). Anything else, the old body without
    ``request_id`` included, is ``malformed_body``."""
    try:
        raw = json.loads(body, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):  # TD-34 (#262): nesting too deep is invalid, not 503
        return None
    if not isinstance(raw, dict) or set(raw) != {"account_id", "request_id"}:
        return None
    account_id, request_id = _uuid(raw["account_id"]), _uuid(raw["request_id"])
    if account_id is None or request_id is None:
        return None
    return account_id, request_id


async def _account_active(engine: AsyncEngine | None, account_id: UUID) -> bool:
    """TD-33 requirement 5: whether the account is active (0022).

    Raises when it cannot be read: each endpoint's catch-all then answers 503 with a refusal
    (fail closed), never "active". TD-38 K-4: checked in both modes, with per-account keys and
    with the shared key, because the L2 halt that disabling raises can be cleared while the
    account stays disabled. It adds to the halt check and never replaces it."""
    if engine is None:
        raise RuntimeError("no database configured")
    async with engine.begin() as conn:
        return await account_active(conn, account_id)


async def _halt_of(engine: AsyncEngine | None, account_id: UUID) -> Halt | None:
    """The halt state for a decision; ``None`` (refuse, ``halt_unknown``) if it cannot be read."""
    if engine is None:
        return None
    try:
        async with engine.begin() as conn:
            return await read_halt(conn, account_id)
    except Exception as exc:
        log.error("halt_unreadable", error_type=type(exc).__name__)
        return None


async def _reconciliation_of(
    engine: AsyncEngine | None, account_id: UUID, since: datetime | None
) -> Reconciliation | None:
    """The account's reconciliation (S4-12); ``None`` (refuse) if it cannot be read.

    A success from before this service started does not count (S6-14): after the whole stack
    stopped, the last one can still look fresh although nothing has been compared since."""
    if engine is None:
        return None
    try:
        async with engine.begin() as conn:
            found = await read_reconciliation(conn, account_id)
    except Exception as exc:
        log.error("reconciliation_unreadable", error_type=type(exc).__name__)
        return None
    success = found.last_success_at
    if since is not None and success is not None and success <= since:
        return replace(found, last_success_at=None)
    return found


async def _daily_of(engine: AsyncEngine | None, account_id: UUID, now: datetime) -> Daily | None:
    """The account's UTC day (S4-05); ``None`` (refuse, ``daily_loss_unknown``) if unreadable.

    First records that the pauses of earlier days ended (database clock; logged and audited)."""
    if engine is None:
        return None
    try:
        async with engine.begin() as conn:
            ended = await expire_pauses(conn, account_id)
            daily = await read_daily(conn, account_id, now)
    except Exception as exc:
        log.error("daily_unreadable", error_type=type(exc).__name__)
        return None
    if ended:
        log.info("daily_loss_pause_cleared", account_id=str(account_id), pauses=ended)
    return daily


async def _record_pause(engine: AsyncEngine | None, account_id: UUID, decision: Decision) -> None:
    """Record the pause the decision asks for. The decision is a refusal either way; a failure is
    logged, and the next decision computes the loss again."""
    if decision.pause is None or engine is None:
        return
    try:
        async with engine.begin() as conn:
            result = await pause(conn, account_id, decision.pause)
    except Exception as exc:
        log.error("daily_loss_pause_unrecorded", error_type=type(exc).__name__)
        return
    log.warning(
        "daily_loss_pause",
        account_id=str(account_id),
        result=result,
        reason=decision.pause.reason,
        day=decision.pause.day.isoformat(),
    )


async def _record_gate_refusal(
    engine: AsyncEngine | None, account_id: UUID, symbol: str, strategy: str, decision: Decision
) -> None:
    """S4-06: a refusal by the permission gate goes to ``risk_events`` (info) with every reason,
    the strategy and the pair. The decision is a refusal either way; a failure is logged."""
    if engine is None or decision.details.get("stage") != GATE_STAGE:
        return
    details = {"strategy": strategy, "pair": symbol, "reasons": list(decision.reasons)}
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
            )
            await conn.execute(
                text(
                    "INSERT INTO risk_events (account_id, event_type, severity, details)"
                    " VALUES (:a, 'permission_gate_refusal', 'info', CAST(:d AS jsonb))"
                ),
                {"a": account_id, "d": json.dumps(details)},
            )
    except Exception as exc:
        log.error("gate_refusal_unrecorded", error_type=type(exc).__name__)


async def _own_values_of(engine: AsyncEngine | None, account_id: UUID) -> Values | None:
    """The account's own limits (TD-67); ``None`` (refuse) if they cannot be read."""
    if engine is None:
        return None
    try:
        async with engine.begin() as conn:
            own = await read_account_values(conn, account_id)
    except Exception as exc:
        log.error("account_limits_unreadable", error_type=type(exc).__name__)
        return None
    if own is None:
        log.error("account_limits_missing", account_id=str(account_id))
    return own


async def _capital_of(
    engine: AsyncEngine | None, account_id: UUID, now: datetime
) -> Capital | None:
    """C0, the floor and the current equity (S4-03); ``None`` (refuse) if they cannot be read."""
    if engine is None:
        return None
    try:
        async with engine.begin() as conn:
            state = await read_capital(conn, account_id)
            newest = await newest_equity(conn, account_id, now)
            if newest is None:
                return Capital(state, None)
            equity, taken_at = newest
            older = await older_than_fill(conn, account_id, taken_at)
    except Exception as exc:
        log.error("capital_unreadable", error_type=type(exc).__name__)
        return None
    return Capital(state, equity, taken_at, older)


async def _lock_and_recheck(
    conn: AsyncConnection, account_id: UUID, capital: Capital | None
) -> Capital | None:
    """Take the account's lock, then ask again whether a fill came after the equity in ``capital``
    (TD-62): one may have been recorded since the first decision or during the wait."""
    await practice.lock(conn, account_id)
    if capital is None or capital.taken_at is None:
        return capital
    older = await older_than_fill(conn, account_id, capital.taken_at)
    return replace(capital, older_than_fill=older)


async def _decide_again(  # noqa: PLR0913, PLR0917 - what one decision is made from
    conn: AsyncConnection,
    inputs: _Inputs,
    request: ApprovalRequest,
    capital: Capital | None,
    decide: Callable[[PreTrade, Capital | None, Values | None], Decision],
    clock: Callable[[], datetime],
) -> Decision:
    """The decision under the account's lock, at the time after the wait for it: what took effect
    since the first one counts (S4-23), the account's own limits included (TD-67)."""
    capital = await _lock_and_recheck(conn, request.account_id, capital)
    own = await read_account_values(conn, request.account_id)
    pre = await inputs.pre_trade(conn, request, capital, clock(), own)
    return decide(pre, capital, own)


async def _account_refusal(
    engine: AsyncEngine | None, caller: auth.CallerKey | None, account_id: UUID | None
) -> str | None:
    """Why this caller may not ask for this account, or None. Nothing is decided or recorded.

    TD-33: a caller's key acts for its own account only. TD-38 K-4: a disabled account is refused
    in both modes; with a key map ``account_id`` is the caller's own, with the shared key it is
    the body's. A body with no readable account id reads no status: it is refused later as
    unidentified. An unreadable status raises: 503, nothing recorded."""
    if caller is not None and caller.account_id != account_id:
        return ACCOUNT_MISMATCH
    if account_id is not None and not await _account_active(engine, account_id):
        return ACCOUNT_DISABLED
    return None


async def _approve(  # noqa: PLR0913 - one refusal per kind; body, database, timing, caller
    body: bytes,
    engine: AsyncEngine | None,
    latency: Latency,
    started: int,
    clock: Callable[[], datetime],
    *,
    caller: auth.CallerKey | None = None,
    inputs: _Inputs,
    environment: Environment,
    failures: Counter[str] | None = None,
) -> JSONResponse:
    raw: object = None
    if len(body) <= MAX_BODY_BYTES:
        try:
            raw = json.loads(body, object_pairs_hook=unique_keys)
        except (ValueError, RecursionError):  # TD-30 duplicate key; TD-34 nesting too deep
            raw = None
    if not isinstance(raw, dict):
        log.info("approval_unrecorded", reason="malformed_body")
        return _refusal([INVALID_REQUEST, "malformed_body"])

    account_id, request_id = _uuid(raw.get("account_id")), _uuid(raw.get("request_id"))
    again: Callable[[PreTrade, Capital | None, Values | None], Decision] | None = None
    asked: ApprovalRequest | None = None
    capital: Capital | None = None
    refused = await _account_refusal(engine, caller, account_id)
    if refused is not None:
        if failures is not None:
            failures[refused] += 1  # TD-38 K-5: counted as /v1/halt-check counts it
        log.warning(f"approval_{refused}")
        return _refusal([refused], status=403)
    try:
        valid = ApprovalRequest.model_validate(raw)
    except ValidationError as error:
        decision = Decision("refuse", tuple(_reasons(error)))
        fields = _safe_fields(raw)
    else:
        now = clock()
        halt = await _halt_of(engine, valid.account_id)
        reconciled = await _reconciliation_of(engine, valid.account_id, inputs.since)
        daily = await _daily_of(engine, valid.account_id, now)
        capital = await _capital_of(engine, valid.account_id, now)
        own = await _own_values_of(engine, valid.account_id)
        pre = await _inputs_of(engine, inputs, valid, capital, now, own)

        def decide(pre: PreTrade, capital: Capital | None, own: Values | None) -> Decision:
            return decide_safely(
                valid,
                halt,
                daily,
                capital,
                pre,
                environment=environment,
                reconciliation=reconciled,
                limits=inputs.values(own),
            )

        decision = decide(pre, capital, own)
        if decision.decision == "approve":
            # Decided again under the account's lock, below: two entries at once never both fit
            # in the same free exposure.
            again, asked = decide, valid
        await _record_pause(engine, valid.account_id, decision)
        await _record_gate_refusal(engine, valid.account_id, valid.symbol, valid.strategy, decision)
        fields = valid.model_dump(exclude={"account_id", "request_id"})

    if account_id is None or request_id is None:
        log.info("approval_unrecorded", reason="unidentified", reasons=list(decision.reasons))
        return _refusal(list(decision.reasons))
    if engine is None:
        return _refusal([*decision.reasons, UNRECORDED], status=503)
    try:
        async with engine.begin() as conn:
            if again is not None and asked is not None:
                decision = await _decide_again(conn, inputs, asked, capital, again, clock)
            recorded = await record(conn, account_id, request_id, fields, decision)
    except Exception as exc:
        log.error("approval_unrecorded", reason="database", error_type=type(exc).__name__)
        return _refusal([*decision.reasons, UNRECORDED], status=503)

    elapsed_ms, bucket = latency.observe(started)
    log.info(
        "approval_decided",
        approval_id=str(recorded.approval_id),
        account_id=str(account_id),
        decision=recorded.decision,
        reasons=list(recorded.reasons),
        environment=environment.mode,
        environment_reasons=list(environment.reasons),
        repeated=recorded.repeated,
        latency_ms=elapsed_ms,
        latency_bucket=bucket,
        latency_histogram=dict(latency.counts),
    )
    out = ApprovalResponse(
        decision="approve" if recorded.decision == "approve" else "refuse",
        reasons=list(recorded.reasons),
        quantity=None if recorded.quantity is None else str(recorded.quantity),
        client_order_id=recorded.client_order_id,
        risk_amount=None if recorded.risk_amount is None else str(recorded.risk_amount),
        # A repeat has the same price: any other value is a request_id_reuse, a refusal.
        entry_price=str(fields["entry_price"]) if recorded.decision == "approve" else None,
        # TD-19: only an approval carries its id; no refusal (request_id_reuse included) does.
        approval_id=recorded.approval_id if recorded.decision == "approve" else None,
    )
    return JSONResponse(out.model_dump(mode="json"))


def create_app_from_env() -> FastAPI:
    """The uvicorn factory: ``DATABASE_URL`` is the ``risk_login`` connection.

    Raises :class:`riskengine.auth.ServiceKeyError` without ``RISK_SERVICE_KEY``: the service
    does not start (TD-17, fail closed)."""
    configure_logging(os.environ.get("RISK_LOG_LEVEL", "INFO"))
    key = auth.key_from_env(os.environ)
    previous = auth.previous_key_from_env(os.environ, key)  # TD-20: None outside a rotation
    key_map = auth.key_map_from_env(os.environ)  # TD-33: per-account keys, when configured
    url = os.environ.get("DATABASE_URL", "")
    engine = create_async_engine(url, pool_pre_ping=True) if url else None
    if engine is None:
        log.warning("no_database_configured")  # every approval then answers 503 refuse
    found = environment_from_env()  # S2-16: one line at start; unverified is no crash
    write = log.info if found.verified else log.warning
    write("trading_environment", mode=found.mode, reasons=list(found.reasons))
    limits = limits_from_env(os.environ)  # S4-04 Part B: None refuses every entry
    return create_app(
        engine,
        key,
        previous_key=previous,
        key_map=key_map,
        limits=limits,
        practice_filters=practice.filters_from_env(os.environ),
        since=datetime.now(UTC),
        environment=environment_from_env,
        watch=True,
        channel=notify.channel_from_env(os.environ),
        deployed=evidence.deployed_from_env(os.environ),
    )
