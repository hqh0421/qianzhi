# Legacy database bootstrap

`legacy_init.sql` is archived for reference and is not mounted into PostgreSQL.
`docker-compose.bundle.yaml` removed the `docker-entrypoint-initdb.d` mount:
running both it and the full Alembic chain on an empty database duplicates
tables (`embedding_caches`), while baseline `0001` creates the `vector` extension
itself. The `migrations` one-shot service in the bundle Compose runs
`alembic upgrade head`; `backend` and `worker` wait for
`service_completed_successfully` before starting. Updates use the same entry
via `scripts/deploy-v2-remote.sh`.

The active cleanup baseline is `20260804_0035` plus `20260804_0036`; these are
the source of truth for removing retired tables and unreferenced workflow
columns. The archived SQL file is not a runtime initialization file.

`bundle_init.sql` (relocated from `dist/qianzhi-stack-latest/volumes/db/init.sql`)
is retained as the container bundle schema baseline verified by SQL contract tests.
