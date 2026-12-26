"""Which kind of browser a session belongs to (TD-32): two words from a fixed list.

The ``User-Agent`` header is written by the client, so it is only a hint for the user's own session
list and never decides anything. The raw header is never stored or logged.
"""

from __future__ import annotations

from typing import Final

__all__ = ["agent_class"]

# The first match wins: Edge also says "Chrome", Chrome also says "Safari", Android says "Linux".
BROWSERS: Final = (
    ("edg", "edge"),
    ("firefox/", "firefox"),
    ("fxios/", "firefox"),
    ("chrome/", "chrome"),
    ("crios/", "chrome"),
    ("safari/", "safari"),
)
SYSTEMS: Final = (
    ("android", "android"),
    ("iphone", "ios"),
    ("ipad", "ios"),
    ("windows", "windows"),
    ("mac os x", "macos"),
    ("linux", "linux"),
)


def _first(header: str, table: tuple[tuple[str, str], ...]) -> str:
    return next((name for mark, name in table if mark in header), "other")


def agent_class(header: str | None) -> str:
    """For example ``"chrome windows"``; ``"other other"`` when nothing is recognised."""
    lowered = (header or "").lower()
    return f"{_first(lowered, BROWSERS)} {_first(lowered, SYSTEMS)}"
