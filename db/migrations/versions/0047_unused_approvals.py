"""An approval the practice bot will not use no longer counts as exposure (TD-75, #462; ADR-017).

An approval counts as exposure for 15 minutes, or until its order is known to have closed. If the
bot never uses it (the answer came too late, or the entry was dropped), its pair stayed blocked for
all that time. Now the bot can say so.

``practice_unused_approval(account, request)``, for the session's own practice account only and
under the account's lock:

- the request is not decided yet: it is recorded as **refused**, so an approval still on its way can
  never appear (one decision per request, 0011);
- it was approved and no order or fill names it: ``practice_unused_approvals`` gets a row, and the
  approval counts no more (``riskengine.practice.read_books``) and is never answered again
  (``riskengine.store``);
- an order or a fill names it: ``in_use``, and nothing changes.

If an order or a fill for such an approval is reported after all, it is recorded as usual, counts
as exposure again and halts the account at L2: the caps were decided without it.

``practice_exposure`` (0037), what the dashboard shows, follows the same rule.

``risk_app`` reads the table and calls the function. The table is append-only.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-29
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE TABLE practice_unused_approvals (
    approval_id   UUID        PRIMARY KEY REFERENCES risk_approvals (id),
    account_id    UUID        NOT NULL REFERENCES accounts (id),
    given_back_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
COMMENT ON TABLE practice_unused_approvals IS
    'TD-75: approvals the practice bot said it will not use; they no longer count as exposure';
ALTER TABLE practice_unused_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_unused_approvals FORCE ROW LEVEL SECURITY;
CREATE POLICY account_isolation ON practice_unused_approvals
    USING (account_id = app_account_id()) WITH CHECK (account_id = app_account_id());

-- result: recorded | duplicate | in_use (an order or a fill names it: it keeps counting)
CREATE FUNCTION practice_unused_approval(account uuid, request uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    found_approval public.risk_approvals%ROWTYPE;
BEGIN
    PERFORM public.practice_require(practice_unused_approval.account);
    PERFORM public.practice_lock(practice_unused_approval.account);
    -- Every approval is recorded under this same lock, so there are only two cases: it is recorded
    -- already, or this refusal takes its place for ever.
    INSERT INTO public.risk_approvals (account_id, request_id, contract_version, decision, reasons)
    VALUES (practice_unused_approval.account, practice_unused_approval.request, 'v1', 'refuse',
            ARRAY['approval_given_back'])
    ON CONFLICT (account_id, request_id) DO NOTHING;
    IF FOUND THEN
        RETURN 'recorded';
    END IF;
    SELECT * INTO STRICT found_approval FROM public.risk_approvals a
     WHERE a.account_id = practice_unused_approval.account
       AND a.request_id = practice_unused_approval.request;
    IF found_approval.decision <> 'approve' THEN
        RETURN 'duplicate';  -- nothing was reserved
    END IF;
    IF EXISTS (SELECT 1 FROM public.practice_orders o
                WHERE o.account_id = found_approval.account_id
                  AND o.approval_id = found_approval.id)
       OR EXISTS (SELECT 1 FROM public.practice_fills f
                   WHERE f.account_id = found_approval.account_id
                     AND f.approval_id = found_approval.id)
    THEN
        RETURN 'in_use';
    END IF;
    INSERT INTO public.practice_unused_approvals (approval_id, account_id)
    VALUES (found_approval.id, found_approval.account_id)
    ON CONFLICT (approval_id) DO NOTHING;
    RETURN CASE WHEN FOUND THEN 'recorded' ELSE 'duplicate' END;
END
$$;

-- An order or a fill for an approval that was given back: recorded (the bot holds it), and L2.
CREATE FUNCTION practice_used_after_return() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.practice_unused_approvals u
                WHERE u.account_id = NEW.account_id AND u.approval_id = NEW.approval_id)
    THEN
        PERFORM public.practice_order_halt(NEW.account_id, 'used_after_return',
            coalesce(to_jsonb(NEW)->>'order_ref', to_jsonb(NEW)->>'fill_ref'), NEW.symbol,
            NEW.side);
    END IF;
    RETURN NULL;
END
$$;
CREATE TRIGGER practice_used_after_return AFTER INSERT ON practice_orders
    FOR EACH ROW EXECUTE FUNCTION practice_used_after_return();
CREATE TRIGGER practice_used_after_return AFTER INSERT ON practice_fills
    FOR EACH ROW EXECUTE FUNCTION practice_used_after_return();

REVOKE ALL ON practice_unused_approvals FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_unused_approval(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION practice_used_after_return() FROM PUBLIC;
GRANT SELECT ON practice_unused_approvals TO risk_app;
GRANT EXECUTE ON FUNCTION practice_unused_approval(uuid, uuid) TO risk_app;
"""

DOWNGRADE = r"""
DROP TRIGGER practice_used_after_return ON practice_fills;
DROP TRIGGER practice_used_after_return ON practice_orders;
DROP FUNCTION practice_used_after_return();
DROP FUNCTION practice_unused_approval(uuid, uuid);
DROP TABLE practice_unused_approvals;
"""


# practice_exposure as in 0037, with one more condition on an approval that still counts.
CLOSED = "AND o.approval_id = a.id AND o.state <> 'submitted')"
GIVEN_BACK = """
             AND (coalesce(f.filled, 0) > 0
                  OR EXISTS (SELECT 1 FROM public.practice_orders o
                              WHERE o.account_id = practice_exposure.account
                                AND o.approval_id = a.id)
                  OR NOT EXISTS (SELECT 1 FROM public.practice_unused_approvals u
                                  WHERE u.account_id = practice_exposure.account
                                    AND u.approval_id = a.id))"""


def _exposure_0037() -> str:
    path = Path(__file__).with_name("0037_risk_status_reads.py")
    spec = importlib.util.spec_from_file_location("migration_0037", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("migration 0037 is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    start = module.UPGRADE.index("CREATE FUNCTION practice_exposure(")
    end = module.UPGRADE.index("$$;", start) + len("$$;")
    found = str(module.UPGRADE[start:end])
    if found.count(CLOSED) != 1:
        raise RuntimeError("practice_exposure of 0037 is not as expected")
    return found.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


def upgrade() -> None:
    op.execute(UPGRADE)
    op.execute(_exposure_0037().replace(CLOSED, CLOSED + GIVEN_BACK))


def downgrade() -> None:
    op.execute(_exposure_0037())
    op.execute(DOWNGRADE)
