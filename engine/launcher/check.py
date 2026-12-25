"""Does the strategy hold exactly the approved parameters? (S4-23, ADR-018)

    python -m engine.launcher.check <private directory>

Loads the strategy as Freqtrade will, from the files ``engine.launcher.plan.render`` wrote, and
<<<<<<< HEAD
compares its candle size and its parameters with the approved ones. Freqtrade
itself accepts a file that names an unknown parameter, leaves one out (the default then runs) or is
out of the declared range. It rounds a value with too many
decimals, and keeps a fraction where a whole number is declared. Each of those is refused here.
=======
compares its parameters with the approved ones. Freqtrade itself accepts a file that names an
unknown parameter, leaves one out (the default then runs) or is out of the declared range. It rounds
a value with too many decimals, and keeps a fraction where a whole number is declared. Each of
those is refused here.
>>>>>>> origin/main

Exit code 0: they match. 1: they do not, or the strategy does not load. One fixed word goes to
standard error, never a value (A32). Runs only inside the pinned Freqtrade image.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from engine.launcher.plan import APPROVED_FILE, CONFIG_FILE


<<<<<<< HEAD
def difference(strategy: Any, approved: dict[str, str], timeframe: str) -> str | None:
    """Why the loaded ``strategy`` is not the approved one; ``None`` when it is."""
    if strategy.timeframe != timeframe:
        return "candle_size_differs"
=======
def difference(strategy: Any, approved: dict[str, str]) -> str | None:
    """Why the loaded ``strategy`` is not the approved one; ``None`` when it is."""
>>>>>>> origin/main
    held = dict(strategy.enumerate_parameters())
    if set(held) != set(approved):
        return "parameter_names_differ"
    for name, parameter in held.items():
        wanted = Decimal(approved[name])
        if Decimal(str(parameter.value)) != wanted:
            return "parameter_value_differs"
        if not Decimal(str(parameter.low)) <= wanted <= Decimal(str(parameter.high)):
            return "parameter_out_of_range"
        if type(parameter).__name__ == "IntParameter" and wanted != wanted.to_integral_value():
            return "parameter_not_whole"  # Freqtrade keeps 11.5 as it is
    return None


def main(argv: list[str]) -> int:
    from freqtrade.resolvers import StrategyResolver  # noqa: PLC0415 - only in the pinned image

    work = Path(argv[0])
    try:
        config = json.loads((work / CONFIG_FILE).read_text(encoding="utf-8"))
        approved = json.loads((work / APPROVED_FILE).read_text(encoding="utf-8"))
<<<<<<< HEAD
        timeframe = config["timeframe"]
        config |= {"strategy_path": work / "strategies", "user_data_dir": work}
        strategy = StrategyResolver.load_strategy(config)
        strategy.ft_load_hyper_params()
        problem = difference(strategy, approved, timeframe)
=======
        config |= {"strategy_path": work / "strategies", "user_data_dir": work}
        strategy = StrategyResolver.load_strategy(config)
        strategy.ft_load_hyper_params()
        problem = difference(strategy, approved)
>>>>>>> origin/main
    except Exception as exc:
        problem = f"strategy_not_loaded ({type(exc).__name__})"
    if problem is not None:
        sys.stderr.write(f"REFUSED: {problem}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
