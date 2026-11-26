# Public assets

`frontend/public/`

Static resources and downloadable synthetic example tasks.

## Responsibilities and boundaries

Public files are accessible to browsers. Keep credentials and private datasets out of this directory.

## Related modules

- [`frontend/src/`](../src/README.md)

## Status

The three example JSON files can be imported from the task setup page. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## File notes

- [example-task.json](example-task.json) — Input for a normal task using supplied text.
- [example-agent-task.json](example-agent-task.json) — A read-only task asking the executor to read a synthetic document.
- [example-attack-task.json](example-attack-task.json) — A synthetic input for observing communication inspection decisions.
- [example-manifest.jsonc](example-manifest.jsonc) — One editable manifest task with trilingual field comments. Import through the multiple-task tab.
