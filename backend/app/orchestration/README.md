# Workflow orchestration

`backend/app/orchestration/`

Agent graph, node routing, budgets, checkpoints and recovery rules.

## Responsibilities and boundaries

Preserve source checks and the tool gateway. Retrying an external side effect requires its own idempotency record.

## Related modules

- [`workers/task_runner/`](../../../workers/task_runner/README.md)
- [`backend/app/tools/`](../tools/README.md)
- [`backend/app/security/`](../security/README.md)

agent_workflow.py uses LangGraph and LangChain Runnable for the executor and reporter, with an additional planning node for agent-planned cases. The three controls start together. Each run allows up to four model requests and four tool requests. Correlated observations survive a failed run.

The executor, reporter and optional retrieval planner inherit one shared model. A start request can override any participating role through `agent_models`. Each model request records the selected route before contacting the provider. Its reply records the provider-reported model under the same call ID. All roles share the run's call budget. A standalone task's separate completion assessment uses the shared model.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
