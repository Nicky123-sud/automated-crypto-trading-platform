"""Compensating controls for the strategy boundary (S3-01, ADR-003, ADR-009).

Strategy code shares a process with Freqtrade (and, from Phase 8, the exchange key), so these
checks make the base class's guarantees hard to undo by accident:

- :func:`check_strategy_class` refuses, at import, a strategy that overrides a callback the base
  owns or sets a flag that bypasses the risk callback (ADR-009).
- :func:`banned_imports` parses a module (never imports it) and lists imports of network, process
  or exchange-side modules. A test runs it over every strategy module. From the strategy base,
  ``engine.strategy.base``, a strategy may import only :data:`BASE_PUBLIC_NAMES` (S4-09 G1): the
  module itself, ``*`` or any other name is reported, so the base's own imports (the risk
  client's transport among them) are never a way around this list.

The independent control is the watchdog's approval-record check (S6-06). This module imports
neither Freqtrade nor pandas.
"""

from __future__ import annotations

import ast
from typing import Final

__all__ = [
    "BANNED_MODULES",
    "BANNED_PREFIXES",
    "BASE_MODULE",
    "BASE_PUBLIC_NAMES",
    "FORBIDDEN_ATTRIBUTES",
    "FORBIDDEN_FLAGS",
    "FORBIDDEN_OVERRIDES",
    "SANCTIONED_IMPORTS",
    "StrategyContractError",
    "banned_imports",
    "check_strategy_class",
]

# Callbacks the base owns (ADR-009: the risk callback, sizing, the stop and its fail-closed exit
# (#122), and entry repricing),
# then the base's internal helpers, which a subclass could otherwise replace to skip the checks.
FORBIDDEN_OVERRIDES: Final = (
    "confirm_trade_entry",
    "custom_stake_amount",
    "custom_stoploss",
    "custom_exit",
    "order_filled",
    "adjust_entry_price",
    "adjust_order_price",
    "adjust_trade_position",
    "custom_entry_price",
    # TD-04: the exit path. Freqtrade asks confirm_trade_exit before every exit (False vetoes
    # it, including the stop_missing exit and a stop not on the exchange), and
    # custom_exit_price prices the limit exit; the base leaves both at Freqtrade's defaults.
    "confirm_trade_exit",
    "custom_exit_price",
    "_risk_client",
    "_select_risk_client",
    "_signal_stop",
    "_entry_request",
    "_fee_rate",
    "_pending_stops",
    "_stored_stop",
    "_http_risk_client",
    "_pending_approvals",
    # ADR-017: reporting simulated fills to the practice account's books.
    "bot_loop_start",
    "_on_tick",
    "_reports_fills",
    "_unreported",
    "_report_trade",
    "_remember_entry",
    "_fills_reported",
    # S4-22: the open orders reported, and the cancel of an unfilled entry while halted. A
    # subclass could otherwise keep such an entry, or cancel exits on every loop.
    "check_entry_timeout",
    "check_exit_timeout",
    "_report_open_orders",
    "_placed",
    "_orders_reported",
    "_orders_waiting",
    # TD-42: the approval of an entry, kept in the bot's database until its trade holds it.
    "_save_entry",
    "_recover_entry",
    # S4-26: the record of every entry signal and what became of it.
    "_answered",
    "_record_signals",
    "_collect_signals",
    "_unasked",
    "_send_signals",
    "_signal_answers",
    "_signals_known",
    "_signals_waiting",
    "_signals_failed",
    "_signals_late",
    "_signals_at_exit",
    # S4-23: the approved configuration the bot reports.
    "version",
    # Instance state the base caches; a class attribute of the same name would pre-empt it.
    "_selected_client",
    "_approved_stops",
    "_approval_ids",
    "_unused_waiting",  # TD-75
)

# TD-04: order settings only the base may define (a subclass or mixin defining any of them
# is refused, whatever the value): order types including the exchange-side stop, time in
# force, and the unfilled-order timeouts that govern when an exit is re-placed.
FORBIDDEN_ATTRIBUTES: Final = ("order_types", "order_time_in_force", "unfilledtimeout")

# Attribute -> the only value allowed.
FORBIDDEN_FLAGS: Final[dict[str, bool]] = {
    "can_short": False,
    "position_adjustment_enable": False,
    "use_custom_stoploss": True,
    # #122: custom_exit (the stop-missing exit) runs only while exit signals are used, and
    # exit_profit_only would hold back a losing exit signal without calling custom_exit.
    "use_exit_signal": True,
    "exit_profit_only": False,
}

BANNED_MODULES: Final = frozenset(
    {
        "ccxt",
        "requests",
        "httpx",
        "aiohttp",
        "socket",
        "urllib",
        "http",
        "websockets",
        "subprocess",
    }
)
BANNED_PREFIXES: Final = (
    "freqtrade.exchange",
    "freqtrade.rpc",
    "freqtrade.persistence",
    # S4-09: the risk client's transport is the base's alone; no strategy may import it.
    "engine.strategy.risk_http",
)
# S4-09 (ADR-003): the one sanctioned network path out of the strategy process is the signed call
# to the risk service. Only these files may import these banned modules, and nothing else may.
SANCTIONED_IMPORTS: Final[dict[str, frozenset[str]]] = {
    "engine/strategy/risk_http.py": frozenset({"urllib"}),
    # ADR-017: the base reads the bot's own trades only to re-send fill reports, never for a risk
    # decision (ADR-011 R3).
    "engine/strategy/base.py": frozenset({"engine.strategy.risk_http", "freqtrade.persistence"}),
}
# S4-09 G1: what a strategy may import from the base: the class and the public constants.
BASE_MODULE: Final = "engine.strategy.base"
BASE_PUBLIC_NAMES: Final = frozenset(
    {"TradeSignalStrategy", "DEFAULT_FEE_RATE", "EXIT_STOP_MISSING", "RISK_CONFIG_ENV"}
)
# Allowed only for type hints in the base: ``from freqtrade.persistence import Trade`` inside
# ``if TYPE_CHECKING:``, which never runs.
TYPE_ONLY_IMPORT: Final = ("freqtrade.persistence", frozenset({"Trade"}))


class StrategyContractError(TypeError):
    """A strategy class breaks the base class contract. The message names the item."""


def check_strategy_class(cls: type, base: type) -> None:
    """Raise if ``cls`` (a subclass of ``base``) overrides a forbidden name or sets a flag.

    Every class in the method resolution order is checked except ``base`` and its own parents
    (IStrategy, which defines these names legitimately). That includes mixins listed *after* the
    base (TD-04 review, 8 Dec 2026): ``class S(TradeSignalStrategy, Mixin)`` puts ``Mixin`` after
    the base, and for a name the base leaves to Freqtrade (``unfilledtimeout``,
    ``confirm_trade_exit``) the mixin's value would still be the one Freqtrade reads.
    """
    owned = set(base.__mro__)
    for klass in cls.__mro__:
        if klass in owned:
            continue
        for name in (*FORBIDDEN_OVERRIDES, *FORBIDDEN_ATTRIBUTES):
            if name in vars(klass):
                raise StrategyContractError(
                    f"{cls.__name__} must not define {name!r}; the strategy base owns it"
                )
    for flag, allowed in FORBIDDEN_FLAGS.items():
        if getattr(cls, flag, allowed) is not allowed:
            raise StrategyContractError(f"{cls.__name__}.{flag} must be {allowed}")


def _within(module: str, roots: frozenset[str]) -> bool:
    return any(module == root or module.startswith(root + ".") for root in roots)


def _banned(module: str) -> bool:
    root = module.split(".", maxsplit=1)[0]
    if module == BASE_MODULE or module.startswith(BASE_MODULE + "."):
        return True  # only ``from engine.strategy.base import <public name>`` (handled above)
    return root in BANNED_MODULES or any(
        module == prefix or module.startswith(prefix + ".") for prefix in BANNED_PREFIXES
    )


def _type_checking_nodes(tree: ast.AST) -> set[int]:
    """ids of the statements inside ``if TYPE_CHECKING:`` blocks."""
    inside: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and (
            (isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING")
            or (isinstance(node.test, ast.Attribute) and node.test.attr == "TYPE_CHECKING")
        ):
            for statement in node.body:
                inside.update(id(child) for child in ast.walk(statement))
    return inside


def banned_imports(
    source: str, filename: str = "<string>", *, sanctioned: frozenset[str] = frozenset()
) -> list[str]:
    """Every banned import in ``source``, as ``file:line: module``. ``sanctioned`` names the
    banned modules this one file may import (:data:`SANCTIONED_IMPORTS`)."""
    tree = ast.parse(source, filename=filename)
    type_only = _type_checking_nodes(tree)
    found: list[str] = []
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            module, allowed_names = TYPE_ONLY_IMPORT
            names = {alias.name for alias in node.names}
            if node.module == BASE_MODULE:
                found.extend(
                    f"{filename}:{node.lineno}: {BASE_MODULE}.{name}"
                    for name in sorted(names - BASE_PUBLIC_NAMES)
                )
                continue
            if node.module == module and id(node) in type_only and names <= allowed_names:
                continue
            modules = [node.module, *(f"{node.module}.{name}" for name in sorted(names))]
        elif isinstance(node, ast.Call) and _is_dynamic_import(node):
            found.append(f"{filename}:{node.lineno}: dynamic import")
            continue
        for module in modules:
            if _banned(module) and not _within(module, sanctioned):
                found.append(f"{filename}:{getattr(node, 'lineno', 0)}: {module}")
                break
    return found


def _is_dynamic_import(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id in {"__import__", "import_module"}
    return isinstance(func, ast.Attribute) and func.attr == "import_module"
