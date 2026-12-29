"""Build ``api/src/tradeapi/auth/leaked_passwords.bin`` from a public list (TD-31 Part B, A82).

Run by hand, never at build or run time; it reads a file and asks no network::

    uv run python api/scripts/build_leaked_passwords.py <downloaded list>

Source (MIT, the SecLists collection; the licence text is in ``leaked_passwords.LICENSE.txt``)::

    https://github.com/danielmiessler/SecLists, release 2026.2,
    commit 145f1f45ba7bc5fd6b3966d3a79bf95654deb20e,
    Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt

Only entries that our own rule would accept (12 characters or more) are kept, each as the first 8
bytes of its SHA-256, sorted. No readable password enters the repository.
"""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from tradeapi.auth.leaked import DIGEST_BYTES, LIST_FILE, digest
from tradeapi.auth.passwords import MIN_PASSWORD_LENGTH

SOURCE_SHA256: Final = "424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51"


def build(entries: Iterable[str]) -> bytes:
    """The sorted, distinct digests of the entries that are long enough."""
    return b"".join(sorted({digest(e) for e in entries if len(e) >= MIN_PASSWORD_LENGTH}))


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stderr.write("usage: build_leaked_passwords.py <downloaded list>\n")
        return 2
    raw = Path(argv[0]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        sys.stderr.write("this is not the pinned list: nothing was written\n")
        return 1
    # Split at line feeds only: str.splitlines() would also cut inside an entry.
    built = build(raw.decode("utf-8").removesuffix("\n").split("\n"))
    LIST_FILE.write_bytes(built)
    sys.stdout.write(
        f"{LIST_FILE.name}: {len(built) // DIGEST_BYTES} entries, {len(built)} bytes,"
        f" sha256 {hashlib.sha256(built).hexdigest()}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
