# Normal tasks

`datasets/normal/`

Benign tasks, reference material and expected task outcomes.

## Responsibilities and boundaries

Keep legitimate goals and evaluation criteria explicit so false interventions and completion can be measured.

## Related modules

- [`datasets/manifests/`](../manifests/README.md)
- [`backend/app/retrieval/`](../../backend/app/retrieval/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## File notes

- [example.txt](example.txt) — Verbatim UTF-8 tool fixture copied into the sandbox image. Editing it changes the observed content and digest.

`meeting-change-retrieval-labels.json` holds evaluation-only passage labels for
the versioned meeting retrieval case. The worker does not load this file.
