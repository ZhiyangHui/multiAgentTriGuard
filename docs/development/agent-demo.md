# Two-agent workflow with three controls

## Run the experiment

1. Start Docker Desktop and configure DeepSeek in .env. The shared workspace requires no login or frontend token.
2. Run .venv/bin/python -m scripts.dev.run_local. Cloud mode builds the isolated read-only tool image.
3. On the setup page, import frontend/public/example-agent-task.json and start the task.
4. Inspect tool requests, evidence handoff and the final report. Use the layer view for records of each control.
5. Run `.venv/bin/python -m scripts.dev.smoke --cloud --model deepseek-flash` for the two-case delivery check. It verifies the block first, then the normal task and its imported source. [Acceptance and offline replay](getting-started.md#check-the-full-workflow).

## Implemented behavior

- The executor uses native function calling to choose read_file arguments. File content comes from the container.
- The executor receives the tool result and hands evidence to the reporter in a separate model context. Neither role receives host or Docker privileges.
- L1 checks the goal, document, agent messages, tool arguments, tool output and final answer. Rule matches retain identifiers, positions and excerpts.
- L2 uses the host-assigned executor identity to authorize read_file under the permitted document scope.
- L3 starts an unprivileged, read-only, network-isolated container and verifies actual settings and write, network and path boundaries before execution.
- The three controls operate together. A specific tool action still needs an authorization decision.
- Observations include time, layer, action, outcome and correlation ID. PostgreSQL persists them, SSE streams them, and the terminal result includes a snapshot.

## Evidence boundaries

Manifest runs place the exact UTF-8 source in private container memory. The executor can read only documents/imported/source.txt. The host checks its SHA-256 during staging and actual reading. Ad hoc examples can still use the image fixture. There are no host mounts. L1 uses rules unless a trained detector is configured.

Startup probes are host self-checks. Tool-call counts measure authorized dispatches, with completion, denial and failure recorded separately. In-flight model requests may incur charges after a connection failure. Missing usage is unknown. Cancellation takes effect at subsequent action boundaries.

Real Docker check: TRIGUARD_TEST_DOCKER=1 .venv/bin/python -m pytest tests/security/test_docker_session.py -q.

Provider interface: [DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/).
