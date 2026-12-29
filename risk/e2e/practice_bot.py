"""The bot of the practice programs: one ``docker run``, and the words to ask for it (S7-09, #335).

Standard library only. ``practice_run`` starts the bot with it on Linux; ``afrikafx practice-test``
does the same for a program in a container without Docker, which may only ask in these words.
"""

from __future__ import annotations

from pathlib import PurePath
from typing import Final

ASK: Final = "@docker "  # begins a line that asks: {"do": an action, "to": who, "env": SETTINGS}
BOT: Final = "practice-e2e-bot"
ACTIONS: Final[dict[str, tuple[str, ...]]] = {  # beside "create", which only the bot has
    "kill": ("kill", "--signal", "KILL"),
    "logs": ("logs",),
    "remove": ("rm", "--force"),
    "restart": ("restart", "--time", "20"),
    "start": ("start",),
    "stop": ("stop", "--time", "20"),
}
IMAGE: Final = (
    "freqtradeorg/freqtrade:2026.11"
    "@sha256:a12ed0f7fa242f963a55bd3e55bc261f225f9cad9ee6164965ab8d45e3060837"
)
STRATEGY: Final = "practice_loop"
RISK_PORT: Final = 18100
#: Given by name only, so that no value is on a command line.
SETTINGS: Final = (
    "FREQTRADE__API_SERVER__JWT_SECRET_KEY",
    "FREQTRADE__API_SERVER__PASSWORD",
    "FREQTRADE__API_SERVER__USERNAME",
    "RISK_SERVICE_KEY",
    "TRADEPLAT_ACCOUNT_ID",
)


def bot_command(root: PurePath, config: object, data: object, network: str) -> list[str]:
    """``config`` and ``data``: a folder or a volume each. Only ``data`` can be written."""
    traded = root / "risk" / "e2e" / "strategies" / f"{STRATEGY}.py"
    cash = root / "engine" / "user_data" / "strategies" / "no_signal_strategy.py"
    mounts = {
        config: "/bot_config:ro",
        data: "/freqtrade/user_data",
        root / "engine" / "launcher": "/opt/engine/launcher:ro",
        root / "engine" / "guard": "/guard:ro",
        root / "engine" / "strategy": "/opt/engine/strategy:ro",
        root / "libs" / "tradecore" / "src" / "tradecore": "/opt/tradecore/tradecore:ro",
        traded: f"/strategies/{traded.name}:ro",
        cash: f"/strategies/{cash.name}:ro",
    }
    env = {
        "PYTHONPATH": "/opt:/opt/tradecore",
        "TRADEPLAT_RISK_URL": f"http://127.0.0.1:{RISK_PORT}",
        "FT_CONFIG": "/bot_config/config.json",
        "TRADEPLAT_STRATEGIES": "/strategies",
        "TRADEPLAT_BOT_IMAGE": IMAGE,
    }
    return [
        *("run", "-d", "--name", BOT, "--network", network, "--tmpfs", "/tmp"),  # noqa: S108 # nosec B108
        *("--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"),  # as in compose
        *[part for source, target in mounts.items() for part in ("-v", f"{source}:{target}")],
        *[part for name, value in env.items() for part in ("-e", f"{name}={value}")],
        *[part for name in SETTINGS for part in ("-e", name)],
        *("--entrypoint", "python", IMAGE, "-m", "engine.launcher"),
    ]
