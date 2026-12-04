# Continuous integration

`.github/workflows/`

Review workflow definitions, job permissions and time limits here.

## Responsibilities and boundaries

Untrusted changes must not receive credentials. Paid experiments and deployment require separate authorization.

The Python job runs `python -m ruff check backend workers tests database` before
`python -m pytest`. Run the same full-directory check locally to catch import
ordering issues in files outside the current change. The frontend job selects
Node.js 24, then reads the pnpm version from `frontend/package.json`.

## Related modules

- [`scripts/quality/`](../../scripts/quality/README.md)
- [`tests/`](../../tests/README.md)
- [`docs/development/`](../../docs/development/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
