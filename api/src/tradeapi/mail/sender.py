"""Where an email goes (S6-18, #499).

One sender exists, the **mailbox file**, for development and tests: every email becomes one line of
JSON, and nothing leaves the computer. It holds working reset links, so ``API_ENV=production``
refuses it. The sender for a deployment (Amazon SES, through a role that may only send, from one
address) comes with the owner's approval of the account and of the package it needs; until then no
real email can be sent. A sender never logs an address or a text.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from tradeapi.settings import Settings

__all__ = ["Mail", "MailboxSender", "Sender", "build_sender"]


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str

    def __repr__(self) -> str:
        return "Mail(...)"  # never an address or a link in a traceback or a log


class Sender(Protocol):
    def send(self, mail: Mail) -> None:
        """Hand the email over. Raises if that is not certain. Runs in a worker thread."""
        ...


class MailboxSender:
    def __init__(self, path: Path) -> None:
        self._path = path

    def send(self, mail: Mail) -> None:
        line = json.dumps(asdict(mail), ensure_ascii=True) + "\n"
        handle = os.open(self._path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(handle, "a", encoding="ascii") as mailbox:
            mailbox.write(line)


def build_sender(settings: Settings) -> Sender | None:
    """None: email is off."""
    if settings.mail_mode == "mailbox" and settings.mail_mailbox is not None:
        return MailboxSender(settings.mail_mailbox)
    return None
