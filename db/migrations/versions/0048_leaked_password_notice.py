"""A session remembers that its password is on the public leak list (TD-31 Part B, #254, A82).

Owner decision, 29 Dec 2026: a password already in use that is on the list keeps working; the person
is told after signing in and asked to change it. The password is only known while it is being
checked, so the answer is kept with the session that the sign-in creates and carried over when the
account or the view changes. A password change ends that session, and the new one says false.

It never says which password, and it is not on ``users``: once the sessions are over nothing live
says it. ``api_app`` writes it with the row (its INSERT right on ``sessions`` is on the whole table)
and cannot change it afterwards: it may update only ``revoked_at`` and ``last_seen_at``.

Rollback: the downgrade drops the column. Nobody is told any more; no sign-in changes.

Revision ID: 0048
Revises: 0045 (TD-67)
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "0048"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE sessions ADD COLUMN password_leaked BOOLEAN NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE sessions DROP COLUMN password_leaked")
