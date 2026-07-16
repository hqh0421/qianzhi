# Legacy SQL bootstrap

`legacy_init.sql` is retained only as historical reference. It is no longer
executed by local development or Docker deployment.

Alembic migrations under `backend/migrations/versions` are the only supported
source for database schema initialization and upgrades.
