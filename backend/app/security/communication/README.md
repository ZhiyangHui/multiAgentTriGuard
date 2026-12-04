# Communication checks (L1)

`backend/app/security/communication/`

Detector interfaces, rules, model adapters, aggregated decisions and source lineage.

## Responsibilities and boundaries

Checking a message grants no tool permissions. Keep lineage through rewrites and record detector failures.

The local classifier rejects non-finite scores from any token window. The live
guard records inference failure and blocks the input. The standalone labeled
evaluation counts that sample as unscored for the classifier.

## Related modules

- [`backend/app/agents/context/`](../../agents/context/README.md)
- [`prompts/detectors/`](../../../../prompts/detectors/README.md)
- [`datasets/attacks/`](../../../../datasets/attacks/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
