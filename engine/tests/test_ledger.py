"""S4-13 Part A: ledger arithmetic, the sweep amount and the ratio (known answers, Decimal only)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from engine.ledger import accounting, sweep
from engine.ledger.accounting import FillRow, Posting, replay
from engine.ledger.weekly import week_of
from tradecore.nofloat import main as nofloat

D = Decimal
AT = datetime(2026, 12, 21, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]


def fill(  # noqa: PLR0913, PLR0917 - one fill's columns
    n: int,
    side: Literal["buy", "sell"],
    quantity: str,
    price: str,
    fee: str = "0",
    asset: str = "USDT",
    pair: str = "BTC/USDT",
) -> FillRow:
    return FillRow(n, pair, side, D(quantity), D(price), D(fee), asset, AT)


def pnl(postings: tuple[Posting, ...]) -> list[Decimal]:
    return [p.amount for p in postings if p.entry_type == "realised_pnl"]


def test_a_buy_realises_nothing_and_a_sell_is_net_of_both_fees() -> None:
    """Buy 2 at 100 (fee 1): cost 201. Sell 1 at 120 (fee 0.60): 120 - 0.60 - 100.50 = 18.90."""
    out = replay([fill(1, "buy", "2", "100", "1"), fill(2, "sell", "1", "120", "0.60")])
    assert pnl(out.postings) == [D("18.90")]
    assert (out.quantity("BTC"), out.open_cost) == (D(1), D("100.50"))
    fees = [(p.amount, p.currency, p.reference) for p in out.postings if p.entry_type == "fee"]
    assert fees == [(D(-1), "USDT", "fill:1"), (D("-0.60"), "USDT", "fill:2")]
    assert all(p.details["included_in_pnl"] is True for p in out.postings if p.entry_type == "fee")


def test_average_cost_over_two_buys_and_a_loss() -> None:
    """1 at 100 and 3 at 200: average 175. Sell 2 at 150: 300 - 350 = -50."""
    out = replay(
        [fill(1, "buy", "1", "100"), fill(2, "buy", "3", "200"), fill(3, "sell", "2", "150")]
    )
    assert pnl(out.postings) == [D(-50)]
    assert out.open_cost == D(350)


def test_a_base_asset_fee_reduces_the_quantity_received() -> None:
    """Buy 1 at 100 with 0.01 BTC fee: 0.99 held at cost 100. Sell it all at 110: 108.90 - 100."""
    out = replay([fill(1, "buy", "1", "100", "0.01", "BTC"), fill(2, "sell", "0.99", "110")])
    assert pnl(out.postings) == [D("8.90")]
    assert (out.quantity("BTC"), out.open_cost) == (D(0), D(0))
    (fee,) = [p for p in out.postings if p.entry_type == "fee"]
    assert (fee.amount, fee.currency, D(str(fee.details["usdt_value"]))) == (
        D("-0.01"),
        "BTC",
        D(1),
    )


def test_a_third_asset_fee_uses_the_given_rate_and_is_never_guessed() -> None:
    fills = [fill(1, "buy", "1", "100", "0.001", "BNB"), fill(2, "sell", "1", "100")]
    out = replay(fills, rate=lambda asset, at: D(600))
    assert pnl(out.postings) == [D("-0.60")]
    with pytest.raises(accounting.UnvaluedFeeError):
        replay(fills)  # no approved source of the BNB price


@pytest.mark.parametrize("bad", ["0", "-1", "NaN", "Infinity"])
def test_a_rate_that_is_not_a_price_is_refused(bad: str) -> None:
    fills = [fill(1, "buy", "1", "100", "0.001", "BNB")]
    with pytest.raises(accounting.UnvaluedFeeError):
        replay(fills, rate=lambda asset, at: D(bad))


def test_selling_more_than_was_bought_has_no_known_cost() -> None:
    with pytest.raises(accounting.UnknownCostError) as error:
        replay([fill(1, "buy", "1", "100"), fill(7, "sell", "1.00000001", "100")])
    assert (error.value.fill_id, error.value.reason) == (7, "unknown_cost")


def test_pairs_never_share_a_cost() -> None:
    out = replay(
        [
            fill(1, "buy", "1", "100"),
            fill(2, "buy", "1", "10", pair="ETH/USDT"),
            fill(3, "sell", "1", "11", pair="ETH/USDT"),
        ]
    )
    assert pnl(out.postings) == [D(1)] and out.quantity("BTC") == 1


amounts = st.integers(1, 10**6).map(lambda n: D(n).scaleb(-4))


@given(st.lists(st.tuples(st.booleans(), amounts, amounts, amounts), max_size=20))
def test_the_cash_always_adds_up(moves: list[tuple[bool, Decimal, Decimal, Decimal]]) -> None:
    """P&L less the change in open cost is exactly the USDT that moved; a prefix never changes."""
    fills: list[FillRow] = []
    held = cash = D(0)
    for n, (buy, quantity, price, fee) in enumerate(moves, 1):
        if not buy and quantity > held:
            continue
        held += quantity if buy else -quantity
        cash += (-quantity * price if buy else quantity * price) - fee
        side: Literal["buy", "sell"] = "buy" if buy else "sell"
        fills.append(FillRow(n, "BTC/USDT", side, quantity, price, fee, "USDT", AT))
    out = replay(fills)
    assert sum(pnl(out.postings), D(0)) - out.open_cost == cash
    assert out.quantity("BTC") == held
    before = replay(fills[:-1]).postings
    assert out.postings[: len(before)] == before


# The sweep amount and the ratio ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("profit", "ratio", "free", "expected"),
    [
        ("100", "0.5", "1000", "50.00"),
        ("100", "0.5", "10", "10.00"),  # capped by the free USDT
        ("0.01", "0.5", "1000", "0.00"),  # 0.005 rounds down
        ("0.018", "0.5", "1000", "0.00"),  # 0.009 rounds down
        ("20.038", "0.5", "1000", "10.01"),  # 10.019 rounds down
        ("100", "1", "10.999", "10.99"),  # the cap is rounded down too
        ("-5", "0.5", "1000", "0.00"),
        ("0", "0.5", "1000", "0.00"),
        ("100", "0.5", "0", "0.00"),
        ("100", "0.5", "-1", "0.00"),
    ],
)
def test_the_instruction_amount(profit: str, ratio: str, free: str, expected: str) -> None:
    assert str(sweep.instruction_amount(D(profit), D(ratio), D(free))) == expected


@given(amounts, st.integers(1, 100).map(lambda n: D(n) / 100), amounts)
def test_an_instruction_never_exceeds_free_usdt_nor_the_share(
    profit: Decimal, ratio: Decimal, free: Decimal
) -> None:
    amount = sweep.instruction_amount(profit, ratio, free)
    assert 0 <= amount <= free and amount <= profit * ratio


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "# profit_split_ratio = ''",
        'profit_split_ratio = ""',
        "profit_split_ratio = 0.5",  # a number, not a string
        'profit_split_ratio = "half"',
        'profit_split_ratio = "1e-1"',
        'profit_split_ratio = "NaN"',
        "not toml [",
    ],
)
def test_o1_unset_or_unparseable_is_undecided(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "capital.toml"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert sweep.split_ratio(path) is None


@pytest.mark.parametrize("value", ["0", "-0.5", "1.000001", "50"])
def test_a_ratio_outside_the_range_is_refused(tmp_path: Path, value: str) -> None:
    path = tmp_path / "capital.toml"
    path.write_text(f'profit_split_ratio = "{value}"', encoding="utf-8")
    with pytest.raises(sweep.RatioError):
        sweep.split_ratio(path)
    with pytest.raises(sweep.RatioError):
        sweep.instruction_amount(D(1), D(value), D(1))


def test_a_ratio_in_range_is_read_exactly(tmp_path: Path) -> None:
    path = tmp_path / "capital.toml"
    path.write_text('profit_split_ratio = "0.25"', encoding="utf-8")
    assert sweep.split_ratio(path) == D("0.25")


def test_the_repository_sets_no_ratio() -> None:
    """O1 is the owner's decision: no config value and no default is committed."""
    assert sweep.split_ratio() is None
    assert sweep.split_ratio(ROOT / "config" / "capital.example.toml") is None


def test_the_ledger_code_uses_no_float() -> None:
    assert nofloat([str(ROOT / "engine" / "ledger")]) == 0


def test_the_week_is_the_iso_week_in_utc() -> None:
    assert week_of(datetime(2026, 12, 27, 23, 59, tzinfo=UTC)) == "2026-W52"
    assert week_of(datetime(2026, 12, 28, tzinfo=UTC)) == "2026-W53"
    assert week_of(datetime(2027, 1, 3, 12, tzinfo=UTC)) == "2026-W53"
