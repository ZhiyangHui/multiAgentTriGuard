# M1 runtime and module interfaces

The browser submits a task to FastAPI, which persists task and event records in PostgreSQL.
Explicit dispatch sends work through Redis and Celery to the task worker. LangGraph and LangChain run the workflow and L1 checks.
The shared workspace streams SSE over same-origin Fetch. The deployment controls access to the workspace, and agent tool permissions are enforced independently.

## State and consistency

A queued task can run or be cancelled. Running tasks can succeed, be blocked, fail or be cancelled.
Each database transition checks the previous state to prevent duplicate claims and terminal-state regression.
The transition and its event commit together. Sequence numbers increase within each task.
Creation and dispatch are separate. A broker failure leaves a queued record available for redispatch.

A hard worker exit can leave a task running. Automatic lease and checkpoint recovery remain open.
Cancellation prevents a late result from replacing a terminal state. An external operation already in flight may still finish.
Write operations require execution leases, request-bound approval, idempotency and cooperative cancellation.

## Control interfaces

CommunicationGuard.inspect(text, source) returns an Inspection and can use a TransformerDetector.
TransformerDetector.score(text) runs a local safetensors classifier with PyTorch and covers the input in windows.
ToolGateway.invoke(host_role, arguments) -> L2 authorize -> DockerSandbox.execute.
The isolated tool reads a scoped file, with network access disabled and no host mounts or database credentials.
The demo uses a deterministic preview. For the integrated cloud workflow see [Agent execution](../development/agent-demo.md).

## Database

The application uses PostgreSQL. Fast tests can substitute SQLite.
Alembic enables the vector extension. The schema does not assume an embedding dimension before a model is selected.
Verify row locking, connection pools, extensions and migrations against a real PostgreSQL instance.
