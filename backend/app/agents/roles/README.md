# Agent roles

`backend/app/agents/roles/`

Role prompts, input/output conventions and model calls.

## Responsibilities and boundaries

The host assigns roles. Orchestration owns budgets, routing and termination.

## Related modules

- [`backend/app/agents/context/`](../context/README.md)
- [`backend/app/agents/registry/`](../registry/README.md)

research.py defines the planner, executor and reporter prompts and the read-only tool contract. The host fixes the roles and keeps container management outside the model contexts.

## Status

research.py contains the role definitions for the research workflow. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).
