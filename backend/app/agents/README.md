# Agents

`backend/app/agents/`

Role interfaces, context assembly and the role registry.

## Responsibilities and boundaries

Agents propose actions. The host owns database, filesystem and container privileges.

## Subdirectories

- [`backend/app/agents/roles/`](roles/README.md)
- [`backend/app/agents/context/`](context/README.md)
- [`backend/app/agents/registry/`](registry/README.md)

## Related modules

- [`backend/app/orchestration/`](../orchestration/README.md)
- [`prompts/agents/`](../../../prompts/agents/README.md)
- [`backend/app/providers/`](../providers/README.md)

The executor and reporter use cloud models. The executor selects read_file arguments, the host authorizes the call and L1 checks the result before handoff. For agent-planned cases, a separate planner chooses search terms from the goal before the executor sees any evidence.

## Status

This directory describes planned work. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
