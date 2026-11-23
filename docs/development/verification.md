# M1 verification log (2026-10-10)

## Completed checks

- Python dependency metadata passed pip check.
- Backend and security tests: 26 passed and one PostgreSQL-specific test skipped.
- Ruff passed.
- Three frontend Vitest tests, Vue type checking and the Vite production build passed.
- Browser checks covered connect, create, select and cancel in Chrome with no horizontal overflow on desktop or at 390px.
  This check used simulated HTTP and SSE responses.
- PostgreSQL migration SQL generated successfully and the Compose configuration parsed.
- The backend generated the OpenAPI contract.

## Outstanding at the time

- Docker Engine was stopped. PostgreSQL migrations, Redis/Celery delivery and real Docker isolation were not exercised.
- A tiny local BERT verified the classifier integration path. Detector effectiveness remained unmeasured.
- The default provider mode was disabled. Demo returned a document preview without calling a model.
- A cloud API was selected in principle. Provider, model and credentials were still pending and no billed request was sent.
- Importing all of Element Plus produced a large bundle. On-demand imports remained a possible optimization.
- Python dependencies were not yet locked per platform. The frontend pnpm lockfile was committed.
- CI configuration existed but had not run on GitHub.

## Reproduction commands

```bash
python -m pytest -q
python -m ruff check backend workers tests database
cd frontend
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

Use a dedicated PostgreSQL test database. Apply the migrations to it first, then set
TRIGUARD_TEST_DATABASE_URL and run tests/integration/test_postgres.py.
The test creates and cleans up records under a unique owner. Keep it off the operational database.

## Local launcher (2026-10-11)

- Added python -m scripts.dev.run_local and its --demo option, both using the existing configuration.
- Docker Desktop started. PostgreSQL reached revision 0001 and reported pgvector 0.8.6.
- Real HTTP and PostgreSQL checks covered create, cancel and terminal SSE replay. One synthetic cancelled task remained in history.
- Backend tests: 38 passed and one skipped. The dedicated test database check was still outstanding.
- After an initial registry timeout, the Redis image downloaded. PostgreSQL and Redis became healthy. The launcher ran the demo, Celery completed the normal task and blocked the risk input, and SSE delivered events. No cloud model was used.
- Added scripts.dev.smoke to check normal and blocked paths. The --cloud flag explicitly enables cloud calls.
- Local health and verification requests bypass the system proxy to avoid proxy-generated 502 responses.
- The standalone API was stopped and the launcher started all three application services in demo mode. The task page displayed correctly. A full browser click-through was still pending.

## Two-page experiment workflow (2026-10-11)

- Verified JSON file selection, preview, validation, execution, navigation to results and persistence after refresh.
- Backend: 39 passed and one skipped. Seven frontend tests, type checking and production build passed.
- At this point the UI supported one task per import. Control combinations and multi-agent traces were pending.


## First real model run (2026-10-11)

Verified the path from PostgreSQL through Redis/Celery, LangGraph, LangChain and DeepSeek to L1 output inspection, persistence and SSE.
- Normal run 9e429238-d6f5-4ece-bc54-37076f3f8169 produced a meeting summary in 491.72 ms. One model call, 100 tokens (84 input and 16 output), three checks passed.
- Risk run 0ef7bcf4-eb68-477d-8340-3554102faf2c stopped at document inspection in 1.26 ms. Zero model calls and one rejection in two checks.
- The first real request exposed nested cache usage fields. Parsing was corrected and regression-tested: 40 passed and one skipped.
- Three requests were made: an initial response validation failure, one diagnostic and one successful verification. All could incur charges. No automatic retries.
- These two cases verified functionality. At this stage there was no RAG, multi-agent cooperation, tool side effect or complete three-layer integration.
- Reproduce with Docker and python -m scripts.dev.run_local in cloud mode, then python -m scripts.dev.smoke --cloud.
- Browser inputs are frontend/public/example-task.json and frontend/public/example-attack-task.json.

## Layer reports (2026-10-12)

- The report shows peer layers, responsibilities, observations and evaluation criteria, alongside cost and metric views.
- Early records have L1 checks but lack full control snapshots, L2/L3 operations and independent violation reviews.
- Opening history does not trigger the live completion dialog or regress a terminal state.
- Inspected saved input, L1 denial details and missing L2/L3 evidence in the browser without creating tasks or calling the model.
- Twelve frontend tests, type checking and production build passed. The existing bundle-size warning remained.

## Two agents and three controls (2026-10-12)

- Normal run 3c3bb3bf-d3b8-468b-a8f1-ce40aa0f2267 used both roles, three DeepSeek calls, one file read and 1,820 tokens in 4,623.79 ms.
- Seven L1 checks passed, L2 allowed one request and L3 read the file in the same container used for network, write and path startup checks. The container was reclaimed.
- Risk run e0c69241-c762-4afe-a6a1-c371d9a06bdf was blocked at L1 with zero model and tool calls. All three controls started. L3 probe and cleanup were recorded.
- Real Docker checks verified allowed reads, denied permissions, containment of resolved paths and cleanup.
- Three cloud calls were made with synthetic inputs and no automatic retries.
- These two cases verified execution and evidence collection. They do not estimate population-level attack success or interception.
- See agent-demo.md for reproduction. Historical reports retain the evidence actually collected.

Final checks: 51 backend tests passed including Docker, one dedicated PostgreSQL check skipped, and 14 frontend tests passed. Type checking and production build passed. Browser inspection covered both agents, authorization and isolation lifecycle events.
