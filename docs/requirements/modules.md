# Functional modules and milestones

Based on the initial proposal, agreed stack and development scope as of 2026-10-10.
Milestones distinguish research goals, implementation and acceptance evidence.

| Module | Responsibility | Acceptance criteria | Stage |
|---|---|---|---|
| Tasks and runs | Requests, state, events and results | Validated inputs, workspace scope, legal transitions and cancellation | M1 |
| Frontend | Create, browse and monitor tasks | Vue, Pinia, Router, Element Plus and visible errors | M1 |
| Infrastructure | PostgreSQL, migrations and Redis | Persistent data, migrations and recoverable dispatch | M1 |
| Agents | Retrieval, planning and execution | LangGraph, LangChain and a cloud API | M1 baseline / M2 full |
| RAG | Parse, chunk, embed and retrieve with pgvector | Provenance, access filtering, versioned indexing and recall evaluation | M2 |
| L1 | Inspect documents and messages | Provenance, rules, PyTorch/Transformers detection and fail-closed errors | M1 baseline / M2 full |
| L2 | Authorize a host principal, tool and resource | Least privilege, scoped resources and request-bound approval | M1 read-only / M3 full |
| L3 | Execute approved operations in isolation | Filesystem, network and resource constraints with no host fallback | M1 adapter / M3 verification |
| Approvals and side effects | Review writes and simulated sends | Immutable requests, expiry and idempotent execution | M3 |
| Evaluation | Datasets and control settings to reports | Benign and risk cases, ablations and separate observed violations | M4 |
| Model experiments | Train, validate and version models | PyTorch and Transformers training and inference with separate data splits | M2–M4 |
| Delivery | Observability, tests and deployment | Diagnosable failures, CI and backup/restore procedures | All stages |

## Original M1 deliverables

- Task API, database task/event models, PostgreSQL migration and recoverable manual redispatch.
- Celery worker and deterministic LangGraph/LangChain demo.
- L1 rules and a local Transformers adapter requiring trained weights and an explicit label.
- Read-only L2 policy, Docker adapter and minimal tool image.
- Vue task workspace with SSE progress and reconnect.
- Explicit failure when the required model is unavailable in cloud mode.

The original M1 excluded real model calls, retrieval, trained detectors, writes, sends, manual approvals,
full coordinated evaluation, checkpoint recovery, multi-user login and complete batch execution.

## Design constraints

1. The host owns identity. Document, model and tool text cannot override it.
2. Retrieval results, summaries and tool output retain attribution. L1 decisions confer no tool permission.
3. Real tool operations require L2 and L3. Ablations retain independent outer isolation.
4. Distinguish observed violations from attempts. Keep demonstration results separate from research rates.
5. Paid calls and model downloads require deliberately selected providers, models and datasets.

## Implementation update (2026-10-12)

The two-agent cloud workflow now supports DeepSeek native tool calls, concurrent three-layer protection and live evidence. See development/agent-demo.md. Full RAG, broader multi-role workflows and research batch execution remain planned.

## Batch execution update

Frozen comparison plans now run serially with a per-plan call budget. The saved plan page shows attempts and evidence for admitted slots, including outcomes that need review. Recovery resumes an unclaimed slot under its original task ID. See the verification log for the three-completion restart exercise.
