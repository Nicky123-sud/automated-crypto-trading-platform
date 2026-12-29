"""S4-28 (#426), ADR-019 question 3: whether the strategy that asks passed its test, decided by the
service itself at every request, against PostgreSQL as ``risk_login``. Records and values are
made up; how a record is written is tested in ``db/tests/test_g2_records.py``.
"""

from __future__ import annotations

import json
import re
import shutil
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from riskengine.checks import PreTrade
from riskengine.evidence import CODE_ENV, IMAGE_ENV, Deployed, deployed_from_env
from riskengine.gate import GateInputs
from test_configuration_db import PARAMS, STRATEGY, Account, account, service
from test_risk_service_db import owner, platform_clear, request, risk_url

__all__ = ["account", "owner", "platform_clear", "risk_url", "service"]  # the fixtures

IMAGE = "freqtradeorg/freqtrade:2026.11@sha256:" + "a" * 64
PAIR = "BTC/USDT"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def deployed(tmp_path: Path) -> Deployed:
    for name in ("strategies", "strategy", "tradecore"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{STRATEGY}.py").write_text(f"{name} = {uuid.uuid4().int}\n")
    found = deployed_from_env({CODE_ENV: str(tmp_path), IMAGE_ENV: IMAGE})
    assert found is not None
    return found


class Desk:
    """An account whose strategy asks for an entry, and the gate inputs the service found."""

    def __init__(self, service: Any, account: Account, deployed: Deployed) -> None:
        self.account, self.deployed = account, deployed
        self.seen: list[PreTrade] = []
        self.client = service(adjust=self.note, deployed=deployed)
        self.no_code = service(adjust=self.note)

    def note(self, pre: PreTrade) -> PreTrade:
        self.seen.append(pre)
        return pre

    @property
    def code(self) -> str:
        found = self.deployed.code_hash(STRATEGY)
        assert found is not None
        return found

    def record(self, verdict: str = "pass", *, code: str | None = None) -> uuid.UUID:
        digest = uuid.uuid4().hex * 2
        ((found,),) = self.account.run(
            "WITH stored AS (INSERT INTO research_artifacts (sha256, kind, size_bytes, backend,"
            " object_key) VALUES (:d, 'report', 1, 'file', :d) RETURNING sha256), ran AS"
            " (INSERT INTO research_runs (strategy, run_kind, period_start, period_end, pairs,"
            " config_hash, inputs_hash, artifact_sha256, verdict) SELECT :s, 'walk_forward',"
            " now() - interval '1 day', now(), ARRAY[:p], :d, :d, sha256, :v FROM stored"
            " RETURNING id) INSERT INTO g2_records (run_id, report_sha256, strategy, timeframe,"
            " params_hash, code_sha256, pair, verdict, trades, expected_edge, record_hash, ran_at,"
            " created_at) SELECT id, :d, :s, '5m', g2_params_hash(CAST(:params AS jsonb)), :code,"
            " :p, :v, 40, 0.0125, :d, clock_timestamp(), clock_timestamp() FROM ran RETURNING id",
            d=digest,
            s=STRATEGY,
            p=PAIR,
            v=verdict,
            code=code or self.code,
            params=json.dumps(PARAMS),
        )
        return uuid.UUID(str(found))

    def approve(self, record: uuid.UUID | None, pairs: tuple[str, ...] = (PAIR,)) -> str:
        config = self.account.in_force(pairs=pairs)
        if record is not None:
            self.account.run(
                "INSERT INTO config_g2_records (account_id, config_id, pair, record_id,"
                " assertion_hash, bound_at) VALUES (:a, :c, :p, :r, repeat('b', 64), now())",
                c=config,
                p=PAIR,
                r=record,
            )
        ((version,),) = self.account.run(
            "SELECT version FROM strategy_configs WHERE id = :c", c=config
        )
        return str(version)

    def ask(self, version: str, *, client: Any = None, **changes: Any) -> GateInputs:
        asked = {"config_version": version, "symbol": PAIR} | changes
        if "code_sha256" not in asked:
            asked["code_sha256"] = self.code
        body = {k: v for k, v in request(self.account.id, **asked).items() if v is not None}
        answer = (client or self.client).post("/v1/approvals", json=body)
        assert answer.json()["decision"] == "refuse"  # no threshold is approved
        return self.seen[-1].gate_inputs


@pytest.fixture
def desk(service: Any, account: Account, deployed: Deployed) -> Desk:
    return Desk(service, account, deployed)


def said(inputs: GateInputs) -> tuple[bool | None, Decimal | None]:
    return inputs.g2_passed, inputs.expected_edge


PASSED = (True, Decimal("0.0125"))
NO_PASS = (False, None)
UNKNOWN = (None, None)


def test_an_approved_test_of_the_running_code_counts(desk: Desk) -> None:
    assert said(desk.ask(desk.approve(desk.record()))) == PASSED


def test_without_an_approved_test_there_is_no_pass(desk: Desk) -> None:
    desk.record()  # passed and recorded, and the owner never named it
    assert said(desk.ask(desk.approve(None))) == NO_PASS


def test_a_test_counts_for_its_own_pair_and_version_only(desk: Desk) -> None:
    first = desk.approve(desk.record(), (PAIR, "ETH/USDT"))
    assert said(desk.ask(first, symbol="ETH/USDT")) == NO_PASS
    assert said(desk.ask(first)) == PASSED
    second = desk.approve(None)
    assert said(desk.ask(second)) == NO_PASS
    assert said(desk.ask(first)) == UNKNOWN  # no longer in force


def test_a_later_fail_ends_it_at_the_next_request(desk: Desk) -> None:
    version = desk.approve(desk.record())
    assert said(desk.ask(version)) == PASSED
    desk.record("fail", code="f" * 64)  # of other code
    assert said(desk.ask(version)) == PASSED
    desk.record("fail")
    assert said(desk.ask(version)) == NO_PASS


@pytest.mark.parametrize("folder", ["strategies", "strategy", "tradecore"])
def test_any_change_to_the_deployed_code_ends_it(desk: Desk, tmp_path: Path, folder: str) -> None:
    version = desk.approve(desk.record())
    started_with = desk.code
    path = tmp_path / folder / f"{STRATEGY}.py"
    before = path.read_text()
    path.write_text(before + "# one more line\n")
    assert said(desk.ask(version, code_sha256=started_with)) == NO_PASS
    assert said(desk.ask(version)) == NO_PASS  # nor when the bot runs the changed code
    path.write_text(before)
    assert said(desk.ask(version)) == PASSED


@pytest.mark.parametrize("named", [None, "0" * 64])
def test_a_bot_that_does_not_run_the_deployed_code_is_refused(
    desk: Desk, named: str | None
) -> None:
    assert said(desk.ask(desk.approve(desk.record()), code_sha256=named)) == UNKNOWN


def test_the_bots_word_never_makes_a_test_count(desk: Desk) -> None:
    tested = "e" * 64  # other code than is deployed
    version = desk.approve(desk.record(code=tested))
    assert said(desk.ask(version, code_sha256=tested)) == NO_PASS


def test_the_code_is_read_once_for_each_request(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The decision under the account's lock uses the same reading; the next request a new one."""
    reads: list[str] = []
    real = Deployed.code_hash

    def counted(self: Deployed, strategy: str) -> str | None:
        reads.append(strategy)
        return real(self, strategy)

    monkeypatch.setattr(Deployed, "code_hash", counted)
    one = desk.deployed.for_one_request()
    assert one.code_hash(STRATEGY) == one.code_hash(STRATEGY)
    assert reads == [STRATEGY]
    version, named = desk.approve(desk.record(code=desk.code)), desk.code
    reads.clear()
    for _ in range(2):
        assert said(desk.ask(version, code_sha256=named)) == PASSED
    assert reads == [STRATEGY] * 2


def test_code_the_service_cannot_read_is_unknown(desk: Desk, tmp_path: Path) -> None:
    version = desk.approve(desk.record())
    named = desk.code
    assert said(desk.ask(version, client=desk.no_code)) == UNKNOWN
    shutil.rmtree(tmp_path / "tradecore")
    assert said(desk.ask(version, code_sha256=named)) == UNKNOWN


def test_the_compose_file_gives_both_the_same_code_and_the_pinned_image() -> None:
    text = (ROOT / "infra" / "compose" / "compose.yaml").read_text(encoding="utf-8")

    def block(name: str) -> str:
        found = re.search(rf"^  {name}:\n(.*?)(?=^  \S)", text, re.M | re.S)
        assert found is not None
        return found.group(1)

    def value(name: str, key: str) -> str:
        (found,) = re.findall(rf"^ +{key}: (\S+)$", block(name), re.M)
        return str(found)

    def sources(name: str) -> dict[str, str]:
        return {to: of for of, to in re.findall(r"^ +- (\S+?):(/\S+):ro$", block(name), re.M)}

    image = value("freqtrade", "image")
    assert re.search(r"@sha256:[0-9a-f]{64}$", image)
    assert value("freqtrade", IMAGE_ENV) == value("risk", IMAGE_ENV) == image
    root, ours, theirs = value("risk", CODE_ENV), sources("risk"), sources("freqtrade")
    assert ours[f"{root}/strategies"] == theirs["/freqtrade/user_data/strategies"]
    assert ours[f"{root}/strategy"] == theirs["/opt/engine/strategy"]
    assert ours[f"{root}/tradecore"] == theirs["/opt/tradecore/tradecore"]


def test_nothing_is_deployed_without_both_settings() -> None:
    assert deployed_from_env({}) is None
    assert (
        deployed_from_env({CODE_ENV: "/x"}) is None
        and deployed_from_env({IMAGE_ENV: IMAGE}) is None
    )
