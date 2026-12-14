"""TD-03: which address the auth rate limit counts (``tradeapi.client_ip``), without services."""

from __future__ import annotations

from ipaddress import IPv4Address, IPv6Address

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from tradeapi.client_ip import MAX_HOPS, ClientAddress, bucket, client_address, parse_networks
from tradeapi.settings import invalid_setting_names

from .conftest import make_settings

WEB = parse_networks(["10.231.27.10/32"])
TWO = parse_networks(["10.231.27.10/32", "192.0.2.0/24"])
V6 = parse_networks(["fd00:27::/64"])


# No proxy configured: today's behaviour -----------------------------------------------------------


def test_with_no_trusted_proxy_the_header_is_ignored() -> None:
    assert client_address("10.231.27.10", ["203.0.113.9"], ()) == ClientAddress("10.231.27.10")


def test_an_untrusted_peer_cannot_choose_its_address() -> None:
    forged = client_address("198.51.100.4", ["203.0.113.9"], WEB)
    assert forged == ClientAddress("198.51.100.4")


# A trusted peer -----------------------------------------------------------------------------------


def test_one_hop_through_the_web_server() -> None:
    assert client_address("10.231.27.10", ["203.0.113.9"], WEB) == ClientAddress("203.0.113.9")


def test_the_right_most_untrusted_entry_wins_over_forged_left_entries() -> None:
    # A browser can send its own X-Forwarded-For; only the entry the trusted hop added counts.
    header = ["1.1.1.1, 8.8.8.8, 203.0.113.9"]
    assert client_address("10.231.27.10", header, WEB).address == "203.0.113.9"


def test_several_trusted_hops_are_skipped() -> None:
    header = ["203.0.113.9, 192.0.2.7"]  # client, then a trusted load balancer
    assert client_address("10.231.27.10", header, TWO).address == "203.0.113.9"


def test_several_header_lines_are_read_in_order() -> None:
    header = ["203.0.113.9", "192.0.2.7"]
    assert client_address("10.231.27.10", header, TWO).address == "203.0.113.9"


@pytest.mark.parametrize(
    ("header", "problem"),
    [
        ([], "missing"),
        (["not-an-ip"], "malformed"),
        (["203.0.113.9, "], "malformed"),  # an empty entry
        (["203.0.113.9:443"], "malformed"),  # a port is not an address
        (["203.0.113.9, unknown"], "malformed"),
        ([", ".join(["203.0.113.9"] * (MAX_HOPS + 1))], "too_many_hops"),
        (["10.231.27.10"], "only_proxies"),
    ],
)
def test_an_unusable_header_falls_back_to_the_peer(header: list[str], problem: str) -> None:
    assert client_address("10.231.27.10", header, WEB) == ClientAddress("10.231.27.10", problem)  # type: ignore[arg-type]


def test_ipv6_proxy_and_client() -> None:
    resolved = client_address("fd00:27::10", ["2001:db8::7"], V6)
    assert resolved == ClientAddress("2001:db8::7")


def test_ipv4_mapped_addresses_count_as_ipv4() -> None:
    # Node.js reports IPv4 peers as ::ffff:a.b.c.d; one client must be one bucket.
    mapped = client_address("::ffff:10.231.27.10", ["::ffff:203.0.113.9"], WEB)
    assert mapped == ClientAddress("203.0.113.9")
    assert client_address("::ffff:198.51.100.4", [], ()) == ClientAddress("198.51.100.4")


def test_an_unparseable_peer_is_used_as_is_and_never_trusted() -> None:
    assert client_address("testclient", ["203.0.113.9"], WEB) == ClientAddress("testclient")
    assert client_address(None, ["203.0.113.9"], WEB) == ClientAddress("unknown")


# Properties ---------------------------------------------------------------------------------------

v4 = st.integers(min_value=0, max_value=2**32 - 1).map(lambda n: str(IPv4Address(n)))
v6 = st.integers(min_value=0, max_value=2**128 - 1).map(lambda n: str(IPv6Address(n)))
anything = st.lists(st.text(max_size=40), max_size=5)


@given(peer=v4, header=anything)
def test_property_an_untrusted_peer_is_always_itself(peer: str, header: list[str]) -> None:
    if IPv4Address(peer) in WEB[0]:
        return
    assert client_address(peer, header, WEB) == ClientAddress(peer)


@given(forged=st.lists(v4 | v6, max_size=8), client=v4)
def test_property_forged_entries_never_change_the_answer(forged: list[str], client: str) -> None:
    if IPv4Address(client) in WEB[0]:
        return
    header = [", ".join([*forged, client])] if len(forged) < MAX_HOPS else [client]
    assert client_address("10.231.27.10", header, WEB).address == client


# Settings -----------------------------------------------------------------------------------------


def test_the_setting_is_empty_by_default() -> None:
    assert make_settings().trusted_proxies == ()


def test_the_setting_reads_comma_separated_cidrs() -> None:
    settings = make_settings(TRUSTED_PROXIES=" 10.231.27.10/32 , fd00:27::/64,")
    assert [str(n) for n in settings.trusted_proxies] == ["10.231.27.10/32", "fd00:27::/64"]


@pytest.mark.parametrize("value", ["10.231.27.10/24", "not-a-cidr", "10.0.0.0/33", "*"])
def test_an_invalid_setting_stops_the_app_without_echoing_it(value: str) -> None:
    with pytest.raises(ValidationError) as raised:
        make_settings(TRUSTED_PROXIES=value)
    assert invalid_setting_names(raised.value) == ["TRUSTED_PROXIES"]
    assert value not in str(raised.value.errors(include_input=False))


def test_parse_networks_refuses_host_bits_instead_of_widening() -> None:
    with pytest.raises(ValueError, match="zero host bits") as raised:
        parse_networks(["10.231.27.10/24"])
    assert "10.231" not in str(raised.value)


# TD-12: IPv6 clients count as their /64 -----------------------------------------------------------


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::ffff:203.0.113.9", "203.0.113.9"),
        ("203.0.113.9", "203.0.113.9"),
        ("unknown", "unknown"),
    ],
)
def test_bucket_groups_ipv6_by_64_and_keeps_ipv4_exact(address: str, expected: str) -> None:
    assert bucket(address) == expected


@given(
    st.integers(min_value=0, max_value=2**128 - 1), st.integers(min_value=0, max_value=2**64 - 1)
)
def test_every_address_of_a_64_shares_one_bucket(base: int, host: int) -> None:
    network = base & ~(2**64 - 1)
    first, other = IPv6Address(network), IPv6Address(network | host)
    if first.ipv4_mapped is not None or other.ipv4_mapped is not None:
        return  # IPv4-mapped space is IPv4 (exact), covered above
    assert bucket(str(first)) == bucket(str(other))


@given(st.integers(min_value=0, max_value=2**32 - 1), st.integers(min_value=1, max_value=2**32 - 1))
def test_distinct_ipv4_addresses_never_share_a_bucket(a: int, delta: int) -> None:
    b = (a + delta) % 2**32
    assert bucket(str(IPv4Address(a))) != bucket(str(IPv4Address(b)))
