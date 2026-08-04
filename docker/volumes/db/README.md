# Legacy database bootstrap

`legacy_init.sql` is archived for reference and is not mounted into PostgreSQL.
The backend image runs the active Alembic migrations before the API starts.

The active cleanup baseline is `20260804_0035` plus `20260804_0036`; these are
the source of truth for removing retired tables and unreferenced workflow
columns. The archived SQL file is not a runtime initialization file.
