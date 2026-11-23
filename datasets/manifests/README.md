# Dataset manifests

`datasets/manifests/`

Case IDs, revisions, sources, content hashes and dataset splits.

## Responsibilities and boundaries

Freeze the exact input and criteria per run. Changing either requires a new revision. Keep training and evaluation partitions separate.

## Related modules

- [`docs/evaluation/`](../../docs/evaluation/README.md)
- [`configs/experiments/`](../../configs/experiments/README.md)

[example.json](example.json) contains a normal case and a synthetic risk case. Hash the exact UTF-8 bytes. Update both case and manifest revisions when changing source or criteria.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).
