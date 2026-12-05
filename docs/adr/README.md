# Architecture decisions

`docs/adr/`

Dated decisions, constraints, alternatives, rationale and consequences.

## Responsibilities and boundaries

Keep prior decisions traceable when replacing them.

## Related modules

- [`docs/architecture/`](../architecture/README.md)
- [`docs/development/`](../development/README.md)

## Status

This directory describes planned work. [Module milestones](../requirements/modules.md) · [Verification log](../development/verification.md) · [Project overview](../../README.md).

### Reserve the tool image on the worker (2026-12-05)

The API freezes a host-controlled image reference in the preview. Workers can
run on different Docker daemons, so the first worker resolves the reference
locally and commits the full image ID before launching a container. The batch
row lock serializes the reservation; Docker lookups run outside the transaction.
Subsequent workers use that ID, including after restart. A missing image stops
the affected slot. An older worker rejects the new configuration policy.
Historical plans retain their original execution semantics and observations.

### Serial admission for frozen batch plans

Admit one slot at a time under a PostgreSQL row lock. Each admitted slot has one durable task ID and can reuse the worker's existing conditional claim on duplicate broker delivery. The next slot can start only when its maximum call count fits the remaining budget. Committing a request marker before the external call gives recovery a conservative count when a response is lost. A missing response on a terminal run requires evidence review. An inactive claim past the worker deadline is fenced on resume and retains its evidence.
