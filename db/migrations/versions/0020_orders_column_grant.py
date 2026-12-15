"""The API reads only the order and fill columns it serves (TD-35, #266; A27, ADR-012).

0018 granted ``api_app`` SELECT on the whole ``orders`` and ``fills`` tables, so the S4-16 "never
served" fields (``orders.client_order_id``, ``orders.source_id``, ``orders.exchange_order_id``,
``fills.trade_id``) were kept out of responses by the query code alone. This revokes the
table-level grant and grants column-level SELECT on exactly the columns the API reads. The
row-level security policies (0017) use ``account_id`` only, which is granted. Nothing else
changes: no other role, no policy, no response. Changes a grant: critical (CLAUDE.md).

Revision ID: 0020
Revises: 0019 (S4-12 Part A; stacked on its PR until it merges)
Create Date: 2026-12-15
"""

from __future__ import annotations

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

UPGRADE = """
REVOKE SELECT ON orders, fills FROM api_app;
GRANT SELECT (id, account_id, venue, pair, side, order_type, quantity, price, state,
              filled_quantity, created_at, updated_at) ON orders TO api_app;
GRANT SELECT (id, account_id, order_id, quantity, price, fee, fee_asset, filled_at)
    ON fills TO api_app;
"""

DOWNGRADE = """
REVOKE SELECT (id, account_id, venue, pair, side, order_type, quantity, price, state,
               filled_quantity, created_at, updated_at) ON orders FROM api_app;
REVOKE SELECT (id, account_id, order_id, quantity, price, fee, fee_asset, filled_at)
    ON fills FROM api_app;
GRANT SELECT ON orders, fills TO api_app;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
