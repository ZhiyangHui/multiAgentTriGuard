# Continuous integration

`.github/workflows/`

Review workflow definitions, job permissions and time limits here.

## Responsibilities and boundaries

Untrusted changes must not receive credentials. Paid experiments and deployment require separate authorization.

On every push and pull request, the Python job runs
`python -m ruff check backend workers tests database`. It applies the Alembic
migrations to a fresh PostgreSQL 17 service with pgvector and builds
`triguard-tools:local` from the checked-out Dockerfile.

The job sets `TRIGUARD_TEST_DATABASE_URL` and `TRIGUARD_TEST_DOCKER=1` for
pytest so the database and container tests run alongside the unit tests. It
checks the JUnit report for skipped cases and fails the job if it finds any.
New tests are included automatically.

The frontend job selects Node.js 24, then reads the pnpm version from
`frontend/package.json`.

## Related modules

- [`scripts/quality/`](../../scripts/quality/README.md)
- [`tests/`](../../tests/README.md)
- [`docs/development/`](../../docs/development/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
