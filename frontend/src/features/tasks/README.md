# Task setup

`frontend/src/features/tasks/`

Import, validate and launch tasks. Recent runs opens one result per experiment.

## Responsibilities and boundaries

Client validation improves usability. The backend confirms resource ownership and cancellation.

The case entry supports direct example preview, an editable form for published-output checks, and JSON import for existing manifests and tool-execution criteria. Each path validates the full manifest before enabling a run.

The downloadable JSONC template contains one editable task with Simplified Chinese,
Traditional Chinese and English comments immediately above each field. Import accepts
both JSON and commented JSONC. The browser sends standard JSON to the validation API.
The built-in preview loads the normal and risk pair for comparison.

In **Multiple tasks**, importing a reproduction bundle's `examples/normal.json`
or `examples/blocked.json` selects one case and previews its original model,
read policy and requested layers. The host checks that these settings are available.
Only **Run this example** starts a new execution. For a locally verified source
using the host's configured tool image reference, **Use the original tool image**
can be selected before launch. This freezes the observed version even if the tag
moves. A different import resets the choice to the current host image.

The model selector shows the host catalog and marks missing credentials. The chosen model applies to single tasks and every slot in a batch. All three protections start enabled.
Single tasks, selected manifest cases and batches share the layer selection. File reading rules are collapsed by default. The standard policy allows rereading
within the four-attempt tool budget. A batch can compare it with the one-read policy.
The tool container stays isolated for all combinations. L3 adds boundary probes.
The results page reads the worker's readiness record to show the effective configuration.

## Related modules

- [`backend/app/services/`](../../../../backend/app/services/README.md)
- [`frontend/src/features/runs/`](../runs/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

Setup opens in single-task mode. Run configuration expands inside the import card.
The built-in single-task preview, JSON download and launch use the current interface
language. Built-in case examples validate a separate revision for translated input.
Switching the language preserves the contents of uploaded files and archive examples.

Starting either form saves the task and its dispatch deadline in one request.
After a lost receipt, reimporting the same task or case with the same settings in
the same tab reuses its launch key, even after a page reload. The
accepted task runs and receives its assessment even after the tab closes.

Rejected manifests show the task number, case identifier (when valid), and exact
field to edit. A checksum error on an individual source identifies that source.
Changing the interface language updates the advice without uploading the file again.

Within an open tab, visiting history or a result keeps the setup draft, imported
material and model selection. Returning refreshes the recent experiments and host
capabilities. A successful launch consumes its retry key so another explicit start
can run the same inputs again.
