"""Is there any way out of this container? ``afrikafx practice-test`` asks before each part.

Prints ``no way out`` and ends with 0 only if nothing but the inner interface can carry traffic
(S7-09). Some kernels, Docker Desktop's too as far as we know, give every container placeholder
tunnels (``tunl0``, ``sit0``). They are down, and a program without capabilities cannot bring one
up, so only what is up counts.
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path
from typing import Final

IFF_UP: Final = 1
INNER: Final = "lo"
OUTSIDE: Final = ("1.1.1.1", 443)


def ways_out(root: Path = Path("/")) -> list[str]:
    """What could carry traffic, by name. Anything that cannot be read is an error, never "no"."""
    found = [
        f"the network interface {device.name} is up"
        for device in sorted((root / "sys/class/net").iterdir())
        if device.name != INNER and int((device / "flags").read_text(), 16) & IFF_UP
    ]
    routes = (root / "proc/net/route").read_text().splitlines()[1:]  # below its heading
    names = {line.split()[0] for line in routes if line.strip()}
    six = root / "proc/net/ipv6_route"  # missing where IPv6 is switched off
    if six.exists():
        names |= {line.split()[-1] for line in six.read_text().splitlines() if line.strip()}
    return found + [f"a route leaves by {name}" for name in sorted(names - {INNER})]


def main() -> int:
    found = ways_out()
    try:
        socket.create_connection(OUTSIDE, timeout=5).close()
    except OSError:
        pass
    else:
        found.append("a connection to the internet was made")
    sys.stdout.write(("; ".join(found) or "no way out") + "\n")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
