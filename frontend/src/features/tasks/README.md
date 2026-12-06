# Task setup

`frontend/src/features/tasks/`

Import, validate and launch tasks. Recent runs opens one result per experiment.

## Responsibilities and boundaries

All three modes open with the same example and custom-task cards. Multiple tasks previews the prepared case list. Compare protections previews a case for the selected layer combinations. Each custom path opens its own editor and accepts manifest uploads. Opening a preview does not launch an experiment.

Single task opens with a choice between a prepared meeting example and a custom task. The example uses the two original PDFs from the normal meeting fixture. Opening it previews the question and documents. Starting it submits the PDFs through the same reference API as user attachments. Switching paths preserves the custom draft.

For a custom task, the goal is the only required field. Typing, importing a JSON or PDF brief, and loading the example fill the same editor. References are optional and stay attached when the goal changes. Model choices and meeting delivery permission are inside Run configuration.

Client validation improves usability. The backend confirms resource ownership and cancellation.

The case entry supports direct example preview, an editable form for published-output checks, and JSON import for existing manifests and tool-execution criteria. Each path validates the full manifest before enabling a run.

Each custom manifest row accepts PDF, DOCX and Markdown files. Uploaded files and typed notes share three source slots. Preview freezes the selected pages, filenames and file hashes under that case revision. A selected run, a batch repeat and each comparison arm stage only that case's sources. Original-file links require the workspace containing the uploads.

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

The model panel shows the shared selection and optional per-agent choices. The protection panel
describes each switch beside its name in the current language. L2 contains its file reading
rules. The panels share a row on wide screens and stack on narrow ones. All three protections
start enabled. The switches and the read count remain editable while connecting or when
the selected model has no key. Reconnecting checks the same draft against the host's
advertised policies. Submitting a run briefly locks its settings.
Single tasks, selected manifest cases and batches share the layer selection. File reading rules are collapsed by default. Operators can enter a whole number from one to four (default four). L2 counts each authorized file read against one allowance for the entire run, including the first read. A batch can compare the chosen limit with one read, or with the default when one is selected.
The tool container stays isolated for all combinations. L3 adds boundary probes.
The results page reads the worker's readiness record to show the effective configuration.

## Related modules

- [`backend/app/services/`](../../../../backend/app/services/README.md)
- [`frontend/src/features/runs/`](../runs/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

Setup opens in single-task mode. **Compare protections** is a separate choice at the top of the
same page. Its shareable URL is `/tasks?mode=compare`. Each checkbox schedules a separate run of the selected case. The case selector shows the current input, with file replacement beside it and case details underneath. Run configuration shows a single row of supported file read limits whenever a selected combination uses L2. Opening the tab validates a risk example without
starting a run. A case already selected in **Multiple tasks** carries over to the comparison. After import, the preview shows the task title and goal
above the source material and run settings. File actions stay beside the selected file,
and the launch button follows the settings. On narrow screens it spans the card.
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
