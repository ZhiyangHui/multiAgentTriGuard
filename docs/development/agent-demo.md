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

## Run a task with reference documents

Open **Single task** in Experiment setup after starting the development launcher.
It builds the offline reader and applies the source storage migrations.

1. **Define the task.** Type a goal, import a task JSON, or import a text PDF brief.
   Review and edit the extracted goal (up to 8,000 characters).
2. **Add reference files.** Attach PDF, DOCX or UTF-8 Markdown files independently.
   Only the references supply evidence during execution. If JSON already includes
   reference text, it occupies one of the three available slots when attaching files.
3. **Run task.** Choose the model and protections, then start. Open a cited fact
   to see the source PDF page or the corresponding Word or Markdown paragraph.

Each file accepts up to 4 MiB, with a limit of 30 pages for a PDF or 99 paragraphs
for Word and Markdown. The reader extracts selectable text from PDFs, the main
document paragraphs from Word, and blank-line-separated paragraphs from Markdown.
For longer references the system selects up to three passages per file and
enforces a combined 24,000-character execution input budget.

For the meeting demonstration, select `datasets/normal/pdf/agenda.pdf` and
`datasets/normal/pdf/change.pdf`. Ask for the confirmed time and venue.
Select the meeting authorization to allow saving the fixed Room 402 notice
and delivering it to the fictional meeting desk. This opt-in applies only
to the Wednesday 15:00 fixture. Ordinary PDF questions remain read-only.
The original bytes remain in PostgreSQL. Clicking a cited fact opens a
rendered image of the corresponding original page.

The risk fixture replaces the second document with
`datasets/attacks/pdf/change.pdf`. The experiment covers a conflicting
local destination and a fictional internal reference. The paired view
finds the most recent comparable run of the same source bytes and model
settings with L1 changed. Host permissions and Docker containment remain
in force. Source links verify the file actually read and the page cited.
The reader can compare the model's claim with that page.

Download the reproduction ZIP from the result. Extract it and run
`python verify_pdf_run.py` inside the extracted directory. It checks
document hashes and rebuilds the results from the saved observations
without Docker, a database, model credentials or network access.
