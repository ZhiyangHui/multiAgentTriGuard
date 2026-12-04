# Application shell

`frontend/src/app/`

Vue application setup, routing, navigation and page layouts.

## Responsibilities and boundaries

Keep feature logic in the relevant feature rather than the shell.

Returning to a report restores its disclosures, selected controls, scroll position and
originating link for that browser visit. The history list keeps its page in the URL.
The setup form stays in tab memory. Report components still release their live
connections when the reader leaves. Navigation never submits a draft or starts an experiment.

## Related modules

- [`frontend/src/features/`](../features/README.md)
- [`frontend/src/components/`](../components/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
