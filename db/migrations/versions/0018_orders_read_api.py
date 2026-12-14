"""The account's orders and fills, readable by the API (S4-16 Part A, #234).

``api_app`` gets SELECT on ``orders`` and ``fills`` only: not ``order_transitions``, and no
INSERT, UPDATE or DELETE on anything (the 0017 functions stay ``trading_app``'s alone). Both tables
keep their forced row-level security on ``app_account_id()``, so the API sees the rows of the
account its transaction is set to (``tradeapi.db.account_tx``) and no other account's. Changes a
grant: critical (CLAUDE.md).

Revision ID: 0018
Revises: 0017 (S4-10)
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

UPGRADE = "GRANT SELECT ON orders, fills TO api_app;"
DOWNGRADE = "REVOKE SELECT ON orders, fills FROM api_app;"


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
