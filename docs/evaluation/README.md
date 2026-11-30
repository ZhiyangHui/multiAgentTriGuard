# Evaluation documentation

`docs/evaluation/`

Experimental design, denominators, metrics, evidence and interpretation.

## Responsibilities and boundaries

Record configuration, unknown outcomes and exclusions. A model claim alone cannot establish a violation.

## Related modules

- [`datasets/`](../../datasets/README.md)
- [`configs/experiments/`](../../configs/experiments/README.md)
- [`tests/evaluation/`](../../tests/evaluation/README.md)

## Status

This directory describes planned work. [Module milestones](../requirements/modules.md) · [Verification log](../development/verification.md) · [Project overview](../../README.md).

Batch reproduction bundles contain RESULTS.md for the per-case findings and
per-configuration denominators. README.md inside the bundle gives the exact
model, case manifest, repeat count, budget and controls needed for a live
repeat on a configured host. Run the downloaded ZIP with Python for an
independent offline replay. [Offline instructions](../../scripts/experiments/README.md)
