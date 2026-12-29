"""One SHA-256 over all the code that decides a strategy's trades (S4-28, #426; ADR-019).

A passed strategy test counts only for the code it ran. The research records this hash with its
result, and the risk service will compute it from the deployed files, so both must use this
function. It covers the strategy's file, every file of the folders given (all of ``engine/strategy``
and of ``libs/tradecore/src/tradecore``: a list of single files can miss one) and the pinned
Freqtrade image, which brings the indicators.

Only Python's own caches are left out. Line endings count as ``\\n``, because Git writes others on
Windows. A link or a missing folder is refused: nothing is hashed that was not looked at.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Final

__all__ = ["StrategyCodeError", "strategy_code_hash"]

_IMAGE: Final = re.compile(r"\S+@sha256:[0-9a-f]{64}")
_CACHE: Final = "__pycache__"


class StrategyCodeError(ValueError):
    """The code cannot be hashed completely."""


def _digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise StrategyCodeError(f"not a plain file: {path.name}")
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _folder(folder: Path) -> dict[str, str]:
    if folder.is_symlink() or not folder.is_dir():
        raise StrategyCodeError(f"not a folder: {folder.name}")
    found = {
        path.relative_to(folder).as_posix(): _digest(path)
        for path in sorted(folder.rglob("*"))
        if _CACHE not in path.relative_to(folder).parts and (path.is_symlink() or path.is_file())
    }
    if not found:
        raise StrategyCodeError(f"an empty folder: {folder.name}")
    return found


def strategy_code_hash(strategy_file: Path, folders: Sequence[Path], image: str) -> str:
    """The hash of ``strategy_file``, everything in ``folders`` (in the order given, whatever they
    are called where they are mounted) and ``image``, which must name its digest."""
    if not _IMAGE.fullmatch(image):
        raise StrategyCodeError("the image does not name its digest")
    content = {
        "strategy": {strategy_file.name: _digest(strategy_file)},
        "folders": [_folder(folder) for folder in folders],
        "image": image.rsplit("@", 1)[1],
    }
    data = json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()
