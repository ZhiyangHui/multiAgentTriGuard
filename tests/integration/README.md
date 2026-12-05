# Integration tests

`tests/integration/`

Transactions, migrations, competing claims, delivery and component failures.

## Responsibilities and boundaries

Use isolated test resources and clean up test-owned state without touching operational records.

## Batch recovery on PostgreSQL

Set `TRIGUARD_TEST_DATABASE_URL` to a dedicated PostgreSQL test database using the psycopg driver.
The integration harness creates a private schema per test. Run
`.venv/bin/python -m pytest tests/integration/test_batch_execution.py -q` to exercise overlapping
resume requests, simultaneous duplicate deliveries, lost broker acknowledgements, stale workers
and call-budget accounting. The batch suite replaces the model and broker with local fixtures.
The PostgreSQL concurrency test is skipped on SQLite because it depends on row locking.

With a migrated test database and the local tool image, enable
`TRIGUARD_TEST_DATABASE_URL` and `TRIGUARD_TEST_DOCKER=1` to run
`pytest tests/integration/test_retrieval.py`. The scope test records executor
and reporter requests at the provider boundary. It indexes a competing case and
an older revision, then checks that their unique text and the current case's
unselected lines are absent from every request. No cloud call is made.

With `TRIGUARD_TEST_DOCKER=1`, `test_database_backup.py` runs the maintenance CLI
against a disposable PostgreSQL 17 container. It requires the local
`pgvector/pgvector:pg17` and tool images. The restored batch and scoped vector
search are checked against the source. The model responses are deterministic.

## Related modules

- [`database/`](../../database/README.md)
- [`backend/app/services/`](../../backend/app/services/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
