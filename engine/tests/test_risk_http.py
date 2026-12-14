"""S4-09 / TD-21: the HTTP risk client on the host (no Freqtrade): signing, notations, failures.

Every refusal is a :class:`RiskDecision` with a fixed reason; nothing raises. The transport is a
fake that records what was sent; no network is used.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from riskengine import auth
from riskengine.contracts import ApprovalRequest, ApprovalResponse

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
        "approval_id": APPROVAL_ID,
    }
    body.update(overrides)
    return json.dumps(body).encode()


CLEAR = (200, b'{"halted": false, "reasons": []}')


class Fake:
    """Answers each path from a script; records (path, body, headers, timeout)."""

    def __init__(self, approvals: Any = None, halt: Any = CLEAR) -> None:
        approvals = (200, approve_body()) if approvals is None else approvals
        self.answers = {"/v1/approvals": approvals, "/v1/halt-check": halt}
        self.sent: list[tuple[str, bytes, Mapping[str, str], float]] = []

    def __call__(
        self, url: str, body: bytes, headers: Mapping[str, str], timeout: float
    ) -> tuple[int, bytes]:
        path = "/" + url.split("/", 3)[3]
        self.sent.append((path, body, headers, timeout))
        answer = self.answers[path]
        if isinstance(answer, BaseException):
            raise answer
        return answer  # type: ignore[no-any-return]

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
    assert json.loads(fake.sent[1][1]) == {"account_id": ACCOUNT}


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


def test_the_urllib_transport_refuses_redirects_and_reports_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import urllib.error  # noqa: PLC0415
    from email.message import Message  # noqa: PLC0415

    def raising(*_: object, **__: object) -> Any:
        raise urllib.error.HTTPError("http://r", 307, "redirect", Message(), None)

    monkeypatch.setattr(risk_http._OPENER, "open", raising)
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0) == (307, b"")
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
    class Answer:
        status = 200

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

    monkeypatch.setattr(risk_http._OPENER, "open", opening)
    assert risk_http.urllib_transport("http://r/v1/approvals", b"{}", {}, 1.0) == (200, b"{}")
    assert seen == [("http://r/v1/approvals", "POST", 1.0)]
