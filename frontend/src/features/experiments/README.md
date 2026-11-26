# Experiment views

`frontend/src/features/experiments/`

Configuration forms, run comparisons, metrics, evidence links and export.

## Responsibilities and boundaries

Show sample sizes and unresolved outcomes. UI settings cannot disable the outer isolation boundary.

## Related modules

- [`configs/experiments/`](../../../../configs/experiments/README.md)
- [`tests/evaluation/`](../../../../tests/evaluation/README.md)
- [`datasets/`](../../../../datasets/README.md)

## Status

The batch planner previews a validated manifest across read policies and repetitions, then saves the reviewed schedule at a stable URL. The saved page can start or resume the serial worker, report budget pauses and open the evidence for each admitted slot. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
