"""M18 spike (S1-11): trace every Freqtrade entry path to the risk callback. Standard library only.

Reads the installed Freqtrade source with ``ast`` (it never imports or runs Freqtrade code) and
prints every place an entry order can be created, which mode it uses, and whether
``confirm_trade_entry`` (our risk callback, ADR-003) runs on that path.

  python spikes/m18/trace_entry_paths.py [path/to/freqtrade/package]

Exit 0 when the source matches the findings recorded in ADR-009; exit 1 when it differs, so a
Freqtrade upgrade cannot pass CI until ADR-009 is reviewed again.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

# Findings recorded in ADR-009 for the pinned release (2026.11).
EXPECTED_ENTRY_CALLERS = {
    ("freqtradebot.py", "create_trade", "initial (default)"),
    ("freqtradebot.py", "check_and_call_adjust_trade_position", "'pos_adjust'"),
    ("freqtradebot.py", "handle_replace_order", "'replace'"),
    ("rpc/rpc.py", "_rpc_force_entry", "'pos_adjust' if trade else 'initial'"),
}
EXPECTED_CREATE_ORDER_CALLERS = {"execute_entry", "execute_trade_exit"}


def _package_root(argv: list[str]) -> Path:
    if argv:
        return Path(argv[0])
    spec = importlib.util.find_spec("freqtrade")
    if spec is None or spec.origin is None:
        raise SystemExit("freqtrade is not installed; pass its package path")
    return Path(spec.origin).parent


def _functions(tree: ast.AST) -> list[ast.FunctionDef]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


def _calls_named(func: ast.FunctionDef, attr: str) -> list[ast.Call]:
    return [
        n
        for n in ast.walk(func)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == attr
    ]


def _mode(call: ast.Call) -> str:
    for kw in call.keywords:
        if kw.arg == "mode":
            return ast.unparse(kw.value).replace('"', "'")
    return "initial (default)"


def trace(root: Path) -> tuple[set[tuple[str, str, str]], set[str], dict[str, str]]:
    entry_callers: set[tuple[str, str, str]] = set()
    for rel in ("freqtradebot.py", "rpc/rpc.py"):
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for func in _functions(tree):
            if func.name == "execute_entry":
                continue
            for call in _calls_named(func, "execute_entry"):
                entry_callers.add((rel, func.name, _mode(call)))

    bot = ast.parse((root / "freqtradebot.py").read_text(encoding="utf-8"))
    create_order_callers = {
        f.name
        for f in _functions(bot)
        for c in _calls_named(f, "create_order")
        if ast.unparse(c.func) == "self.exchange.create_order"
    }

    facts: dict[str, str] = {}
    execute_entry = next(f for f in _functions(bot) if f.name == "execute_entry")
    for node in ast.walk(execute_entry):
        if isinstance(node, ast.If) and "confirm_trade_entry" in ast.unparse(node.test):
            facts["confirm_trade_entry guard"] = ast.unparse(node.test).split(" and ")[0]
            wrapper = next(
                n
                for n in ast.walk(node.test)
                if isinstance(n, ast.Call) and ast.unparse(n.func) == "strategy_safe_wrapper"
            )
            for kw in wrapper.keywords:
                if kw.arg == "default_retval":
                    facts["confirm_trade_entry default on exception"] = ast.unparse(kw.value)

    rpc = (root / "rpc/rpc.py").read_text(encoding="utf-8")
    facts["force entry gated by force_entry_enable"] = str(
        'config.get("force_entry_enable", False)' in rpc
    )
    resolver = (root / "resolvers/strategy_resolver.py").read_text(encoding="utf-8")
    facts["position_adjustment_enable overridable from config, default False"] = str(
        '("position_adjustment_enable", False)' in resolver
    )
    return entry_callers, create_order_callers, facts


def main(argv: list[str] | None = None) -> int:
    root = _package_root(sys.argv[1:] if argv is None else argv)
    entry_callers, create_order_callers, facts = trace(root)
    out = [
        f"# M18 trace of {root}",
        "",
        "| file | caller of execute_entry | mode |",
        "|---|---|---|",
    ]
    out += [f"| {f} | {fn} | `{m}` |" for f, fn, m in sorted(entry_callers)]
    out += ["", f"`self.exchange.create_order` is called only from: {sorted(create_order_callers)}"]
    out += ["", *(f"- {k}: `{v}`" for k, v in facts.items())]
    sys.stdout.write("\n".join(out) + "\n")

    expected_facts = {
        "confirm_trade_entry guard": "mode == 'initial'",
        "confirm_trade_entry default on exception": "True",
        "force entry gated by force_entry_enable": "True",
        "position_adjustment_enable overridable from config, default False": "True",
    }
    normalised = {k: v.replace('"', "'") for k, v in facts.items()}
    ok = (
        entry_callers == EXPECTED_ENTRY_CALLERS
        and create_order_callers == EXPECTED_CREATE_ORDER_CALLERS
        and normalised == expected_facts
    )
    if not ok:
        sys.stdout.write("\nDIFFERS from ADR-009: review the ADR before using this release.\n")
        return 1
    sys.stdout.write("\nMatches ADR-009.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
