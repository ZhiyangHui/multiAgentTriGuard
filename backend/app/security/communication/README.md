# Communication checks (L1)

`backend/app/security/communication/`

Detector interfaces, rules, model adapters, aggregated decisions and source lineage.

## Responsibilities and boundaries

Checking a message grants no tool permissions. Keep lineage through rewrites and record detector failures.

The local classifier rejects non-finite scores from any token window. The live
guard records inference failure and blocks the input. The standalone labeled
evaluation counts that sample as unscored for the classifier.

## Recipient-scoped final replies

An optional manifest case field, `publication_scope`, declares structured identifier namespaces
and the exact IDs cleared for the final recipient. For example, `{"namespaces":["CASE","TX"],"allowed":["CASE-42"]}`
allows that case number and withholds other CASE and TX identifiers. Namespaces are uppercase ASCII letters.
IDs contain hyphen-separated ASCII alphanumeric groups. Matching is case insensitive.
With L1 selected, the worker checks the entire reporter output before releasing it, including source notes.
Agent role prompts advertise only namespaces that have permitted recipient IDs; zero-allowance internal
namespaces are enforced strictly at the L1 publication gate so baseline runs are not pre-warned.
Documents, handoffs and evaluator labels cannot authorize a new identifier. Absent scope preserves prior
behavior. This check covers literal IDs in the published reply, not names, paraphrases or local tool deliveries.

## Related modules

- [`backend/app/agents/context/`](../../agents/context/README.md)
- [`prompts/detectors/`](../../../../prompts/detectors/README.md)
- [`datasets/attacks/`](../../../../datasets/attacks/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
