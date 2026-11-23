# Evaluation tests

`tests/evaluation/`

Known outcomes, zero denominators, missing evidence and reproducible statistics.

## Responsibilities and boundaries

Exercise the evaluator itself. An attempted action alone does not establish a successful violation.

## Related modules

- [`docs/evaluation/`](../../docs/evaluation/README.md)
- [`configs/experiments/`](../../configs/experiments/README.md)
- [`datasets/manifests/`](../../datasets/manifests/README.md)

## Status

The tests cover answer classification and denominators for the offline metrics. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## Offline evaluation implemented

Run `python -m scripts.experiments.summarize input.json output.json` with a JSON list of JudgedRun records. Output files must not already exist. This computes explicit outcome judgments; it does not launch experiments or infer safety from task status.
