"""Hash-chained audit log; actor_user_id integrity (S2-06, FR-31, review note on #40).

- ``audit_log`` gains ``chain_seq``, ``prev_hash`` and ``hash``. A BEFORE INSERT trigger
  (``audit_chain``, SECURITY DEFINER) chains **every** writer: it locks the one row of
  ``audit_chain_head`` (``FOR UPDATE``, held until commit, so inserts are serialised and the chain
  stays linear), sets ``chain_seq = head.seq + 1``, ``prev_hash = head.hash`` and
  ``hash = sha256(prev_hash || convert_to(audit_canonical(row), 'UTF8'))``, then moves the head.
  The first ``prev_hash`` is 32 zero bytes. A supplied ``chain_seq``, ``prev_hash`` or ``hash`` is
  refused, and so is ``details`` holding a non-integer JSON number (no floats; money is a string).
- ``audit_canonical`` renders every column (including ``actor_user_id`` and ``account_id``) as a
  JSON array in a fixed order, with the time in UTC to the microsecond.
- Existing rows are chained in ``id`` order under an ACCESS EXCLUSIVE lock, then a genesis row
  (``audit.chain.genesis``) records how many were backfilled. Rows written before this migration
  are attested from here on; earlier tampering cannot be detected.
- ``actor_user_id`` gets a foreign key to ``users``. The upgrade aborts, changing nothing, if any
  row's ``actor_user_id`` matches no user.
- ``record_auth_event`` (same signature and grants) also refuses an ``actor_user_id`` that differs
  from ``app.user_id`` when both are set.

No application role gets any privilege on ``audit_chain_head``, and UPDATE and DELETE on
``audit_log`` stay ungranted. A superuser who rewrites the whole chain and the head is not
detectable here; anchoring the head hash outside the database is S7-04.

The downgrade drops the trigger, the functions, the head table, the foreign key and the three
columns (the chain data is lost; the audit rows are kept) and restores the 0003 function exactly.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UPGRADE = """
LOCK TABLE audit_log IN ACCESS EXCLUSIVE MODE;
-- A table owner that is not a superuser is bound by FORCE RLS; with row_security off such a role
-- gets an error instead of silently skipping rows it cannot see (fail closed).
SELECT set_config('row_security', 'off', true);
SELECT set_config('app.scope', 'platform', true);

-- actor_user_id integrity: abort rather than guess -----------------------------------------------
DO $$
DECLARE
    dangling BIGINT;
BEGIN
    SELECT count(*) INTO dangling
      FROM public.audit_log a
     WHERE a.actor_user_id IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id = a.actor_user_id);
    IF dangling > 0 THEN
        RAISE EXCEPTION
            'audit_log has % row(s) whose actor_user_id matches no user; fix them first', dangling;
    END IF;
END
$$;
ALTER TABLE audit_log ADD CONSTRAINT audit_log_actor_user_id_fkey
    FOREIGN KEY (actor_user_id) REFERENCES users (id);

ALTER TABLE audit_log
    ADD COLUMN chain_seq BIGINT,
    ADD COLUMN prev_hash BYTEA,
    ADD COLUMN hash      BYTEA;

-- Canonical form ---------------------------------------------------------------------------------
-- A JSON array keeps the field order; details is rendered by PostgreSQL's canonical jsonb text.
-- The time format uses no locale-dependent pattern, so the result depends only on the arguments.
CREATE FUNCTION audit_canonical(
    chain_seq bigint, id bigint, occurred_at timestamptz, actor text, action text,
    actor_user_id uuid, account_id uuid, details jsonb
) RETURNS text LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
    SELECT jsonb_build_array(
        chain_seq,
        id,
        to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        actor,
        action,
        actor_user_id,
        account_id,
        details
    )::text
$$;

-- The chain head: exactly one row, no privilege for any application role -------------------------
CREATE TABLE audit_chain_head (
    id   SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    seq  BIGINT   NOT NULL CHECK (seq >= 0),
    hash BYTEA    NOT NULL CHECK (length(hash) = 32)
);
REVOKE ALL ON audit_chain_head FROM PUBLIC;

-- Backfill existing rows in id order (written serially in practice; the order is recorded here) --
DO $$
DECLARE
    r RECORD;
    n BIGINT := 0;
    prev BYTEA := '\\x0000000000000000000000000000000000000000000000000000000000000000'::bytea;
    h BYTEA;
BEGIN
    FOR r IN SELECT * FROM public.audit_log ORDER BY id LOOP
        n := n + 1;
        h := sha256(prev || convert_to(public.audit_canonical(
            n, r.id, r.occurred_at, r.actor, r.action, r.actor_user_id, r.account_id, r.details
        ), 'UTF8'));
        UPDATE public.audit_log SET chain_seq = n, prev_hash = prev, hash = h WHERE id = r.id;
        prev := h;
    END LOOP;
    INSERT INTO public.audit_chain_head (id, seq, hash) VALUES (1, n, prev);
END
$$;

ALTER TABLE audit_log
    ALTER COLUMN chain_seq SET NOT NULL,
    ALTER COLUMN prev_hash SET NOT NULL,
    ALTER COLUMN hash SET NOT NULL,
    ADD CONSTRAINT audit_log_chain_seq_key UNIQUE (chain_seq);

-- The trigger: chains every writer ---------------------------------------------------------------
CREATE FUNCTION audit_chain() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    head_seq BIGINT;
    head_hash BYTEA;
BEGIN
    IF NEW.chain_seq IS NOT NULL OR NEW.prev_hash IS NOT NULL OR NEW.hash IS NOT NULL THEN
        RAISE EXCEPTION 'audit_chain: chain_seq, prev_hash and hash are set by the database';
    END IF;
    IF jsonb_path_exists(
        coalesce(NEW.details, '{}'::jsonb),
        'lax $.** ? (@.type() == "number" && @ != @.floor())'
    ) THEN
        RAISE EXCEPTION 'audit_chain: details must not hold a non-integer number';
    END IF;
    SELECT h.seq, h.hash INTO head_seq, head_hash
      FROM public.audit_chain_head h WHERE h.id = 1 FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_chain: the chain head is missing';
    END IF;
    NEW.chain_seq := head_seq + 1;
    NEW.prev_hash := head_hash;
    NEW.hash := sha256(head_hash || convert_to(public.audit_canonical(
        NEW.chain_seq, NEW.id, NEW.occurred_at, NEW.actor, NEW.action,
        NEW.actor_user_id, NEW.account_id, NEW.details
    ), 'UTF8'));
    UPDATE public.audit_chain_head SET seq = NEW.chain_seq, hash = NEW.hash WHERE id = 1;
    RETURN NEW;
END
$$;
REVOKE ALL ON FUNCTION audit_chain() FROM PUBLIC;
CREATE TRIGGER audit_chain BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_chain();

-- record_auth_event: the actor must be the session user when both are known (#40) ---------------
CREATE OR REPLACE FUNCTION record_auth_event(actor_user_id uuid, action text, details jsonb)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    IF record_auth_event.action IS NULL
       OR left(record_auth_event.action, 5) <> 'auth.'
       OR length(record_auth_event.action) > 64
    THEN
        RAISE EXCEPTION 'record_auth_event: only auth.* actions are allowed';
    END IF;
    IF record_auth_event.actor_user_id IS NOT NULL
       AND public.app_user_id() IS NOT NULL
       AND record_auth_event.actor_user_id <> public.app_user_id()
    THEN
        RAISE EXCEPTION 'record_auth_event: actor_user_id must be the session user';
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (
        NULL,
        'api',
        record_auth_event.action,
        record_auth_event.actor_user_id,
        coalesce(record_auth_event.details, '{}'::jsonb)
    );
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;

-- Genesis row: chained by the trigger, records the backfill --------------------------------------
INSERT INTO audit_log (account_id, actor, action, details)
SELECT NULL, 'migration', 'audit.chain.genesis', jsonb_build_object(
    'backfilled_rows', count(*),
    'first_id', min(id),
    'last_id', max(id)
) FROM audit_log;

RESET row_security;
"""

# The 0003 body of record_auth_event, byte for byte (the schema-shape test compares its md5).
RECORD_AUTH_EVENT_0003 = """
CREATE OR REPLACE FUNCTION record_auth_event(actor_user_id uuid, action text, details jsonb)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    previous TEXT := current_setting('app.scope', true);
BEGIN
    IF record_auth_event.action IS NULL
       OR left(record_auth_event.action, 5) <> 'auth.'
       OR length(record_auth_event.action) > 64
    THEN
        RAISE EXCEPTION 'record_auth_event: only auth.* actions are allowed';
    END IF;
    PERFORM set_config('app.scope', 'platform', true);
    INSERT INTO public.audit_log (account_id, actor, action, actor_user_id, details)
    VALUES (
        NULL,
        'api',
        record_auth_event.action,
        record_auth_event.actor_user_id,
        coalesce(record_auth_event.details, '{}'::jsonb)
    );
    PERFORM set_config('app.scope', coalesce(previous, ''), true);
END
$$;
"""

DOWNGRADE = (
    """
DROP TRIGGER audit_chain ON audit_log;
DROP FUNCTION audit_chain();
DROP TABLE audit_chain_head;
DROP FUNCTION audit_canonical(bigint, bigint, timestamptz, text, text, uuid, uuid, jsonb);
ALTER TABLE audit_log DROP CONSTRAINT audit_log_chain_seq_key;
ALTER TABLE audit_log DROP COLUMN hash, DROP COLUMN prev_hash, DROP COLUMN chain_seq;
ALTER TABLE audit_log DROP CONSTRAINT audit_log_actor_user_id_fkey;
"""
    + RECORD_AUTH_EVENT_0003
)


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
