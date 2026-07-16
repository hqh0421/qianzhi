# Legacy migrations

These migrations document the pre-baseline development history. They are not
loaded by Alembic after the schema history was consolidated into revision
`20260716_0001`.

Existing development databases should be stamped to the consolidated baseline
after confirming that their schema is usable. New databases must start from the
active migration files in `migrations/versions`.
