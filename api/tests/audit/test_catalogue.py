"""S2-21: what an audit event may show, without a database."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from tradeapi.admin.store import AdminAction
from tradeapi.audit.catalogue import CATEGORIES, EVENTS, OTHER, clean, event_of, shown
from tradeapi.auth.audit import ACTIONS

ROOT = Path(__file__).resolve().parents[3]
# "INSERT INTO audit_log (...) VALUES (<account>, <actor>, '<action>'": the third value.
INSERTED = re.compile(r"audit_log[^;]*?'((?:[a-z_]+\.)+[a-z_]+)'", re.DOTALL)


def written_in_sql() -> set[str]:
    found: set[str] = set()
    for folder in ("db/migrations/versions", "engine/execution"):
        for path in (ROOT / folder).glob("*.py"):
            for statement in re.split(r"INSERT INTO (?=(?:public\.)?audit_log)", path.read_text())[
                1:
            ]:
                match = INSERTED.match(statement.removeprefix("public."))
                found |= {match.group(1)} if match else set()
    return found


def test_every_action_the_code_writes_is_described() -> None:
    """A new action must be added to the catalogue, with the fields it may show."""
    in_sql = written_in_sql()
    assert {"halt.set", "risk.daily_loss.paused", "halt.cancel_entries"} <= in_sql  # not vacuous
    written = set(ACTIONS) | set(get_args(AdminAction)) | in_sql
    assert written - set(EVENTS) == set()


def test_every_category_has_an_event() -> None:
    assert {e.category for e in EVENTS.values()} == set(CATEGORIES)


def test_only_listed_fields_are_shown() -> None:
    details = {"level": "L2", "reason": "manual", "config_hash": "a" * 64, "viewer": "x"}
    assert shown("halt.set", details) == {"level": "L2", "reason": "manual"}
    assert shown("something.new", details) == {}
    assert event_of("something.new") == OTHER


def test_a_failed_cancel_is_not_described_as_done() -> None:
    """The row is written for failed and unrecorded orders too, so it names the attempt."""
    assert "tried to cancel" in event_of("halt.cancel_entries").description
    details = {"cancelled": 0, "failed": 2, "not_sent": 1}
    assert set(shown("halt.cancel_entries", details)) == set(details)


@pytest.mark.parametrize("action", ["account.viewer.granted", "account.viewer.revoked"])
def test_the_outcome_of_a_viewer_request_is_never_shown(action: str) -> None:
    """S2-13a: the account owner must not learn whether an email is registered."""
    assert shown(action, {"viewer": None, "result": "not_found"}) == {}


@pytest.mark.parametrize("details", [None, [], "text", {"level": None, "reason": {"a": 1}}])
def test_missing_or_unexpected_details_show_nothing(details: object) -> None:
    assert shown("halt.set", details) == {}


@pytest.mark.parametrize(
    "secret",
    [
        "203.0.113.7",
        "2001:db8::1",
        "::1",
        "person@example.org",
        "a1" * 32,
        "0f8fad5b-d9cb-469f-a165-70867728950e",
        "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789",
        "abcdefghijklmnopqrstuvwxyzabcdefghijklmnop",
        "Mozilla/5.0 (Windows NT 10.0) Chrome/143.0",
    ],
)
def test_free_text_hides_anything_identifying(secret: str) -> None:
    text = clean(f"stopped by {secret}")
    assert secret not in text
    assert text.startswith("stopped by [REDACTED]")


def test_named_secrets_are_hidden_and_ordinary_reasons_stay() -> None:
    assert "hunter2" not in clean("api_key=hunter2")
    for reason in ("unexplained_balance_difference", "drawdown reached 10.0%", "daily_loss_limit"):
        assert clean(reason) == reason
    assert len(clean("word " * 200)) == 200
