"""S2-16 Part B (#277): an unverified environment starts no new risk, and never blocks less risk."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

import pytest
from fastapi.testclient import TestClient
from risk_signing import PAPER, TEST_KEY, signing_client
from riskengine import app as service
from riskengine import environment, pipeline
from riskengine import reconciliation as gate
from riskengine.contracts import ApprovalRequest
from riskengine.halt import Halt
from riskengine.limits import CEILINGS
from riskengine.pipeline import Decision
from test_pre_trade import NOT_HALTED, RECONCILED, body, capital, good_day, ready

from tradeapi.environment import read_environment as api_environment
from tradecore.environment import REASONS, Environment
from tradecore.environment_source import read_environment

CONFIG = Path(__file__).resolve().parents[2] / "engine/config/config.dry-run.json"
UNREADABLE = Environment("unverified", ("engine_config_unreadable", "production_host"))
REFUSED = (
    "environment_unverified",
    "environment:engine_config_unreadable",
    "environment:production_host",
)


def decide(found: Environment, halt: Halt | None = NOT_HALTED, **changes: Any) -> Decision:
    request = ApprovalRequest.model_validate(body())
    states: dict[str, Any] = {"reconciliation": RECONCILED, "limits": CEILINGS} | changes
    return pipeline.decide_safely(
        request, halt, good_day(), capital(), ready(), environment=found, **states
    )


@pytest.mark.parametrize("mode", ["paper", "testnet", "development"])
def test_a_verified_environment_changes_nothing(mode: Any) -> None:
    assert decide(Environment(mode)).decision == "approve"


@pytest.mark.parametrize("reason", REASONS)
def test_every_reason_refuses_an_entry_and_is_reported(reason: str) -> None:
    decision = decide(Environment("unverified", (reason,)))
    assert decision.decision == "refuse"
    assert decision.reasons == ("environment_unverified", f"environment:{reason}")
    assert decision.quantity is None and decision.client_order_id is None


def test_the_halt_is_reported_first_and_the_environment_before_the_rest() -> None:
    assert decide(UNREADABLE, Halt(True, "L2", False, None)).reasons == ("account_halt:L2",)
    assert decide(UNREADABLE, None).reasons == (pipeline.HALT_UNKNOWN,)
    assert decide(UNREADABLE, reconciliation=None).reasons == REFUSED
    assert decide(PAPER, reconciliation=None).reasons == (gate.UNKNOWN,)


def test_the_environment_argument_is_required() -> None:
    request = ApprovalRequest.model_validate(body())
    with pytest.raises(TypeError):
        pipeline.decide_safely(  # type: ignore[call-arg]
            request, NOT_HALTED, None, None, reconciliation=None, limits=CEILINGS
        )


def test_the_classification_of_actions() -> None:
    """The owner's rule of 10 Dec 2026, 18:47 UTC. The order-path tickets reuse this table."""
    assert dict(environment.EXPOSURE_INCREASING) == {
        "entry": True,
        "increase_position": True,
        "start_strategy": True,
        "close_position": False,
        "reduce_position": False,
        "cancel_resting_entry": False,
        "emergency_reduction": False,
        "place_protective_stop": False,
    }
    assert set(environment.EXPOSURE_INCREASING) == set(get_args(environment.Action))
    for action, increases in environment.EXPOSURE_INCREASING.items():
        refused = environment.refusal(action, UNREADABLE)  # type: ignore[arg-type]
        assert refused == (REFUSED if increases else ())
        assert environment.refusal(action, PAPER) == ()  # type: ignore[arg-type]


def test_cancelling_a_confirmed_stop_is_never_assumed_to_reduce_risk() -> None:
    assert "cancel_protective_stop" not in environment.EXPOSURE_INCREASING
    assert environment.refusal("cancel_protective_stop", UNREADABLE) == REFUSED  # type: ignore[arg-type]


# The settings, read again for every decision -----------------------------------------------------


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "config.json"
    path.write_text(CONFIG.read_text())
    monkeypatch.setenv("TRADING_MODE", "paper")
    monkeypatch.setenv("TRADEPLAT_ENGINE_CONFIG", str(path))
    monkeypatch.delenv("API_ENV", raising=False)
    yield path


async def active(*_: Any) -> bool:
    return True


def from_env(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """The production service without a database, its other inputs made ready."""
    monkeypatch.setenv("RISK_SERVICE_KEY", TEST_KEY.decode())
    monkeypatch.delenv("DATABASE_URL", raising=False)

    async def states(*_: Any) -> Any:
        return NOT_HALTED

    monkeypatch.setattr(service, "_halt_of", states)
    monkeypatch.setattr(service, "_account_active", active)  # TD-38 K-4
    return signing_client(service.create_app_from_env())


def reasons(client: TestClient) -> list[str]:
    answer: list[str] = client.post("/v1/approvals", json=body()).json()["reasons"]
    return answer


def test_a_change_of_the_configuration_counts_from_the_next_decision(
    config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = from_env(monkeypatch)
    assert reasons(client)[0] == gate.UNKNOWN  # the environment passes, the next check refuses
    config.write_text(json.dumps(json.loads(CONFIG.read_text()) | {"dry_run": False}))
    assert reasons(client)[:2] == ["environment_unverified", "environment:engine_config_refused"]
    config.unlink()
    assert reasons(client)[:2] == ["environment_unverified", "environment:engine_config_unreadable"]


@pytest.mark.parametrize("mode", [None, "", "live", "production", "PAPER"])
def test_without_a_known_mode_the_service_starts_warns_and_refuses(
    config: Path,
    mode: str | None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    if mode is None:
        monkeypatch.delenv("TRADING_MODE")
    else:
        monkeypatch.setenv("TRADING_MODE", mode)
    with caplog.at_level("INFO"):
        client = from_env(monkeypatch)
    why = "mode_unknown" if mode else "mode_unset"
    lines = [json.loads(m) for m in caplog.messages if "trading_environment" in m]
    assert [(line["level"], line["mode"], line["reasons"]) for line in lines] == [
        ("warning", "unverified", [why])
    ]
    assert str(config) not in caplog.text
    assert reasons(client)[:2] == ["environment_unverified", f"environment:{why}"]
    # What the bot needs to manage a position still answers: health, and the halt check.
    assert client.get("/health").json() == {"status": "ok"}
    checked = client.post(
        "/v1/halt-check",
        json={"account_id": body()["account_id"], "request_id": body()["request_id"]},
    )
    assert (checked.status_code, checked.json()["halted"]) == (200, False)


def test_a_service_built_without_an_environment_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    async def states(*_: Any) -> Any:
        return NOT_HALTED

    monkeypatch.setattr(service, "_halt_of", states)
    monkeypatch.setattr(service, "_account_active", active)  # TD-38 K-4
    client = signing_client(service.create_app(None, TEST_KEY))
    assert reasons(client)[0] == "environment_unverified"


@pytest.mark.parametrize("mode", ["paper", "testnet", "development", "live", None])
@pytest.mark.parametrize("deployment", ["local", "test", "production"])
def test_the_api_and_the_risk_service_give_the_same_answer(
    config: Path, mode: str | None, deployment: str
) -> None:
    class Settings:
        trading_mode = mode
        env = deployment
        engine_config = config

    environ = {"API_ENV": deployment, "TRADEPLAT_ENGINE_CONFIG": str(config)}
    if mode is not None:
        environ["TRADING_MODE"] = mode
    ours = environment.environment_from_env(environ)
    assert ours == api_environment(Settings())  # type: ignore[arg-type]
    assert ours.verified is (
        mode == "paper" or (mode == "development" and deployment != "production")
    )


def test_a_failing_check_is_unverified_and_reports_only_its_type() -> None:
    seen: list[tuple[str, str]] = []
    found = read_environment("paper", "local", Path("/no/such"), lambda *a: seen.append(a))
    assert found.reasons == ("engine_config_unreadable",)
    assert seen == [("engine_config_unreadable", "FileNotFoundError")]
