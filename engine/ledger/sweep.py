"""The sweep instruction's arithmetic and its ratio (S4-13 Part A; ADR-002, FR-26, FR-27).

``amount = min(realised profit since the last sweep x ratio, free USDT)``, ``Decimal``, rounded
**down** to 0.01. It is advice: the owner moves the money by hand and confirms it. No key with
transfer permission exists (A8, ADR-002).

The ratio (O1) comes only from ``profit_split_ratio`` in ``config/capital.toml``. **It has no
default.** A missing file, a missing key, or a value that does not parse as a decimal string is
"O1 undecided": no instruction. A value that parses but is outside (0, 1] is refused.
"""

from __future__ import annotations

import re
import tomllib
from decimal import ROUND_DOWN, Decimal, localcontext
from pathlib import Path
from typing import Final

__all__ = ["CAPITAL_CONFIG", "CENT", "RatioError", "instruction_amount", "split_ratio"]

CAPITAL_CONFIG: Final = Path(__file__).resolve().parents[2] / "config" / "capital.toml"
CENT: Final = Decimal("0.01")
_DECIMAL: Final = re.compile(r"^-?\d{1,20}(\.\d{1,18})?$")


class RatioError(ValueError):
    """A ratio was set but is outside (0, 1]: nothing is instructed until it is corrected."""


def split_ratio(path: Path = CAPITAL_CONFIG) -> Decimal | None:
    """The approved ratio, or None (O1 undecided). Raises :class:`RatioError` outside (0, 1]."""
    try:
        value = tomllib.loads(path.read_text(encoding="utf-8")).get("profit_split_ratio")
    except (OSError, ValueError):
        return None
    if not isinstance(value, str) or not _DECIMAL.fullmatch(value):
        return None  # a TOML number is not accepted: values are strings, parsed exactly
    ratio = Decimal(value)
    if not Decimal(0) < ratio <= Decimal(1):
        raise RatioError("profit_split_ratio must be above 0 and at most 1")
    return ratio


def instruction_amount(profit: Decimal, ratio: Decimal, free_usdt: Decimal) -> Decimal:
    """USDT to move; zero when there is no realised profit or no free USDT. Never rounded up."""
    if not Decimal(0) < ratio <= Decimal(1):
        raise RatioError("the ratio must be above 0 and at most 1")
    if profit <= 0 or free_usdt <= 0:
        return Decimal("0.00")
    with localcontext() as context:
        context.prec = 60
        return min(profit * ratio, free_usdt).quantize(CENT, rounding=ROUND_DOWN)
