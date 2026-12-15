"""S4-16 (#265 finding L2): cursor parsing without a database."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradeapi.errors import ApiError
from tradeapi.orders import routes

AT = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize("key", [2**63, 2**63 + 1, 10**19 - 1])
def test_a_fill_id_beyond_bigint_is_an_invalid_cursor(key: int) -> None:
    with pytest.raises(ApiError) as refused:
        routes.fill_cursor(routes.encode_cursor(AT, key))
    assert (refused.value.status, refused.value.code) == (422, "invalid_cursor")


@pytest.mark.parametrize("key", [0, 1, 2**63 - 1])
def test_a_fill_id_within_bigint_is_accepted(key: int) -> None:
    assert routes.fill_cursor(routes.encode_cursor(AT, key)) == (AT, key)
