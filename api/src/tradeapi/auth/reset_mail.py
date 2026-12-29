"""The emails about a forgotten or changed password, sent outside the request (S6-18, #499).

A request only puts a job in a queue in memory, so its answer and its time say nothing about the
address. One worker takes the jobs in turn: it makes the link (``auth_email_password_reset`` keeps
the limits), sends the email and writes the audit row. The queue is never stored: it holds the HMAC
of the address, and the token exists only between making the link and sending it. A restart loses
what is waiting, and the person asks again.

The email goes to the address the login has, opened from the database, never to what was typed. The
address of the link comes from ``API_PUBLIC_ORIGIN``, never from a request. An email holds no name,
balance or account. An email that could not be sent after :data:`RETRY_AFTER` is audited and shows
the platform owner the alert ``email_failed``.
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from tradeapi.auth import audit, audit_cap
from tradeapi.auth import sessions as store
from tradeapi.auth.crypto import reset_token_hash
from tradeapi.logging import get_logger
from tradeapi.mail.sender import Mail, Sender
from tradeapi.settings import AuthSecrets

__all__ = ["QUEUE_SIZE", "RETRY_AFTER", "Outbox"]

Kind = Literal["reset_link", "password_changed"]
QUEUE_SIZE: Final = 200
RETRY_AFTER: Final[tuple[float, ...]] = (2, 10, 30)  # seconds between the tries
TOKEN_BYTES: Final = 32

log = get_logger("tradeapi.auth.reset_mail")


@dataclass(frozen=True)
class Asked:
    """Somebody asked for a link for this address."""

    email_hash: str
    ip_hash: str


@dataclass(frozen=True)
class Changed:
    """This user's password was changed."""

    user_id: UUID


def reset_mail(to: str, origin: str, token: str) -> Mail:
    return Mail(
        to,
        "Choose a new password",
        "Somebody asked for a new password for this login.\n\n"
        "Open this link within 30 minutes to choose one. It works once, and it also needs a code"
        " from your authenticator app:\n\n"
        f"{origin}/reset#token={token}\n\n"  # a fragment never reaches a server log
        "If you did not ask for it, ignore this email. Nothing has changed.\n",
    )


def changed_mail(to: str) -> Mail:
    return Mail(
        to,
        "Your password was changed",
        "The password of this login was just changed, and every other session was signed out.\n\n"
        "If this was not you, tell the person who invited you at once.\n",
    )


@dataclass
class Outbox:
    engine: AsyncEngine
    redis: Redis
    secrets: AuthSecrets
    sender: Sender
    origin: str
    retry_after: Sequence[float] = RETRY_AFTER
    jobs: asyncio.Queue[Asked | Changed] = field(
        default_factory=lambda: asyncio.Queue(QUEUE_SIZE), init=False
    )

    def add(self, job: Asked | Changed) -> None:
        """Never waits and never fails: with a full queue the job is dropped and logged."""
        try:
            self.jobs.put_nowait(job)
        except asyncio.QueueFull:
            log.error("email_queue_full")

    async def run(self) -> None:
        """Jobs in turn, until cancelled. A failed one never stops the next."""
        while True:
            job = await self.jobs.get()
            try:
                await self._handle(job)
            except Exception as exc:
                log.error("email_job_failed", error_type=type(exc).__name__)
            finally:
                self.jobs.task_done()

    async def _handle(self, job: Asked | Changed) -> None:
        if isinstance(job, Changed):
            async with self.engine.begin() as conn:
                to = await self._address(conn, job.user_id)
            await self._deliver("password_changed", job.user_id, changed_mail(to))
            return
        token = secrets.token_urlsafe(TOKEN_BYTES)
        async with self.engine.begin() as conn:
            hashed = reset_token_hash(self.secrets.auth_hmac_key_bytes, token)
            row = await conn.execute(
                text("SELECT result, user_id FROM auth_email_password_reset(:e, :t)"),
                {"e": job.email_hash, "t": hashed},
            )
            result, user_id = row.one()
            if result != "ok":
                await self._audit_refusal(conn, job, str(result), user_id)
                return
            to = await self._address(conn, user_id)
            await audit.record(conn, "auth.password.reset_requested", user_id, result="ok")
        await self._deliver("reset_link", user_id, reset_mail(to, self.origin, token))

    async def _audit_refusal(
        self, conn: AsyncConnection, job: Asked, result: str, user_id: UUID | None
    ) -> None:
        """TD-12: one row per reason and client address in 15 minutes; the rest are counted."""
        suppressed = await audit_cap.admit(
            self.redis, "auth.password.reset_requested", result, job.ip_hash
        )
        if suppressed is not None:
            more = {"suppressed": suppressed} if suppressed else {}
            await audit.record(
                conn, "auth.password.reset_requested", user_id, result=result, **more
            )

    async def _address(self, conn: AsyncConnection, user_id: UUID) -> str:
        await store.act_as(conn, user_id)
        return await store.user_email(conn, user_id, self.secrets.pii_kek_bytes)

    async def _deliver(self, kind: Kind, user_id: UUID, mail: Mail) -> None:
        sent = await self._send(mail)
        async with self.engine.begin() as conn:
            await conn.execute(text("SELECT mail_finished(:ok)"), {"ok": sent})
            await audit.record(
                conn, "auth.email.sent" if sent else "auth.email.failed", user_id, kind=kind
            )

    async def _send(self, mail: Mail) -> bool:
        for pause in (*self.retry_after, None):
            try:
                await asyncio.to_thread(self.sender.send, mail)
            except Exception as exc:  # the type only: a message could hold the address
                log.warning("email_not_sent", error_type=type(exc).__name__)
            else:
                return True
            if pause is not None:
                await asyncio.sleep(pause)
        return False
