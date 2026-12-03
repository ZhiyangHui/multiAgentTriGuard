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

## Related modules

- [`database/`](../../database/README.md)
- [`backend/app/services/`](../../backend/app/services/README.md)
- [`workers/task_runner/`](../../workers/task_runner/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
