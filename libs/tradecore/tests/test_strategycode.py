"""S4-28 (#426): the hash of the code a strategy test ran on."""

from __future__ import annotations

from pathlib import Path

import pytest

from tradecore.strategycode import StrategyCodeError, strategy_code_hash

IMAGE = "freqtradeorg/freqtrade:2026.11@sha256:" + "a" * 64


@pytest.fixture
def code(tmp_path: Path) -> tuple[Path, list[Path]]:
    (tmp_path / "strategy.py").write_bytes(b"class S:\n    pass\n")
    folders = [tmp_path / "base", tmp_path / "core"]
    for folder in folders:
        (folder / "inner").mkdir(parents=True)
        (folder / "a.py").write_bytes(b"x = 1\n")
        (folder / "inner" / "b.py").write_bytes(b"y = 2\n")
    return tmp_path / "strategy.py", folders


def test_every_file_and_the_image_decide_the_hash(code: tuple[Path, list[Path]]) -> None:
    strategy, folders = code
    seen = {strategy_code_hash(strategy, folders, IMAGE)}
    seen.add(strategy_code_hash(strategy, folders, IMAGE.replace("a" * 64, "b" * 64)))
    seen.add(strategy_code_hash(strategy, folders[:1], IMAGE))
    for path in (strategy, folders[0] / "a.py", folders[1] / "inner" / "b.py"):
        path.write_bytes(path.read_bytes() + b"# changed\n")
        seen.add(strategy_code_hash(strategy, folders, IMAGE))
    (folders[0] / "inner" / "new.txt").write_bytes(b"")
    seen.add(strategy_code_hash(strategy, folders, IMAGE))
    (folders[0] / "a.py").rename(folders[0] / "c.py")
    seen.add(strategy_code_hash(strategy, folders, IMAGE))
    assert len(seen) == 8


def test_caches_line_endings_tags_and_the_place_do_not(
    code: tuple[Path, list[Path]], tmp_path: Path
) -> None:
    strategy, folders = code
    before = strategy_code_hash(strategy, folders, IMAGE)
    cache = folders[0] / "inner" / "__pycache__"
    cache.mkdir()
    (cache / "b.pyc").write_bytes(b"\x00")
    strategy.write_bytes(b"class S:\r\n    pass\r\n")
    moved = folders[0].rename(tmp_path / "mounted_elsewhere")
    tag = IMAGE.replace(":2026.11", ":stable")
    assert strategy_code_hash(strategy, [moved, folders[1]], tag) == before


def test_what_cannot_be_hashed_completely_is_refused(
    code: tuple[Path, list[Path]], tmp_path: Path
) -> None:
    strategy, folders = code
    empty = tmp_path / "empty"
    empty.mkdir()
    for wrong in ([tmp_path / "missing"], [empty], [strategy]):
        with pytest.raises(StrategyCodeError):
            strategy_code_hash(strategy, wrong, IMAGE)
    with pytest.raises(StrategyCodeError):
        strategy_code_hash(tmp_path / "missing.py", folders, IMAGE)
    with pytest.raises(StrategyCodeError):
        strategy_code_hash(strategy, folders, "freqtradeorg/freqtrade:stable")
    link = folders[0] / "link.py"
    link.symlink_to(strategy)
    with pytest.raises(StrategyCodeError):
        strategy_code_hash(strategy, folders, IMAGE)
