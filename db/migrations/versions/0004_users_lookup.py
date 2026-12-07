"""Users lookup functions; api_app loses SELECT on users (S2-04, review note on #38).

``users`` has no row-level security, and after 0003 ``api_app`` could still read every row,
including every ``password_hash``. This migration removes that grant and gives the API two narrow
``SECURITY DEFINER`` lookups instead:

- ``auth_user_by_email(email)``: at most one row ``(id, password_hash, platform_role, disabled)``.
  Only ``POST /auth/login`` uses it; it is the one path that needs the hash.
- ``auth_user_by_id(user_id)``: at most one row ``(id, email, platform_role, disabled)``, never
  the hash, and only for the signed-in user: the argument must equal ``app.user_id`` (set from
  the session row found by its token hash), otherwise no row.

Both run as the table owner with a fixed ``search_path``; ``EXECUTE`` is revoked from PUBLIC and
granted to ``api_app`` only. Foreign-key checks on ``users`` and the owner bootstrap run as the
table owner, so they are unaffected. Migrations 0001 to 0003 are unchanged; the downgrade restores
the 0003 shape exactly.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UPGRADE = """
REVOKE SELECT ON users FROM api_app;

-- Login: the only lookup that returns the password hash. Emails are stored lower-case (CHECK on
-- users.email); the caller normalises before calling.
CREATE FUNCTION auth_user_by_email(email text)
    RETURNS TABLE (id uuid, password_hash text, platform_role text, disabled boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT u.id, u.password_hash, u.platform_role, u.disabled_at IS NOT NULL
      FROM public.users u
     WHERE u.email = auth_user_by_email.email
$$;

-- The signed-in user only: no row unless app.user_id equals the argument (an unset setting is
-- NULL, and a comparison with NULL is never true). Never returns the password hash.
-- The parameter is named user_id, not id: a RETURNS TABLE column may not share a parameter's name.
CREATE FUNCTION auth_user_by_id(user_id uuid)
    RETURNS TABLE (id uuid, email text, platform_role text, disabled boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT u.id, u.email, u.platform_role, u.disabled_at IS NOT NULL
      FROM public.users u
     WHERE u.id = auth_user_by_id.user_id
       AND auth_user_by_id.user_id = public.app_user_id()
$$;

REVOKE ALL ON FUNCTION auth_user_by_email(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_user_by_id(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_user_by_email(text) TO api_app;
GRANT EXECUTE ON FUNCTION auth_user_by_id(uuid) TO api_app;
"""

DOWNGRADE = """
DROP FUNCTION auth_user_by_id(uuid);
DROP FUNCTION auth_user_by_email(text);
GRANT SELECT ON users TO api_app;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
