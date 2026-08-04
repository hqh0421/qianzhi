# Legacy SQL bootstrap

`legacy_init.sql` is retained only as historical reference. It is no longer
executed by local development or Docker deployment.

Alembic migrations under `backend/migrations/versions` are the only supported
source for database schema initialization and upgrades.

The current cleanup baseline is migrations `20260804_0035` and
`20260804_0036`. They remove the retired `agents` and `agent_runs` tables plus
three unreferenced workflow columns. The archived SQL files are not deployment
inputs and are kept only for historical comparison.
