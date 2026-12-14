"""The client address the auth rate limit and lockout count (TD-03).

One rule, in one function:

- With no trusted proxy configured (``TRUSTED_PROXIES`` empty, the default), the socket peer is the
  client and every forwarded header is ignored. This is the S2-03 behaviour.
- When the peer is a trusted proxy, the client is the right-most ``X-Forwarded-For`` address that
  is not itself a trusted proxy. A header from an untrusted peer is ignored, so a client cannot
  pick its own rate-limit bucket by sending one.
- A missing or malformed header from a trusted peer, more than ``MAX_HOPS`` entries, or a header
  made only of trusted proxies falls back to the peer (the shared bucket: safe, never a bypass),
  with a ``problem`` the caller logs once per request. Raw values are never logged.

IPv4-mapped IPv6 addresses (``::ffff:203.0.113.9``, as Node.js reports IPv4 peers) are compared and
returned as IPv4, so one client is one bucket whichever form a hop wrote.

TD-12: an IPv6 client usually holds a whole /64 (SLAAC, privacy addresses), so stepping through
it must not give it a fresh bucket each time. ``bucket`` reduces an IPv6 address to its /64 before
the address is hashed for the per-address limit and the (email, address) pair; IPv4 stays exact.

The dashboard's Next.js server is the only proxy in the stack, and it does not forward the
client address by itself; ``web/forwarded-for.mjs`` overwrites ``X-Forwarded-For`` with its TCP
peer (TD-03, recorded in the PR).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network
from typing import Final, Literal

__all__ = [
    "MAX_HOPS",
    "ClientAddress",
    "Network",
    "bucket",
    "client_address",
    "parse_networks",
]

Network = IPv4Network | IPv6Network
Address = IPv4Address | IPv6Address
Problem = Literal["missing", "malformed", "too_many_hops", "only_proxies"]
MAX_HOPS: Final = 16


@dataclass(frozen=True)
class ClientAddress:
    """The address to count, and why the peer was used if a forwarded header was not."""

    address: str
    problem: Problem | None = None


def parse_networks(values: Iterable[str]) -> tuple[Network, ...]:
    """CIDRs (or bare addresses) as networks; raises ``ValueError`` without echoing the value.

    Host bits must be zero (``strict``), so a typo such as ``10.0.0.5/24`` is refused rather than
    silently widened to the whole /24.
    """
    networks: list[Network] = []
    for raw in values:
        text = raw.strip()
        if not text:
            continue
        try:
            networks.append(ip_network(text, strict=True))
        except ValueError:
            raise ValueError(
                "each entry must be an IP address or CIDR with zero host bits"
            ) from None
    return tuple(networks)


def _address(text: str) -> Address | None:
    try:
        parsed = ip_address(text.strip())
    except ValueError:
        return None
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped is not None:
        return parsed.ipv4_mapped
    return parsed


def _trusted(address: Address, trusted: Sequence[Network]) -> bool:
    return any(address.version == net.version and address in net for net in trusted)


def client_address(
    peer: str | None, forwarded_for: Sequence[str], trusted: Sequence[Network]
) -> ClientAddress:
    """The client to count; ``forwarded_for`` is every ``X-Forwarded-For`` value, in order."""
    peer_address = _address(peer) if peer else None
    fallback = str(peer_address) if peer_address is not None else (peer or "unknown")
    if peer_address is None or not trusted or not _trusted(peer_address, trusted):
        return ClientAddress(fallback)
    entries = [e for value in forwarded_for for e in value.split(",")]
    if not entries:
        return ClientAddress(fallback, "missing")
    if len(entries) > MAX_HOPS:
        return ClientAddress(fallback, "too_many_hops")
    parsed = [_address(e) for e in entries]
    addresses = [a for a in parsed if a is not None]
    if len(addresses) != len(parsed):
        return ClientAddress(fallback, "malformed")
    for address in reversed(addresses):
        if not _trusted(address, trusted):
            return ClientAddress(str(address))
    return ClientAddress(fallback, "only_proxies")


IPV6_PREFIX: Final = 64


def bucket(address: str) -> str:
    """The rate-limit bucket of a resolved client address (TD-12).

    IPv6 is reduced to its /64 (``2001:db8:1:2::/64``); IPv4, including IPv4-mapped IPv6, stays
    exact. Anything that is not an address (the ``unknown`` fallback) is returned unchanged.
    """
    parsed = _address(address)
    if parsed is None:
        return address
    if isinstance(parsed, IPv6Address):
        prefix = IPv6Network((parsed.packed, IPV6_PREFIX), strict=False)
        return str(prefix)
    return str(parsed)
