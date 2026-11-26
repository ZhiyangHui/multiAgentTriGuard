# Experiment scripts

`scripts/experiments/`

Manifest validation, execution entry points, aggregation and report export.

## Responsibilities and boundaries

Use the shared evaluator, retain unknowns and failures, and preserve existing results.

## Related modules

- [`configs/experiments/`](../../configs/experiments/README.md)
- [`tests/evaluation/`](../../tests/evaluation/README.md)
- [`docs/evaluation/`](../../docs/evaluation/README.md)

## Status

summarize.py reads judged runs from JSON and writes the per-configuration offline report. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## Offline evaluation implemented

Run `python -m scripts.experiments.summarize input.json output.json` with a JSON list of JudgedRun records. Output files must not already exist. This computes explicit outcome judgments; it does not launch experiments or infer safety from task status.

The same command accepts a batch-report/v1 JSON download. It recomputes metrics
from the archived run judgments. The snapshot includes the frozen plan, effective
configurations, selected review versions and an exclusion reason for each omitted
slot. A subsequent review on the server does not affect the downloaded file.

For paired layer experiments, the same command accepts a batch-report/v2 download.
It reconstructs rates from the archived judgments and B-minus-A differences from
slot measurements, keyed by case ID, case version and repetition. Execution and
queue times are milliseconds. Model calls include started requests. Tokens are
unknown if any request lacks complete usage. Monetary cost is unavailable without
a frozen tariff. Missing, failed or configuration-mismatched pairs retain a reason.
