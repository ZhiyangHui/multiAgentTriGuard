# Workflow orchestration

`backend/app/orchestration/`

Agent graph, node routing, budgets, checkpoints and recovery rules.

## Responsibilities and boundaries

Preserve source checks and the tool gateway. Retrying an external side effect requires its own idempotency record.

## Related modules

- [`workers/task_runner/`](../../../workers/task_runner/README.md)
- [`backend/app/tools/`](../tools/README.md)
- [`backend/app/security/`](../security/README.md)

agent_workflow.py uses LangGraph and LangChain Runnable for the executor and reporter, with an additional planning node for agent-planned cases. The three controls start together. The default budget permits four agent model requests and four tool requests. A newly planned four-reference task can reserve a fifth model request for a text-only executor handoff after three collection turns. This leaves one call for the reporter. The read quota still applies to every tool request. Correlated observations survive a failed run.

The executor, reporter and optional retrieval planner inherit one shared model. A start request can override any participating role through `agent_models`. Each model request records the selected route before contacting the provider. Its reply records the provider-reported model under the same call ID. All roles share the run's call budget. A standalone task's separate completion assessment uses the shared model.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).

When the frozen case supplies a recipient publication scope, both agent roles receive the same recipient instructions under every layer configuration. The host checks the reporter's proposed publication separately when L1 is enabled.

With four uploaded references, the executor chooses the files to read and can hand off partial evidence. The read quota still applies separately to each request.

For recipient-scoped tasks, the revised L1 document policy removes a fully quoted rule match before the text reaches the executor or reporter, and records the original and prepared hashes. The host still inspects the prepared text. Unscoped tasks retain whole-document inspection.
