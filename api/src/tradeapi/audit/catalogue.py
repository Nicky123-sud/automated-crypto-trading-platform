"""What each audit action means to a reader, and the only detail fields that may be shown (S2-21).

The audit log keeps more than a page may show: configuration hashes, credential prefixes, who a
viewer request was about. So nothing is copied from ``details`` unless its field is listed here for
that action, and a listed value is still cleaned (:func:`clean`). An action that is not listed is
shown by its type only, without any detail.

``account.viewer.*`` lists no field on purpose: its row keeps the true outcome, and the caller must
never learn whether an email is registered (S2-13a).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Final, Literal, get_args

from tradeapi.logging import REDACTED, redact

__all__ = ["CATEGORIES", "EVENTS", "OTHER", "Category", "Event", "clean", "event_of", "shown"]

Category = Literal["security", "access", "strategy", "risk", "capital", "trading", "system"]
Severity = Literal["info", "warning", "critical"]
CATEGORIES: Final[tuple[Category, ...]] = get_args(Category)


@dataclass(frozen=True)
class Event:
    category: Category
    severity: Severity
    description: str
    fields: tuple[str, ...] = ()


OTHER: Final = Event("system", "info", "An event was recorded")
_CONFIG: Final = ("strategy", "version", "risk_increasing", "result", "effective_at", "reason")

EVENTS: Final[dict[str, Event]] = {
    # Account rows ------------------------------------------------------------------------------
    "halt.set": Event("risk", "critical", "Trading was stopped", ("level", "reason")),
    "halt.clear": Event("risk", "warning", "A stop was cleared"),
    "halt.cancel_entries": Event(
        "trading",
        "warning",
        "Trading is stopped: the bot tried to cancel waiting entry orders",
        ("cancelled", "kept", "failed", "unrecorded", "not_sent", "source"),
    ),
    "risk.daily_loss.paused": Event(
        "risk", "warning", "New entries were paused for the day", ("trading_day", "reason")
    ),
    "risk.daily_loss.cleared": Event(
        "risk", "info", "The daily pause ended with the trading day", ("trading_day",)
    ),
    "risk.limits.changed": Event(
        "risk",
        "warning",
        "The account's own risk limits were changed",
        ("version", "risk_per_trade", "daily_loss_limit", "max_drawdown", "effective_at"),
    ),
    "risk.limits.cancelled": Event(
        "risk", "info", "A waiting change of the risk limits was cancelled", ("version",)
    ),
    "account.risk_limits.refused": Event(
        "risk", "warning", "A change of the account's risk limits was refused", ("reason",)
    ),
    "alert.acknowledge": Event("risk", "info", "An alert was marked as seen", ("kind",)),
    "account.exchange_key.stored": Event(
        "security", "warning", "An exchange key was stored", ("result",)
    ),
    "account.exchange_key.refused": Event(
        "security", "warning", "An exchange key was refused", ("outcome", "reasons")
    ),
    "account.exchange_key.deleted": Event(
        "security", "warning", "The exchange key was deleted", ("result",)
    ),
    "account.exchange_key.limited": Event(
        "security", "warning", "Too many exchange keys were submitted", ("limit",)
    ),
    "account.exchange_key.integrity_failed": Event(
        "security", "critical", "The stored exchange key failed its integrity check"
    ),
    "account.viewer.granted": Event("access", "info", "Read-only access was requested"),
    "account.viewer.revoked": Event("access", "info", "Read-only access was withdrawn"),
    "account.strategy_config.proposed": Event(
        "strategy", "info", "A strategy configuration was proposed", _CONFIG
    ),
    "account.strategy_config.approved": Event(
        "strategy", "warning", "A strategy configuration was approved", _CONFIG
    ),
    "account.strategy_config.cancelled": Event(
        "strategy", "info", "A strategy configuration was cancelled", _CONFIG
    ),
    "account.strategy_config.withdrawn": Event(
        "strategy", "warning", "A strategy configuration was withdrawn", _CONFIG
    ),
    "account.strategy_config.superseded": Event(
        "strategy", "info", "A strategy configuration was replaced by a newer one", _CONFIG
    ),
    "account.strategy_config.refused": Event(
        "strategy", "warning", "A strategy configuration was refused", _CONFIG
    ),
    "capital.starting.set": Event("capital", "warning", "The starting capital was set", ("label",)),
    "capital.ratchet.set": Event(
        "capital", "warning", "The profit floor setting was changed", ("enabled",)
    ),
    "capital.sweep.confirmed": Event("capital", "warning", "A capital movement was confirmed"),
    "admin.account.disabled": Event("access", "critical", "The account was disabled", ("result",)),
    "admin.account.enabled": Event("access", "warning", "The account was enabled", ("result",)),
    "admin.capital.refused": Event("capital", "warning", "A capital change was refused"),
    # Platform rows (the platform owner only) ----------------------------------------------------
    "auth.login.failure": Event("security", "warning", "A sign-in failed", ("stage",)),
    "auth.login.locked": Event("security", "warning", "A sign-in was locked"),
    "auth.login.throttled": Event(
        "security", "warning", "Sign-ins were slowed down", ("stage", "scope", "suppressed")
    ),
    "auth.login.password_ok": Event("security", "info", "A password was accepted"),
    "auth.totp.failure": Event(
        "security", "warning", "An authenticator code was refused", ("stage", "code_reused")
    ),
    "auth.login.success": Event("security", "info", "A user signed in"),
    "auth.account.switch": Event("access", "info", "A user switched account"),
    "auth.context.switch": Event(
        "access", "warning", "A user switched view", ("from_context", "to_context")
    ),
    "auth.logout": Event("security", "info", "A user signed out"),
    "auth.session.ended": Event("security", "info", "A user ended one of their sessions"),
    "auth.password.changed": Event("security", "warning", "A user changed their password"),
    "auth.password.change_failed": Event(
        "security", "warning", "A password change was refused", ("code_reused",)
    ),
    "auth.password.leaked_refused": Event(
        "security", "info", "A new password was refused because it is on a public leak list"
    ),
    "auth.password.reset": Event(
        "security", "critical", "A password was replaced with a one-time link"
    ),
    "auth.password.reset_requested": Event(
        "security", "warning", "A password-reset link was asked for by email", ("result",)
    ),
    "auth.email.sent": Event("security", "info", "An email was sent", ("kind",)),
    "auth.email.failed": Event("security", "critical", "An email could not be sent", ("kind",)),
    "auth.password.reset_refused": Event(
        "security", "warning", "A password reset was refused", ("code_reused",)
    ),
    "auth.authenticator.reset": Event(
        "security", "critical", "An authenticator was replaced with a one-time link"
    ),
    "auth.authenticator.reset_started": Event(
        "security", "warning", "A new authenticator was shown to a user with a one-time link"
    ),
    "auth.authenticator.reset_refused": Event(
        "security", "warning", "Replacing an authenticator was refused"
    ),
    "auth.bootstrap": Event("security", "critical", "The platform owner's sign-in was set up"),
    "auth.webauthn.registered": Event("security", "warning", "A security key was registered"),
    "auth.webauthn.registration_failed": Event(
        "security", "warning", "A security key could not be registered"
    ),
    "auth.webauthn.revoked": Event("security", "warning", "A security key was revoked"),
    "auth.webauthn.recovery_reset": Event(
        "security", "critical", "All security keys of a user were reset"
    ),
    "auth.webauthn.sign_count_regression": Event(
        "security", "critical", "A security key may have been copied"
    ),
    "auth.stepup.ok": Event("security", "info", "An action was confirmed with a security key"),
    "auth.stepup.failed": Event("security", "warning", "A security-key confirmation was refused"),
    "auth.invitation.accepted": Event("access", "info", "An invitation was accepted"),
    "auth.invitation.refused": Event("access", "warning", "An invitation was refused"),
    "admin.invitation.created": Event("access", "warning", "An invitation was created", ("role",)),
    "admin.invitation.withdrawn": Event(
        "access", "warning", "An invitation was withdrawn", ("result",)
    ),
    "admin.machine_alert.acknowledged": Event(
        "system", "info", "An alert about the machine was marked as seen", ("kind",)
    ),
    "admin.user.disabled": Event("access", "critical", "A user was disabled", ("result",)),
    "admin.user.enabled": Event("access", "warning", "A user was enabled", ("result",)),
    "admin.user.password_reset_link": Event(
        "access", "critical", "A one-time password link was made for a user"
    ),
    "admin.user.authenticator_reset_link": Event(
        "access", "critical", "A one-time link for a lost authenticator was made for a user"
    ),
    "admin.user.erased": Event(
        "access", "critical", "A user's personal data was erased", ("result",)
    ),
    "admin.halt.clear_refused": Event("risk", "warning", "Clearing a stop was refused"),
    "audit.chain.genesis": Event("system", "info", "The audit chain was started"),
}

MAX_TEXT: Final = 200
# Beyond the TD-02 rules (named secrets, bearer tokens, passwords in URLs): anything shaped like an
# address, an email, or a key, hash or token. Too much is hidden rather than too little.
_IDENTIFYING: Final = re.compile(
    r"[^\s@]+@[^\s@]+"  # email
    r"|\b\d{1,3}(?:\.\d{1,3}){3}\b"  # IPv4
    r"|(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?![\w:])"  # IPv6
    r"|(?=[A-Za-z_+/=\-]*\d)[A-Za-z0-9_+/=\-]{24,}"  # keys, hashes, tokens, ids: with a digit,
    r"|[A-Za-z0-9_+/=\-]{40,}"  # so that a reason such as "unexplained_balance_difference" stays
    r"|\bMozilla/\S.*"  # a browser's name
)


def event_of(action: str) -> Event:
    return EVENTS.get(action, OTHER)


def clean(value: str) -> str:
    """Free text that is safe to show: no credential, address, email, key or hash."""
    return _IDENTIFYING.sub(REDACTED, str(redact(value)))[:MAX_TEXT]


def shown(action: str, details: Any) -> dict[str, str]:
    """The listed fields of ``details`` as text; empty and unexpected values are left out."""
    if not isinstance(details, dict):
        return {}
    out = {}
    for name in event_of(action).fields:
        value = details.get(name)
        if isinstance(value, bool):
            out[name] = "yes" if value else "no"
        elif isinstance(value, int | str) and value != "":
            out[name] = clean(str(value))
    return out
