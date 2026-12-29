"""S4-09 / TD-21: the HTTP risk client on the host (no Freqtrade): signing, notations, failures.

Every refusal is a :class:`RiskDecision` with a fixed reason; nothing raises. The transport is a
fake that records what was sent and signs its answers as the service does (F1); no network is
used, except the F2 proxy test, which runs two local HTTP servers on 127.0.0.1.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from riskengine import auth
from riskengine.app import create_app
from riskengine.contracts import (
    ApprovalRequest,
    ApprovalResponse,
    PracticeClosedOrder,
    PracticeFill,
    PracticeHeartbeat,
    PracticeOrders,
    PracticeSignal,
    PracticeUnusedApproval,
)

from engine.strategy import risk_http
from engine.strategy.risk_client import EntryRequest, is_approved
from engine.strategy.risk_http import HttpRiskClient, approval_body, sign, strategy_name

KEY = b"k" * 40
ACCOUNT = str(uuid.uuid4())
APPROVAL_ID = str(uuid.uuid4())
CLIENT_ID = "x-approval-4f2a9c"
SIGNAL = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def entry(quantity: str = "0", **overrides: Any) -> EntryRequest:
    fields: dict[str, Any] = {
        "pair": "BTC/USDT",
        "entry_price": Decimal("100.00"),
        "stop_price": Decimal("98.00"),
        "quantity": Decimal(quantity),
        "fee_rate": Decimal("0.001"),
        "equity": Decimal(1000),
        "signal_ts": SIGNAL,
    }
    fields.update(overrides)
    return EntryRequest(**fields)


def approve_body(**overrides: Any) -> bytes:
    body: dict[str, Any] = {
        "contract_version": "v1",
        "decision": "approve",
        "reasons": [],
        "quantity": "0.5",
        "client_order_id": CLIENT_ID,
        "risk_amount": "1",
        "entry_price": "100.00000000",
        "approval_id": APPROVAL_ID,
    }
    body.update(overrides)
    return json.dumps(body).encode()


CLEAR = (200, b'{"halted": false, "reasons": []}')


RESPONSE = risk_http.RESPONSE_SIGNATURE_HEADER
# (path, the request's X-Risk-Signature, the body served) -> the answer's headers.
Signer = Callable[[str, str, bytes], Mapping[str, str]]


def signed_by(key: bytes) -> Signer:
    """Answers signed as the service signs them (riskengine.auth, F1)."""
    return lambda path, request_sig, raw: {
        RESPONSE: auth.response_signature(key, path, request_sig, raw)
    }


def _echoed(raw: bytes, request: bytes) -> bytes:
    """The answer with the request's ``request_id`` added, as the service does (TD-36)."""
    try:
        answer, sent = json.loads(raw), json.loads(request)
    except ValueError:
        return raw
    if not isinstance(answer, dict) or "request_id" in answer or "request_id" not in sent:
        return raw
    return json.dumps({**answer, "request_id": sent["request_id"]}).encode()


class Fake:
    """Answers each path from a script, signed by ``signer``; records (path, body, headers,
    timeout) and the answers it gave."""

    def __init__(
        self,
        approvals: Any = None,
        halt: Any = CLEAR,
        signer: Signer | None = None,
        *,
        echo: bool = True,
    ) -> None:
        approvals = (200, approve_body()) if approvals is None else approvals
        self.answers = {"/v1/approvals": approvals, "/v1/halt-check": halt}
        self.signer = signed_by(KEY) if signer is None else signer
        self.echo = echo  # TD-36: like the service, echo the halt check's request id
        self.sent: list[tuple[str, bytes, Mapping[str, str], float]] = []
        self.given: list[tuple[int, Mapping[str, str], bytes]] = []

    def __call__(
        self, url: str, body: bytes, headers: Mapping[str, str], timeout: float
    ) -> tuple[int, Mapping[str, str], bytes]:
        path = "/" + url.split("/", 3)[3]
        self.sent.append((path, body, headers, timeout))
        answer = self.answers[path]
        if isinstance(answer, BaseException):
            raise answer
        status, raw = answer
        if self.echo and path == "/v1/halt-check":
            raw = _echoed(raw, body)
        given = (status, self.signer(path, headers[risk_http.SIGNATURE_HEADER], raw), raw)
        self.given.append(given)
        return given

    def paths(self) -> list[str]:
        return [p for p, *_ in self.sent]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def client(fake: Fake, clock: Clock | None = None, **kwargs: Any) -> HttpRiskClient:
    return HttpRiskClient(
        "http://risk:8100",
        KEY,
        account_id=ACCOUNT,
        strategy="signal_with_stop",
        config_version="v1.0.0",
        transport=fake,
        monotonic=clock or Clock(),
        wall_seconds=lambda: 1_800_000_000,
        **kwargs,
    )


# Signing and notations ----------------------------------------------------------------------------


def test_the_signature_is_what_the_risk_service_verifies() -> None:
    """Known answer against riskengine.auth (TD-17): same message, same key, same digest."""
    body = b'{"account_id":"x"}'
    for path in ("/v1/approvals", "/v1/halt-check"):
        assert sign(KEY, "POST", path, 1_800_000_000, body) == auth.sign(
            KEY, "POST", path, 1_800_000_000, body
        )
    fake = Fake()
    client(fake).size(entry())
    path, sent, headers, timeout = fake.sent[0]
    incoming = auth.Incoming("POST", path, {k.lower(): v for k, v in headers.items()}, sent)
    assert auth.authenticate(KEY, incoming, now=lambda: 1_800_000_000) == (None, False)
    assert timeout == 1.0


def test_the_known_answer_is_fixed() -> None:
    assert sign(b"k" * 32, "POST", "/v1/approvals", 1, b"{}") == (
        auth.sign(b"k" * 32, "POST", "/v1/approvals", 1, b"{}")
    )


def test_every_body_passes_the_final_contract() -> None:
    fake = Fake()
    client(fake).size(entry())
    raw = json.loads(fake.sent[0][1])
    valid = ApprovalRequest.model_validate(raw)
    assert raw["entry_price"] == "100.00000000" and raw["stop_price"] == "98.00000000"
    assert raw["signal_ts"] == "2026-12-14T12:00:00+00:00"
    assert raw["account_id"] == ACCOUNT and str(valid.request_id) == raw["request_id"]


@settings(max_examples=200, deadline=None)
@given(
    entry_price=st.decimals(
        min_value=Decimal("0.00000001"), max_value=Decimal("9999999"), places=10
    ),
    gap=st.decimals(min_value=Decimal("0.00000001"), max_value=Decimal("0.5"), places=10),
    offset=st.integers(min_value=-12 * 60, max_value=14 * 60),
)
def test_generated_bodies_pass_the_contract(
    entry_price: Decimal, gap: Decimal, offset: int
) -> None:
    stop = entry_price * (1 - gap)
    if stop <= 0:
        return
    zone = timezone(timedelta(minutes=offset))
    request = entry(entry_price=entry_price, stop_price=stop, signal_ts=SIGNAL.astimezone(zone))
    body = approval_body(
        request,
        account_id=ACCOUNT,
        strategy="signal_with_stop",
        config_version="v1.0.0",
        request_id=str(uuid.uuid4()),
    )
    if body is None:  # the stop rounds down to zero at 8 places: no valid notation
        assert stop.quantize(Decimal("0.00000001"), rounding=ROUND_FLOOR) == 0
        return
    raw = json.loads(body)
    ApprovalRequest.model_validate(raw)
    assert raw["signal_ts"].endswith("+00:00")
    # Rounding only widens the stop distance.
    assert Decimal(raw["entry_price"]) >= entry_price and Decimal(raw["stop_price"]) <= stop


@pytest.mark.parametrize("code", [None, "c" * 64])
def test_a_request_names_the_code_the_bot_loaded_when_it_knows_it(code: str | None) -> None:
    fake = Fake()
    risk = HttpRiskClient(
        "http://risk:8100",
        KEY,
        account_id=ACCOUNT,
        strategy="signal_with_stop",
        config_version="1",
        transport=fake,
        code_sha256=code,
    )
    risk.size(entry())
    sent = json.loads(fake.sent[0][1])
    assert sent.get("code_sha256") == code
    assert ApprovalRequest.model_validate(sent).code_sha256 == code


def test_the_strategy_name_follows_the_contract_pattern() -> None:
    assert strategy_name("SignalWithStop") == "signal_with_stop"
    assert strategy_name("TrendEmaRsi") == "trend_ema_rsi"


# Approval path ------------------------------------------------------------------------------------


def test_an_approval_gives_its_quantity_and_ids_then_the_halt_is_checked_last() -> None:
    fake = Fake()
    risk = client(fake)
    sized = risk.size(entry())
    assert is_approved(sized) and sized.quantity == Decimal("0.5")
    assert (sized.approval_id, sized.client_order_id) == (APPROVAL_ID, CLIENT_ID)
    confirmed = risk.approve(entry("0.49995"))
    assert is_approved(confirmed)
    assert (confirmed.approval_id, confirmed.client_order_id) == (APPROVAL_ID, CLIENT_ID)
    assert fake.paths() == ["/v1/approvals", "/v1/halt-check"]  # the halt read is the last call
    halt_body = json.loads(fake.sent[1][1])
    assert set(halt_body) == {"account_id", "request_id"}  # TD-36: exactly these two
    assert halt_body["account_id"] == ACCOUNT
    assert str(uuid.UUID(halt_body["request_id"])) == halt_body["request_id"]  # canonical uuid4


@pytest.mark.parametrize(
    ("approvals", "reason"),
    [
        (TimeoutError("slow"), "risk_unreachable"),
        (ConnectionRefusedError(), "risk_unreachable"),
        (OSError("network unreachable"), "risk_unreachable"),
        ((500, approve_body()), "risk_status_not_200"),
        ((503, approve_body(decision="refuse")), "risk_status_not_200"),
        ((401, b""), "risk_status_not_200"),
        ((302, b""), "risk_status_not_200"),
        ((200, b"not json"), "risk_answer_malformed"),
        ((200, b"[]"), "risk_answer_malformed"),
        ((200, approve_body(contract_version="v2")), "risk_answer_malformed"),
        ((200, approve_body(decision="refuse")), "risk_refused"),
        ((200, approve_body(decision="APPROVE")), "risk_refused"),
        ((200, approve_body(quantity=None)), "approval_incomplete"),
        ((200, approve_body(quantity=0.5)), "approval_incomplete"),  # a JSON number
        ((200, approve_body(quantity="0")), "approval_incomplete"),
        ((200, approve_body(quantity="-1")), "approval_incomplete"),
        ((200, approve_body(quantity="1e3")), "approval_incomplete"),
        ((200, approve_body(entry_price=None)), "approval_incomplete"),
        ((200, approve_body(entry_price=100.0)), "approval_incomplete"),
        ((200, approve_body(entry_price="0")), "approval_incomplete"),
        ((200, approve_body(entry_price="NaN")), "approval_incomplete"),
        ((200, approve_body(approval_id=None)), "approval_incomplete"),
        ((200, approve_body(approval_id=APPROVAL_ID.upper())), "approval_incomplete"),
        ((200, approve_body(client_order_id="")), "approval_incomplete"),
        ((200, approve_body(client_order_id="has space")), "approval_incomplete"),
    ],
)
def test_every_failure_mode_gives_no_stake(approvals: Any, reason: str) -> None:
    fake = Fake(approvals=approvals)
    risk = client(fake)
    sized = risk.size(entry())
    assert not is_approved(sized) and sized.quantity == 0 and sized.reason == reason
    assert risk.approve(entry("0.1")).reason == "approval_missing"  # nothing was cached
    assert fake.paths() == ["/v1/approvals"]  # no halt check, nothing else


def test_a_signal_without_a_time_or_price_notation_is_refused_unsent() -> None:
    fake = Fake()
    assert client(fake).size(entry(signal_ts=None)).reason == "no_signal_time"
    naive = entry(signal_ts=datetime(2026, 12, 14, 12, 0))  # noqa: DTZ001 - the case under test
    assert client(fake).size(naive).reason == "invalid_price"
    tiny = entry(entry_price=Decimal("0.000000001"), stop_price=Decimal("0.0000000001"))
    assert client(fake).size(tiny).reason == "invalid_price"
    assert fake.sent == []


def test_an_approval_is_used_once() -> None:
    fake = Fake()
    risk = client(fake)
    risk.size(entry())
    assert is_approved(risk.approve(entry("0.1")))
    assert risk.approve(entry("0.1")).reason == "approval_missing"


def test_a_stale_approval_is_refused_and_not_sent_to_the_halt_check() -> None:
    fake, clock = Fake(), Clock()
    risk = client(fake, clock)
    risk.size(entry())
    clock.now += risk_http.APPROVAL_TTL_SECONDS + 0.001
    assert risk.approve(entry("0.1")).reason == "approval_stale"
    assert fake.paths() == ["/v1/approvals"]


def test_an_amount_above_the_approved_quantity_is_refused() -> None:
    risk = client(Fake())
    risk.size(entry())
    assert risk.approve(entry("0.50000001")).reason == "above_approved_quantity"


@pytest.mark.parametrize(
    ("rate", "reason"),
    [
        ("99.99", "approved"),
        ("100.00", "approved"),  # exactly the approved price
        ("100.00000001", "rate_above_approved_price"),
        ("100.01", "rate_above_approved_price"),  # one tick
    ],
)
def test_a_rate_above_the_approved_price_is_refused(rate: str, reason: str) -> None:
    """TD-37: the approval's quantity was sized for the distance from this price to the stop."""
    fake = Fake()
    risk = client(fake)
    risk.size(entry())
    decided = risk.approve(entry("0.1", entry_price=Decimal(rate)))
    assert (decided.reason, is_approved(decided)) == (reason, reason == "approved")
    if not is_approved(decided):
        assert fake.paths() == ["/v1/approvals"]
        assert risk.approve(entry("0.1")).reason == "approval_missing"  # the approval is spent


def test_an_approval_for_another_pair_does_not_cover_this_one() -> None:
    risk = client(Fake())
    risk.size(entry())
    assert risk.approve(entry("0.1", pair="ETH/USDT")).reason == "approval_missing"


def test_a_new_size_call_drops_the_previous_approval_even_when_refused() -> None:
    fake = Fake()
    risk = client(fake)
    risk.size(entry())
    fake.answers["/v1/approvals"] = (200, approve_body(decision="refuse"))
    risk.size(entry())
    assert risk.approve(entry("0.1")).reason == "approval_missing"


# TD-21: the halt re-check before send ------------------------------------------------------------


@pytest.mark.parametrize(
    ("halt", "reason"),
    [
        ((200, b'{"halted": true, "reasons": ["account_halt:L2"]}'), "halted_before_send"),
        ((200, b'{"halted": true, "reasons": ["platform_halt:L1"]}'), "halted_before_send"),
        ((503, b'{"halted": true, "reasons": ["halt_unknown"]}'), "halt_unknown"),
        ((401, b'{"halted": true, "reasons": ["unauthenticated"]}'), "halt_unknown"),
        ((200, b"not json"), "halt_unknown"),
        ((200, b'{"halted": "false", "reasons": []}'), "halt_unknown"),
        ((200, b'{"halted": false}'), "halt_unknown"),
        (
            (200, b'{"halted": false, "reasons": ["account_halt:L1"]}'),
            "halt_unknown",
        ),  # inconsistent
        ((200, b'{"halted": 0, "reasons": []}'), "halt_unknown"),
        (TimeoutError("slow"), "halt_unknown"),
        (ConnectionRefusedError(), "halt_unknown"),
    ],
)
def test_an_approval_then_a_halt_or_an_unreadable_halt_sends_no_entry(
    halt: Any, reason: str
) -> None:
    fake = Fake(halt=halt)
    risk = client(fake)
    assert is_approved(risk.size(entry()))
    decided = risk.approve(entry("0.1"))
    assert not is_approved(decided) and decided.reason == reason
    assert risk.approve(entry("0.1")).reason == "approval_missing"  # the approval is spent


def test_the_answer_contract_parses_what_the_client_accepts() -> None:
    """The client's notion of an approval is the service's ApprovalResponse."""
    ApprovalResponse.model_validate_json(approve_body())


# Construction -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ttl": risk_http.APPROVAL_TTL_SECONDS + 1},
        {"ttl": 0},
        {"timeout": 2.0},
    ],
)
def test_limits_may_only_be_lowered(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="only be lowered"):
        client(Fake(), **kwargs)


def test_a_bad_url_or_account_is_refused_and_the_key_never_shows() -> None:
    with pytest.raises(ValueError, match="http"):
        HttpRiskClient("file:///etc", KEY, account_id=ACCOUNT, strategy="s", config_version="v")
    with pytest.raises(ValueError, match="uuid"):
        HttpRiskClient("http://r", KEY, account_id="nope", strategy="s", config_version="v")
    assert KEY.decode() not in repr(client(Fake()))


class Opener:
    def __init__(self, open_: Callable[..., Any]) -> None:
        self.open = open_


def test_the_urllib_transport_refuses_redirects_and_reports_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import urllib.error  # noqa: PLC0415
    from email.message import Message  # noqa: PLC0415

    def raising(*_: object, **__: object) -> Any:
        raise urllib.error.HTTPError("http://r", 307, "redirect", Message(), None)

    monkeypatch.setattr(risk_http, "_opener", lambda: Opener(raising))
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0) == (307, {}, b"")

    def no_headers(*_: object, **__: object) -> Any:
        raise urllib.error.HTTPError("http://r", 502, "bad gateway", None, None)  # type: ignore[arg-type]

    monkeypatch.setattr(risk_http, "_opener", lambda: Opener(no_headers))
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0) == (502, {}, b"")
    assert risk_http._NoRedirect().redirect_request() is None  # type: ignore[func-returns-value]


def test_a_price_too_large_for_eight_places_is_refused_unsent() -> None:
    fake = Fake()
    huge = entry(entry_price=Decimal("1e30"), stop_price=Decimal("1e29"))
    assert client(fake).size(huge).reason == "invalid_price"
    assert fake.sent == []


def test_an_unexpected_error_while_reading_the_answer_is_a_refusal() -> None:
    def broken_clock() -> float:
        raise RuntimeError("clock")

    risk = HttpRiskClient(
        "http://risk:8100",
        KEY,
        account_id=ACCOUNT,
        strategy="signal_with_stop",
        config_version="v1.0.0",
        transport=Fake(),
        monotonic=broken_clock,
    )
    assert risk.size(entry()).reason == "risk_answer_malformed"


def test_the_urllib_transport_returns_status_and_body(monkeypatch: pytest.MonkeyPatch) -> None:
    from email.message import Message  # noqa: PLC0415

    headers = Message()
    headers[RESPONSE] = "ab" * 32

    class Answer:
        status = 200

        def __init__(self) -> None:
            self.headers = headers

        def __enter__(self) -> Answer:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self, limit: int) -> bytes:
            assert limit == 65_536
            return b"{}"

    seen: list[Any] = []

    def opening(request: Any, timeout: float) -> Answer:
        seen.append((request.full_url, request.get_method(), timeout))
        return Answer()

    monkeypatch.setattr(risk_http, "_opener", lambda: Opener(opening))
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0) == (
        200,
        {RESPONSE: "ab" * 32},
        b"{}",
    )
    assert seen == [("http://r/v1/approvals", "POST", 1.0)]
    headers[RESPONSE] = "cd" * 32  # a second signature header: neither is used
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0)[1] == {}


# F1: every answer is authenticated and bound to its request -------------------------------------

OTHER_KEY = b"o" * 40
UNSIGNED: Signer = lambda *_: {}  # noqa: E731


def changed_body(path: str, request_sig: str, raw: bytes) -> Mapping[str, str]:
    """Signed for another body than the one served (a body changed on the way)."""
    return signed_by(KEY)(path, request_sig, raw + b" ")


def another_request(path: str, _request_sig: str, raw: bytes) -> Mapping[str, str]:
    """Signed for another request's signature (an answer replayed from elsewhere)."""
    return signed_by(KEY)(path, "0" * 64, raw)


def another_path(path: str, request_sig: str, raw: bytes) -> Mapping[str, str]:
    other = "/v1/halt-check" if path == "/v1/approvals" else "/v1/approvals"
    return signed_by(KEY)(other, request_sig, raw)


BAD_SIGNERS = {
    "missing": UNSIGNED,
    "wrong_key": signed_by(OTHER_KEY),
    "body_changed": changed_body,
    "another_request": another_request,
    "another_path": another_path,
    "not_hex": lambda *_: {RESPONSE: "zz" * 32},
    "upper_case": lambda p, s, r: {RESPONSE: signed_by(KEY)(p, s, r)[RESPONSE].upper()},
    "not_ascii": lambda *_: {RESPONSE: "\xe9" * 64},
}


@pytest.mark.parametrize("signer", BAD_SIGNERS.values(), ids=BAD_SIGNERS.keys())
def test_an_unverified_approval_is_refused(signer: Signer) -> None:
    fake = Fake(signer=signer)
    risk = client(fake)
    sized = risk.size(entry())
    assert not is_approved(sized) and sized.quantity == 0
    assert sized.reason == "risk_answer_unverified"
    assert risk.approve(entry("0.1")).reason == "approval_missing"
    assert fake.paths() == ["/v1/approvals"]


@pytest.mark.parametrize("signer", BAD_SIGNERS.values(), ids=BAD_SIGNERS.keys())
def test_an_unverified_halt_answer_is_halt_unknown(signer: Signer) -> None:
    fake = Fake()
    risk = client(fake)
    assert is_approved(risk.size(entry()))
    fake.signer = signer  # the approval verified; the clear halt answer does not
    decided = risk.approve(entry("0.1"))
    assert not is_approved(decided) and decided.reason == "halt_unknown"


@pytest.mark.parametrize("status", [401, 413, 503])
def test_an_unverified_error_answer_is_unverified_too(status: int) -> None:
    fake = Fake(approvals=(status, b'{"decision":"refuse"}'), signer=UNSIGNED)
    assert client(fake).size(entry()).reason == "risk_answer_unverified"


def test_an_answer_replayed_from_an_earlier_request_is_refused() -> None:
    """A genuine answer, served again to the next request: approvals and the halt check."""
    fake, wall = Fake(), iter(range(1_800_000_000, 1_800_000_100))
    risk = HttpRiskClient(
        "http://risk:8100",
        KEY,
        account_id=ACCOUNT,
        strategy="signal_with_stop",
        config_version="v1.0.0",
        transport=fake,
        monotonic=Clock(),
        wall_seconds=lambda: next(wall),
    )
    assert is_approved(risk.size(entry()))
    assert is_approved(risk.approve(entry("0.1")))
    first_approval, first_halt = fake.given

    def replay(path: str, _sig: str, _raw: bytes) -> Mapping[str, str]:
        return (first_approval if path == "/v1/approvals" else first_halt)[1]

    fake.signer = replay
    assert risk.size(entry()).reason == "risk_answer_unverified"
    fake.signer = signed_by(KEY)
    assert is_approved(risk.size(entry()))
    fake.signer = replay
    assert risk.approve(entry("0.1")).reason == "halt_unknown"


def test_the_response_signature_known_answer() -> None:
    raw = b'{"halted":true,"reasons":["halt_unknown"]}'
    expected = "5efa4ac00f4617bfa9026684a4b338e3d211c08a5e94f991a3c4d308f4c2f89e"
    for function in (risk_http.response_signature, auth.response_signature):
        assert function(b"k" * 32, "/v1/halt-check", "0" * 64, raw) == expected


def service_transport(app_key: bytes) -> Callable[..., tuple[int, Mapping[str, str], bytes]]:
    """The real risk service (no database) behind the client's transport interface."""
    app = create_app(None, app_key, clock=lambda: 1_800_000_000)
    test_client = TestClient(app)

    def send(
        url: str, body: bytes, headers: Mapping[str, str], _timeout: float
    ) -> tuple[int, Mapping[str, str], bytes]:
        answer = test_client.post("/" + url.split("/", 3)[3], content=body, headers=dict(headers))
        found = answer.headers.get_list(RESPONSE)
        return answer.status_code, ({RESPONSE: found[0]} if len(found) == 1 else {}), answer.content

    return send


def test_the_services_signature_verifies_in_the_client() -> None:
    """Known answer end to end: the service (no database) answers 503 to both calls, and the
    client verifies those answers (so its reason is the status, not ``risk_answer_unverified``)."""
    risk = client(Fake())
    risk._transport = service_transport(KEY)
    assert risk.size(entry()).reason == "risk_status_not_200"
    assert risk.halt_reason() == "halt_unknown"
    other = client(Fake())
    other._transport = service_transport(OTHER_KEY)  # the caller is refused, unsigned (401) ...
    assert other.size(entry()).reason == "risk_answer_unverified"  # ... and cannot verify it


# F2: no proxy, whatever the environment says ------------------------------------------------------


class _Recorder(BaseHTTPRequestHandler):
    hits: list[str]

    def do_POST(self) -> None:
        self.hits.append(self.path)
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def do_GET(self) -> None:
        self.do_POST()

    def log_message(self, *_: object) -> None:
        return None


@pytest.fixture
def local_server() -> Iterator[Callable[[], tuple[str, list[str]]]]:
    servers: list[ThreadingHTTPServer] = []

    def start() -> tuple[str, list[str]]:
        hits: list[str] = []
        handler = type("Handler", (_Recorder,), {"hits": hits})
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}", hits

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_the_transport_ignores_proxy_settings(
    monkeypatch: pytest.MonkeyPatch, local_server: Callable[[], tuple[str, list[str]]]
) -> None:
    import urllib.request  # noqa: PLC0415

    target, target_hits = local_server()
    proxy, proxy_hits = local_server()
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, proxy)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)

    # Control: an ordinary urllib opener does go through the proxy in this environment.
    with urllib.request.build_opener().open(target + "/control", timeout=5) as answer:
        assert answer.status == 200
    assert proxy_hits == [target + "/control"] and target_hits == []

    status, _, raw = risk_http.urllib_transport(target + "/v1/approvals", b"{}", {}, 1.0)
    assert (status, raw) == (200, b"{}")
    assert target_hits == ["/v1/approvals"]  # the configured URL, directly
    assert proxy_hits == [target + "/control"]  # and never the proxy


def test_td36_each_halt_check_sends_a_fresh_request_id() -> None:
    fake = Fake()
    risk = client(fake)
    assert risk.halt_reason() is None
    assert risk.halt_reason() is None
    first, second = (json.loads(body)["request_id"] for _, body, *_ in fake.sent)
    assert first != second


def test_td36_an_answer_captured_for_another_check_is_refused() -> None:
    """A "not halted" answer the service signed for one check, replayed for the next (the N1
    replay within the freshness window): refused, no entry."""
    captured = Fake()
    assert client(captured).halt_reason() is None
    status, _, raw = captured.given[0]
    replay = Fake(halt=(status, raw), echo=False)  # the same signed body, another request
    assert client(replay).halt_reason() == "halt_unknown"


@pytest.mark.parametrize(
    "answer",
    [
        b'{"halted": false, "reasons": []}',  # the pre-TD-36 answer: no echo
        b'{"halted": false, "reasons": [], "request_id": null}',
        b'{"halted": false, "reasons": [], "request_id": "00000000-0000-4000-8000-000000000000"}',
    ],
)
def test_td36_an_answer_without_this_checks_id_is_halt_unknown(answer: bytes) -> None:
    assert client(Fake(halt=(200, answer), echo=False)).halt_reason() == "halt_unknown"


# ADR-017: fills for the practice account's own books ----------------------------------------------

PLACED = risk_http.PlacedOrder(
    "dry_run_buy_BTC/USDT_1",
    CLIENT_ID,
    "BTC/USDT",
    "buy",
    "limit",
    Decimal("0.5"),
    Decimal("100.2"),
    SIGNAL,
)
FILL = risk_http.FilledOrder(
    PLACED,
    Decimal("0.5"),
    Decimal("100.1"),
    SIGNAL.astimezone(timezone(timedelta(hours=3))),
)


def reporter(answer: Any, signer: Signer | None = None) -> tuple[HttpRiskClient, Fake]:
    fake = Fake(signer=signer)
    fake.answers["/v1/practice/fills"] = answer
    fake.answers["/v1/practice/orders"] = answer
    fake.answers["/v1/practice/closed-orders"] = answer
    fake.answers["/v1/practice/signals"] = answer
    fake.answers["/v1/practice/heartbeat"] = answer
    client = HttpRiskClient(
        "http://risk:8100",
        KEY,
        account_id=ACCOUNT,
        strategy="s",
        config_version="v",
        transport=fake,
    )
    return client, fake


def test_a_fill_is_reported_in_the_contracts_notation_and_accepted() -> None:
    client, fake = reporter((200, b'{"recorded": true, "result": "recorded"}'))
    assert client.report_fill(FILL) is True
    sent = PracticeFill.model_validate_json(fake.sent[0][1])
    assert (sent.quantity, sent.price, sent.order.side) == ("0.50000000", "100.10000000", "buy")
    assert (str(sent.account_id), sent.order.client_order_id) == (ACCOUNT, CLIENT_ID)
    assert sent.filled_at == SIGNAL


SEEN = risk_http.Signal(
    "BTC/USDT",
    "5m",
    SIGNAL.astimezone(timezone(timedelta(hours=3))),
    Decimal("100.2"),
    None,
    "refused",
    "risk_refused",
    str(uuid.uuid4()),
)


def test_a_signal_is_reported_in_the_contracts_notation() -> None:
    client, fake = reporter((200, b'{"recorded": true, "result": "duplicate"}'))
    assert client.report_signal(SEEN) is True
    sent = PracticeSignal.model_validate_json(fake.sent[0][1])
    assert (sent.strategy, sent.config_version, sent.entry_price) == ("s", "v", "100.20000000")
    assert (sent.candle_at, sent.stop_price, str(sent.request_id)) == (
        SIGNAL,
        None,
        SEEN.request_id,
    )


@pytest.mark.parametrize(
    "answer",
    [
        OSError("refused"),
        (409, b'{"recorded": false, "reasons": ["unapproved"]}'),
        (503, b'{"recorded": false, "reasons": ["internal_error"]}'),
        (200, b'{"recorded": false}'),
        (200, b'{"recorded": 1}'),
        (200, b'{"recorded": true}'),
        (200, b'{"recorded": true, "result": "other"}'),
        (200, b"[]"),
        (200, b"not json"),
    ],
)
def test_anything_but_recorded_is_not_delivered(answer: Any) -> None:
    client, _ = reporter(answer)
    assert client.report_fill(FILL) is False
    assert client.report_open_orders([PLACED], SIGNAL) is False
    assert client.report_closed_order(PLACED) is False
    assert client.report_signal(SEEN) is False
    assert client.heartbeat() is False


def test_the_sign_of_life_carries_the_account_only() -> None:
    client, fake = reporter((200, b'{"recorded": true, "result": "recorded"}'))
    assert client.heartbeat() is True
    assert fake.paths() == ["/v1/practice/heartbeat"]
    PracticeHeartbeat.model_validate_json(fake.sent[0][1])
    assert json.loads(fake.sent[0][1]) == {"account_id": ACCOUNT}


def test_the_open_orders_are_reported_in_the_contracts_notation() -> None:
    client, fake = reporter((200, b'{"recorded": true, "result": "recorded"}'))
    market = replace(PLACED, order_ref="x", side="sell", order_type="market", price=None)
    assert client.report_open_orders([PLACED, market], FILL.filled_at)
    assert client.report_open_orders([], SIGNAL)
    first, second = (PracticeOrders.model_validate_json(sent[1]) for sent in fake.sent)
    assert [(o.order_type, o.price) for o in first.open_orders] == [
        ("limit", "100.20000000"),
        ("market", None),
    ]
    assert first.listed_at == SIGNAL and second.open_orders == []


def test_a_list_the_books_ignored_is_not_delivered_but_a_repeated_fill_is() -> None:
    client, _ = reporter((200, b'{"recorded": true, "result": "duplicate"}'))
    assert client.report_open_orders([PLACED], SIGNAL) is False  # TD-45
    assert client.report_fill(FILL) is True
    assert client.report_closed_order(PLACED) is True


def test_a_closed_exit_order_is_reported_in_the_contracts_notation() -> None:
    client, fake = reporter((200, b'{"recorded": true, "result": "recorded"}'))
    stop = replace(PLACED, side="sell", order_type="stop", client_order_id=None)
    assert client.report_closed_order(stop) is True
    sent = PracticeClosedOrder.model_validate_json(fake.sent[0][1])
    assert (str(sent.account_id), sent.order.order_type, sent.order.price) == (
        ACCOUNT,
        "stop",
        "100.20000000",
    )


def test_an_unverified_answer_is_not_delivered() -> None:
    client, _ = reporter((200, b'{"recorded": true}'), signed_by(b"x" * 40))
    assert client.report_fill(FILL) is False


# TD-75: approvals the bot will not use ------------------------------------------------------------

UNUSED = "/v1/practice/unused-approvals"
TAKEN = (200, b'{"recorded": true, "result": "recorded"}')


def giving_back(
    answer: Any = TAKEN, clock: Clock | None = None, **script: Any
) -> tuple[HttpRiskClient, Fake]:
    fake = Fake(**script)
    fake.answers[UNUSED] = answer
    return client(fake, clock), fake


def asked(fake: Fake, path: str = "/v1/approvals") -> list[str]:
    """The request ids sent to ``path``, in order."""
    return [json.loads(body)["request_id"] for p, body, *_ in fake.sent if p == path]


@pytest.mark.parametrize(
    "answer",
    [
        TimeoutError("slow"),
        (503, approve_body()),
        (200, b"not json"),
        (200, approve_body(quantity="0")),
    ],
)
def test_a_request_without_a_usable_answer_is_given_back(answer: Any) -> None:
    risk, fake = giving_back(approvals=answer)
    assert not is_approved(risk.size(entry()))
    assert risk.return_unused() == 0
    assert asked(fake, UNUSED) == asked(fake) and len(asked(fake)) == 1
    PracticeUnusedApproval.model_validate_json(fake.sent[-1][1])
    assert risk.return_unused() == 0 and len(asked(fake, UNUSED)) == 1  # said once


def test_an_unverified_approval_is_given_back() -> None:
    risk, fake = giving_back(signer=signed_by(b"x" * 40))
    assert not is_approved(risk.size(entry()))
    assert risk.return_unused() == 1  # this answer is not verified either: it is sent again
    fake.signer = signed_by(KEY)
    assert risk.return_unused() == 0
    assert asked(fake, UNUSED) == asked(fake) * 2


def test_a_verified_refusal_and_an_unsent_request_give_nothing_back() -> None:
    risk, fake = giving_back(approvals=(200, approve_body(decision="refuse")))
    risk.size(entry())
    risk.size(entry(signal_ts=None))
    assert risk.return_unused() == 0 and UNUSED not in fake.paths()


def test_a_used_approval_is_not_given_back() -> None:
    risk, fake = giving_back()
    risk.size(entry())
    decision = risk.approve(entry("0.1"))
    assert is_approved(decision) and decision.request_id == asked(fake)[0]
    assert risk.return_unused() == 0 and UNUSED not in fake.paths()


@pytest.mark.parametrize(
    ("change", "halt", "late"),
    [
        ({"quantity": "0.6"}, CLEAR, 0.0),
        ({"entry_price": Decimal("100.01")}, CLEAR, 0.0),
        ({}, CLEAR, 11.0),
        ({}, (200, b'{"halted": true, "reasons": ["account_halt:L2"]}'), 0.0),
        ({}, TimeoutError(), 0.0),
    ],
)
def test_an_approval_the_last_check_refuses_is_given_back(
    change: dict[str, Any], halt: Any, late: float
) -> None:
    clock = Clock()
    risk, fake = giving_back(clock=clock, halt=halt)
    risk.size(entry())
    clock.now += late
    assert not is_approved(risk.approve(entry(**{"quantity": "0.1", **change})))
    assert UNUSED not in fake.paths()  # nothing is sent in the middle of an entry
    assert risk.return_unused() == 0 and asked(fake, UNUSED) == asked(fake)


def test_an_approval_nobody_used_is_forgotten_before_it_is_given_back() -> None:
    risk, fake = giving_back()
    risk.size(entry())
    first = asked(fake)[0]
    risk.size(entry())  # replaces it
    found: list[str] = []

    def during(*args: Any) -> Any:
        found.append(risk.approve(entry("0.1")).reason)
        return fake(*args)

    risk._transport = during
    assert risk.return_unused() == 0
    assert found == ["approval_missing"] * 2  # already forgotten while the report is on its way
    assert asked(fake, UNUSED) == asked(fake) and asked(fake)[0] == first


@pytest.mark.parametrize("status", [200, 400, 403, 409])
def test_a_final_answer_ends_the_report(status: int) -> None:
    risk, fake = giving_back((status, b'{"recorded": false}'))
    risk.size(entry())
    assert (risk.return_unused(), risk.return_unused(), len(asked(fake, UNUSED))) == (0, 0, 1)


@pytest.mark.parametrize("answer", [OSError("down"), (401, b"{}"), (500, b""), (503, b"{}")])
def test_the_reports_stop_at_the_first_that_does_not_arrive(answer: Any) -> None:
    risk, fake = giving_back(answer)
    for _ in range(3):
        risk.size(entry())
    assert risk.return_unused() == 3
    assert asked(fake, UNUSED) == asked(fake)[:1]
    fake.answers[UNUSED] = TAKEN
    assert risk.return_unused() == 0
    assert asked(fake, UNUSED)[1:] == asked(fake)  # oldest first


def test_slow_reports_take_one_timeout_in_a_loop_at_most() -> None:
    clock = Clock()
    risk, fake = giving_back(clock=clock)
    for _ in range(3):
        risk.size(entry())

    def slow(*args: Any) -> Any:
        clock.now += 0.6
        return fake(*args)

    risk._transport = slow
    assert risk.return_unused() == 1 and risk.return_unused() == 0


def test_a_report_is_dropped_once_the_service_has_stopped_counting() -> None:
    clock = Clock()
    risk, fake = giving_back(OSError("down"), clock)
    risk.size(entry())
    assert risk.return_unused() == 1
    clock.now += 15 * 60
    assert risk.return_unused() == 1
    clock.now += 0.1
    assert risk.return_unused() == 0 and len(asked(fake, UNUSED)) == 2


# S4-23: the approved configurations in force ------------------------------------------------------


class Configurations(Fake):
    """Answers the question about approved configurations; ``None`` echoes the request id."""

    def __init__(self, status: int = 200, raw: bytes | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.status, self.raw = status, raw

    def __call__(
        self, url: str, body: bytes, headers: Mapping[str, str], timeout: float
    ) -> tuple[int, Mapping[str, str], bytes]:
        asked = json.loads(body)["request_id"]
        raw = self.raw
        if raw is None:
            raw = json.dumps({"request_id": asked, "configurations": [], "invalid": 0}).encode()
        self.answers[risk_http.CONFIGURATIONS_PATH] = (self.status, raw)
        return super().__call__(url, body, headers, timeout)


def test_the_configurations_are_asked_for_this_account_with_a_fresh_id() -> None:
    fake = Configurations()
    risk = client(fake)
    first, second = risk.configurations(), risk.configurations()
    assert first is not None and second is not None
    assert (first["configurations"], first["invalid"]) == ([], 0)
    asked = [json.loads(body) for _, body, *_ in fake.sent]
    assert [set(a) for a in asked] == [{"account_id", "request_id"}] * 2
    assert asked[0]["account_id"] == ACCOUNT
    assert asked[0]["request_id"] == first["request_id"] != second["request_id"]
    assert fake.paths() == ["/v1/strategy-configurations"] * 2


@pytest.mark.parametrize(
    "fake",
    [
        Configurations(status=503),
        Configurations(status=403),
        Configurations(raw=b"not json"),
        Configurations(raw=b"[]"),
        Configurations(raw=b'{"configurations": [], "invalid": 0}'),
        Configurations(raw=b'{"request_id": "another", "configurations": [], "invalid": 0}'),
        Configurations(signer=signed_by(b"x" * 40)),
    ],
    ids=["503", "403", "not json", "a list", "no id", "a replayed answer", "another key"],
)
def test_an_answer_that_is_not_verified_and_ours_is_no_answer(fake: Fake) -> None:
    assert client(fake).configurations() is None
