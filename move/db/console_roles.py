"""Database roles for the SQL field: it must not run statements with the app's own rights.

The app usually connects as a superuser (the database owner from docker compose). A superuser
can run programs on the server (COPY ... TO PROGRAM) and read its files. The SQL field
therefore switches to move_console_read (SELECT) or move_console_write (also INSERT, UPDATE,
DELETE). A superuser session may switch roles back (SET ROLE checks the session user), so the
ways to do that are closed for everyone but superusers: set_config(), DO blocks (plpgsql) and
temporary functions with a SET clause.

The grants are made again before every statement, so they also cover tables added later and
a database restored from a back-up (pg_restore --no-privileges drops them).
"""

import psycopg

READ_ROLE = "move_console_read"
WRITE_ROLE = "move_console_write"
CREATE_ROLES = f"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{READ_ROLE}') THEN
        CREATE ROLE {READ_ROLE} NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{WRITE_ROLE}') THEN
        CREATE ROLE {WRITE_ROLE} NOLOGIN;
    END IF;
END $$
"""
GRANTS = (
    f"GRANT USAGE ON SCHEMA public TO {READ_ROLE}, {WRITE_ROLE}",
    f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READ_ROLE}, {WRITE_ROLE}",
    f"GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {READ_ROLE}",
    f"GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {WRITE_ROLE}",
    f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {WRITE_ROLE}",
)
ESCAPES_CLOSED = (
    "REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC",
    "REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC",
    "DO $$ BEGIN EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', "
    "current_database()); END $$",
)
ESCAPES_OPENED = (
    "GRANT EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO PUBLIC",
    "GRANT USAGE ON LANGUAGE plpgsql TO PUBLIC",
    "DO $$ BEGIN EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', "
    "current_database()); END $$",
)


def is_superuser(cursor: psycopg.Cursor) -> bool:
    """Whether the connection runs as a superuser (only then are the roles needed and possible)."""
    cursor.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
    row = cursor.fetchone()
    return bool(row and row[0])


def ensure_console_roles(cursor: psycopg.Cursor) -> bool:
    """Create the roles and grants if needed; False when the connection is no superuser."""
    if not is_superuser(cursor):
        return False
    for statement in (CREATE_ROLES, *GRANTS, *ESCAPES_CLOSED):
        cursor.execute(statement)
    return True
