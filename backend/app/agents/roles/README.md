# Agent roles

`backend/app/agents/roles/`

Role prompts, input/output conventions and model calls.

## Responsibilities and boundaries

The host assigns roles. Orchestration owns budgets, routing and termination.

For recipient-facing replies, both roles are instructed to keep unrelated records out of the reply, including its source notes. This prompt applies to every protection configuration. It is not a host-enforced disclosure check.

## Related modules

- [`backend/app/agents/context/`](../context/README.md)
- [`backend/app/agents/registry/`](../registry/README.md)

research.py defines the planner, executor and reporter prompts and the read-only tool contract. The host fixes the roles and keeps container management outside the model contexts.

## Status

research.py contains the role definitions for the research workflow. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
