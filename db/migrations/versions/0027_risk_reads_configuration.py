"""The risk service reads the approved strategy configurations (S4-23, #328; ADR-018).

The bot has no database connection, so it gets its configuration from the risk service, and the
service checks on every approval request that the version named is the one in force. ``risk_app``
therefore gets what ``trading_app`` has since 0014: SELECT on ``strategy_configs`` and
``config_approvals`` (row-level security keeps it to the session's account) and EXECUTE on the two
security-invoker readers. It still cannot propose, approve, cancel or change a configuration.

Revision ID: 0027
Revises: 0025 (S3-14)
Create Date: 2026-12-25
"""

from __future__ import annotations

from alembic import op

revision = "0027"
down_revision = "0025"
branch_labels = None
depends_on = None

UPGRADE = """
GRANT SELECT ON strategy_configs, config_approvals TO risk_app;
GRANT EXECUTE ON FUNCTION strategy_config_valid(text[], numeric, jsonb) TO risk_app;
GRANT EXECUTE ON FUNCTION strategy_config_in_force(uuid, text, timestamptz) TO risk_app;
"""

DOWNGRADE = """
REVOKE EXECUTE ON FUNCTION strategy_config_in_force(uuid, text, timestamptz) FROM risk_app;
REVOKE EXECUTE ON FUNCTION strategy_config_valid(text[], numeric, jsonb) FROM risk_app;
REVOKE SELECT ON strategy_configs, config_approvals FROM risk_app;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
