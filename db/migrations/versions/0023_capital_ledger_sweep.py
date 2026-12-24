"""Capital ledger postings and the owner's sweep confirmation (S4-13 Part A, #71; ADR-002).

No new table: ``capital_ledger`` (0001, per account with forced RLS since 0002) already has every
entry type. ``trading_app`` keeps SELECT and INSERT only, so a row is never edited or deleted.

- ``capital_ledger_once``: ``(account_id, entry_type, reference)`` is unique where a reference is
  given, so a posting, a week's instruction or a confirmation is written at most once.
- ``sweep_confirmed_by_owner_only``: a **restrictive** INSERT policy; ``trading_app`` cannot write
  a ``sweep_confirmed`` row. Only ``sweep_confirm`` does.
- ``sweep_confirm(actor, account, instruction, moved)`` (``api_app``): the session's user, who must
  be an enabled account owner of the session's account, states the amount they moved by hand. Only
  the latest instruction can be confirmed, once. The ledger row holds the amount as money that
  left the account (negative); the audit row is written last. It moves nothing.
- ``sweep_instructions()`` (``api_app``): the session account's latest 20 instructions with their
  confirmation and the difference. ``api_app`` still has no SELECT on ``capital_ledger``.

Both functions filter by account explicitly, because a definer may bypass row-level security.

Revision ID: 0023
Revises: 0022 (TD-33; stacked on its PR until it merges)
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

UPGRADE = r"""
CREATE UNIQUE INDEX capital_ledger_once ON capital_ledger (account_id, entry_type, reference)
    WHERE reference IS NOT NULL;

CREATE POLICY sweep_confirmed_by_owner_only ON capital_ledger AS RESTRICTIVE
    FOR INSERT TO trading_app WITH CHECK (entry_type <> 'sweep_confirmed');

-- result: confirmed | already_confirmed | superseded | not_found
CREATE FUNCTION sweep_confirm(actor uuid, account uuid, instruction bigint, moved numeric)
    RETURNS TABLE (result text, instructed numeric, difference numeric)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    wanted NUMERIC;
    latest BIGINT;
    new_id BIGINT;
BEGIN
    IF sweep_confirm.actor IS NULL
       OR sweep_confirm.actor IS DISTINCT FROM public.app_user_id()
       OR sweep_confirm.account IS NULL
       OR sweep_confirm.account IS DISTINCT FROM public.app_account_id()
    THEN
        RAISE EXCEPTION USING ERRCODE = '42501',
            MESSAGE = 'actor and account must be the session user and account';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.account_memberships m
          JOIN public.users u ON u.id = m.user_id
          JOIN public.accounts a ON a.id = m.account_id
         WHERE m.account_id = sweep_confirm.account AND m.user_id = sweep_confirm.actor
           AND m.role = 'account_owner' AND u.disabled_at IS NULL AND a.status = 'active'
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'account owner only';
    END IF;
    IF sweep_confirm.moved IS NULL OR NOT (sweep_confirm.moved > 0)
       OR sweep_confirm.moved = 'NaN'::numeric OR sweep_confirm.moved = 'Infinity'::numeric
    THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'the amount moved must be above zero';
    END IF;
    SELECT l.amount INTO wanted FROM public.capital_ledger l
     WHERE l.account_id = sweep_confirm.account AND l.id = sweep_confirm.instruction
       AND l.entry_type = 'sweep_instruction';
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::text, NULL::numeric, NULL::numeric;
        RETURN;
    END IF;
    SELECT max(l.id) INTO latest FROM public.capital_ledger l
     WHERE l.account_id = sweep_confirm.account AND l.entry_type = 'sweep_instruction';
    IF latest <> sweep_confirm.instruction THEN
        RETURN QUERY SELECT 'superseded'::text, wanted, NULL::numeric;
        RETURN;
    END IF;
    INSERT INTO public.capital_ledger (account_id, entry_type, amount, currency, reference, details)
    VALUES (sweep_confirm.account, 'sweep_confirmed', -sweep_confirm.moved, 'USDT',
            'instruction:' || sweep_confirm.instruction::text,
            jsonb_build_object('instruction_id', sweep_confirm.instruction,
                               'instructed', wanted::text,
                               'difference', (sweep_confirm.moved - wanted)::text))
    ON CONFLICT (account_id, entry_type, reference) WHERE reference IS NOT NULL DO NOTHING
    RETURNING id INTO new_id;
    IF new_id IS NULL THEN
        RETURN QUERY SELECT 'already_confirmed'::text, wanted, NULL::numeric;
        RETURN;
    END IF;
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (sweep_confirm.account, 'account owner', 'capital.sweep.confirmed', sweep_confirm.actor,
            jsonb_build_object('instruction_id', sweep_confirm.instruction,
                               'instructed', wanted::text,
                               'moved', sweep_confirm.moved::text,
                               'difference', (sweep_confirm.moved - wanted)::text));
    RETURN QUERY SELECT 'confirmed'::text, wanted, sweep_confirm.moved - wanted;
END
$$;

CREATE FUNCTION sweep_instructions()
    RETURNS TABLE (id bigint, instructed_at timestamptz, period text, source text,
                   instructed numeric, confirmed_at timestamptz, moved numeric)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT i.id, i.occurred_at, i.details->>'period', i.details->>'source', i.amount,
           c.occurred_at, -c.amount
      FROM public.capital_ledger i
      LEFT JOIN public.capital_ledger c
             ON c.account_id = i.account_id AND c.entry_type = 'sweep_confirmed'
            AND c.reference = 'instruction:' || i.id::text
     WHERE i.account_id = public.app_account_id() AND i.entry_type = 'sweep_instruction'
     ORDER BY i.id DESC LIMIT 20
$$;

REVOKE ALL ON FUNCTION sweep_confirm(uuid, uuid, bigint, numeric) FROM PUBLIC;
REVOKE ALL ON FUNCTION sweep_instructions() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sweep_confirm(uuid, uuid, bigint, numeric) TO api_app;
GRANT EXECUTE ON FUNCTION sweep_instructions() TO api_app;
"""

DOWNGRADE = r"""
DROP FUNCTION sweep_instructions();
DROP FUNCTION sweep_confirm(uuid, uuid, bigint, numeric);
DROP POLICY sweep_confirmed_by_owner_only ON capital_ledger;
DROP INDEX capital_ledger_once;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
