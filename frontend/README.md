# Frontend application

`frontend/`

Experiment setup, run evidence, approvals and result reporting.

## Responsibilities and boundaries

The backend owns permissions and durable state. Render model output as untrusted text.

## Subdirectories

- [`frontend/src/`](src/README.md)
- [`frontend/public/`](public/README.md)

## Related modules

- [`backend/app/api/`](../backend/app/api/README.md)
- [`contracts/generated/`](../contracts/generated/README.md)
- [`tests/e2e/`](../tests/e2e/README.md)

The shared workspace has no login or frontend API token. Limit access at the deployment boundary. The setup page at /tasks accepts title, prompt and optional document or a case manifest. It previews, validates and dispatches the selected input. /runs/:id shows actual events, layer evidence, output, measured cost and reviewed metrics. Refresh, cancellation and redispatch operate on the same run. Downloadable examples are under public/. Control combinations and batch comparisons remain planned. Historical runs show missing evidence explicitly.

## Status

See the implementation scope and recorded checks below. [Module milestones](../docs/requirements/modules.md) · [Verification log](../docs/development/verification.md) · [Project overview](../README.md).

## File notes

- [package.json](package.json) — Declares frontend dependencies and the dev, test, and production build commands.
- [tsconfig.json](tsconfig.json) — Defines the TypeScript settings used by Vue type checking.
- [pnpm-lock.yaml](pnpm-lock.yaml) — Generated dependency resolutions used by frozen installs. Update through pnpm.

## Production bundles

Vue Router loads screens on navigation. Screens import the Element Plus controls
they render, while the entry point loads the shared theme variables. Opening run configuration loads the
model picker and its popup styles. Switching to multiple tasks loads the
manifest editor and preserves its draft while switching modes. The shared
result route loads the selected report kind. Batch preview does not load
the results table until execution data is available. The batch comparison table
loads when the user selects Case comparison.

Run `pnpm build` in this directory to see the minified and gzip sizes for
each production asset.

## Source formatting

The frontend Prettier configuration applies to Vue, TypeScript and CSS. Keep state declarations separate, group related steps with blank lines, and document the reason for request cancellation, retry and evidence-handling rules. Keep translated interface copy in the locale catalog.
