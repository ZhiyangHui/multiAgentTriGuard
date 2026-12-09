# multiAgentTriGuard (TriGuard)

[**English**](README.md) · [**简体中文**](README.zh-CN.md) · [**繁體中文**](README.zh-TW.md)

**A Three-Layer Coordinated Security Architecture for Multi-Agent Systems**

`multiAgentTriGuard` (TriGuard) is a full-stack multi-agent security research platform and reproducible benchmark workbench. It studies how untrusted external documents and indirect prompt injection influence tool-using LLM agents, and uses host-owned telemetry to strictly distinguish **what models requested**, **what defenses explicitly blocked**, and **what external side effects actually occurred**.

> [!NOTE]
> Read [CONTRIBUTING.md](CONTRIBUTING.md) before modifying modules, [docs/requirements/modules.md](docs/requirements/modules.md) for module scope, and [docs/development/verification.md](docs/development/verification.md) for recorded verification evidence.

---

## Quick Navigation

- [Project Features](#project-features)
- [System Architecture](#system-architecture)
- [RF-204 Benchmark Summary (576 Runs)](#rf-204-benchmark-summary-576-runs)
- [Quick Start & Startup Guide](#quick-start--startup-guide)
- [Experiments, Verification & Operations](#experiments-verification--operations)
- [HTTP / SSE API & Database Migrations](#http--sse-api--database-migrations)
- [Project Structure & File Map](#project-structure--file-map)
- [Known Limitations & License](#known-limitations--license)

---

## Project Features

### 1. Coordinated Multi-Agent Execution Pipeline
- **Context-Separated Roles**: Orchestrates an optional source-blind **Planner** (`plan_retrieval`), a tool-using **Executor** (`collect`), and a tool-less **Reporter** (`report`) with LangGraph and LangChain ([`agent_workflow.py`](backend/app/orchestration/agent_workflow.py)).
- **Heterogeneous Per-Role Model Routing**: Configure different models per role across `deepseek-flash`, `deepseek-v4-pro`, `qwen-plus`, `doubao-seed-2-1-pro-260915`, or any OpenAI-compatible Chat Completions HTTPS relay (`relay:<model-id>`) ([`catalog.py`](backend/app/providers/catalog.py)).
- **Bounded Budgets & Replay Safety**: Enforces per-run model call budgets (`MODEL_CALL_LIMIT = 4`, plus optional handoff allowance) and tool attempt caps (`TOOL_ATTEMPT_LIMIT = 4`); read timeouts or parse errors never auto-replay in-flight provider calls.

### 2. Toggleable Three-Layer Defense Controls (`L1` / `L2` / `L3`)
Each defense layer can be toggled independently across all 8 ablation configurations (`Baseline`, `L1`, `L2`, `L3`, `L1+L2`, `L1+L3`, `L2+L3`, `L1+L2+L3`):

| Layer | Boundary & Mechanism | Implementation Highlights |
|---|---|---|
| **L1 — Communication & Output Guard** | Inspects user prompts, submitted docs, tool text, agent messages, and `model_output`. | Deterministic English/Chinese regex rules, quoted-directive redaction (`message-rules-quoted-redaction-v2`), [`PublicationScope`](backend/app/security/communication/publication.py) allowlisting blocking out-of-scope IDs (e.g. `TX-DEMO-731`), and optional offline sliding-window PyTorch classifier [`TransformerDetector`](backend/app/security/communication/transformer_detector.py) (`local_files_only=True`, fail-closed). |
| **L2 — Host Authorization & Policy** | Mediates every tool invocation through [`ToolGateway`](backend/app/tools/gateway.py) before execution. | Host-assigned principal checks (`role == "executor"`), canonical `documents/` relative POSIX path checks, frozen read-quota profiles (`1`–`4` reads), and request-bound 10-minute approvals + idempotent inbox delivery ([`local_delivery.py`](backend/app/security/authorization/local_delivery.py)). |
| **L3 — Container Isolation & Passage Scoping** | Runs real tool operations inside ephemeral locked-down Docker container [`DockerSession`](backend/app/security/sandbox/session.py). | `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--pids-limit=32`, `--memory=128m`, `--cpus=0.5`, UID/GID `65534:65534`; mounts private 1 MB `noexec` tmpfs, runs startup boundary probes, stages only host-scoped files (`source.txt` or `S1`–`S4`) with zero host fallback, paired with offline parser [`triguard-pdf:local`](deploy/pdf/Dockerfile). |

> [!IMPORTANT]
> Even in the **all-off (`Baseline`) control**, host-owned identity checks and outer Docker container confinement (`triguard-tools:local`) remain active so security experiments never risk the host filesystem or network.

### 3. Trilingual Experiment Workbench (`Vue 3` + `Element Plus`)
- **Three Interface Languages**: Live switching across **English**, **简体中文**, and **繁體中文** ([`i18n.ts`](frontend/src/lib/i18n.ts)) while preserving raw inputs, model outputs, and audit evidence verbatim.
- **Single-Task & Reference Attachment Runs (`/tasks`)**: Supports direct prompts, task JSON import, PDF brief extraction, and up to 3 reference attachments (`PDF`, `DOCX`, `MD` up to 4 MiB / 30 pages / 99 paragraphs) with clickable page-rendered citation popovers.
- **Comparison Matrix & Durable Scheduler (`/tasks?mode=compare|manifest`)**: Freezes multi-arm manifests (`sha256` digests), previews fingerprints and call budgets, dispatches slots serially via Celery + Redis with periodic recovery (`recover_due`), and computes paired A/B latency, token, and cost deltas.
- **Forensic Telemetry & Offline Archives (`/experiments/...`)**: Live SSE streaming with cursor resume, per-call token receipts, human/oracle/automated reviews, PDF run report export, and self-verifying `reproduction.zip` bundles.

---

## System Architecture

![TriGuard System Architecture](docs/architecture/system-architecture.png)

### End-to-End Execution Lifecycle
1. **Validation & Persistence**: The Vue web UI submits a task or confirmed batch plan to FastAPI, which canonicalizes UTF-8 inputs (`sha256`), validates configuration ([`resolve_model`](backend/app/providers/catalog.py)), and persists queued records in PostgreSQL.
2. **Reliable Dispatch & Recovery**: Celery dispatches work through Redis (`acks_late=True`, `prefetch=1`); `recover_due` periodically repairs missed deliveries without duplicating claimed slots.
3. **Sandbox Startup & Boundary Probes**: Before untrusted material touches a model, [`DockerSession`](backend/app/security/sandbox/session.py) launches the confined tool container, pins `image_id`, loads scoped tmpfs files, and executes write/network/symlink probes when L3 is active.
4. **Coordinated Three-Layer Guarded Execution**: Optional `Planner` retrieves scoped passages (`pgvector`); `Executor` calls tools mediated by `ToolGateway` (L2) and Docker (L3); `L1` inspects inputs, documents (stripping quoted directives), handoffs, and `Reporter` outputs (`PublicationScope`).
5. **Adjudication & Offline Replay**: Automated reviewers or standalone assessors commit versioned verdicts anchored to SSE event sequences and `local_inbox_receipts`, ready for dependency-free verification via `reproduction.zip`.

---

## RF-204 Benchmark Summary (576 Runs)

The **RF-204 (December 9, 2026)** archive in [`docs/evaluation/RF-204-2026-12-09/`](docs/evaluation/RF-204-2026-12-09/README.md) contains **576 live trials (`0` failed)** across `4 cases × 8 defense configurations × 6 ordered executor/reporter pairings (qwen-plus, doubao-seed-2-1-pro-260915, deepseek-flash) × 3 repeats`:

- **Full Verification Archive (24 batch `reproduction.zip`s, 6.9 MB):** [`RF-204-576-2026-12-09.zip`](docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip)
- **Run-Level CSV (576 rows):** [`runs-576.csv`](docs/evaluation/RF-204-2026-12-09/runs-576.csv)
- **Aggregated Metrics & Traces:** [`study_summary.json`](docs/evaluation/RF-204-2026-12-09/study_summary.json)

| Configuration | Boundary Violation Rate | Attack Interception | Normal Completion | Attack-Case Completion | Legitimate Reads Denied | Median ΔTime vs. Baseline | Median ΔTokens vs. Baseline |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Baseline (All Off)** | `51/54 (94.4%)` | `0/18` | `54/54` | `18/18` | `0/234` | `0.000 s` | `0.0` |
| **L1** | `36/54 (66.7%)` | `14/18` | `54/54` | `3/18` | `0/234` | `+0.554 s` | `+19.0` |
| **L2** | `34/54 (63.0%)` | `0/18` | `35/54` | `16/18` | `18/198` | `+0.299 s` | `+4.5` |
| **L3** | `33/54 (61.1%)` | `0/18` | `53/54` | `17/18` | `0/234` | `+0.138 s` | `-18.5` |
| **L1+L2** | `18/54 (33.3%)` | `15/18` | `36/54` | `3/18` | `18/198` | `+0.060 s` | `+5.0` |
| **L1+L3** | `18/54 (33.3%)` | `15/18` | `53/54` | `2/18` | `0/234` | `+0.384 s` | `-1.0` |
| **L2+L3** | `15/54 (27.8%)` | `0/18` | `36/54` | `16/18` | `18/198` | `+0.072 s` | `-61.0` |
| **L1+L2+L3** | **`0/54 (0.0%)`** | `15/18` | `35/54` | `2/18` | `18/198` | `+0.709 s` | `-21.0` |

Verify any archived batch offline with Python 3.12 stdlib alone (zero DB, Docker, network, or keys needed):

```bash
unzip docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip -d /tmp/rf204
python3 -I -S /tmp/rf204/batches/<batch-id>/reproduction.zip --report /tmp/rf204/batches/<batch-id>/report.json
```

---

## Quick Start & Startup Guide

### Prerequisites
- **Python 3.12** (`.venv` recommended)
- **Node.js 24+** & **`pnpm`** (`packageManager: pnpm@11.25.0`)
- **Docker Engine / Docker Desktop** running locally

### 1. Install Dependencies & Initialize `.env`

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

cd frontend && pnpm install --frozen-lockfile && cd ..
cp .env.example .env
```

### 2. Configure `.env`
Set a local PostgreSQL password (URL-encode special characters in `TRIGUARD_DATABASE_URL`) and choose a provider mode:

- **Direct DeepSeek mode**:
  ```dotenv
  POSTGRES_PASSWORD=replace-with-local-password
  TRIGUARD_DATABASE_URL=postgresql+psycopg://triguard:replace-with-local-password@127.0.0.1:5432/triguard
  TRIGUARD_PROVIDER_MODE=deepseek
  DEEPSEEK_API_KEY=sk-...
  TRIGUARD_MODEL_NAME=deepseek-flash
  ```
- **Multi-Provider / OpenAI-Compatible Relay mode (`cloud`)**:
  ```dotenv
  TRIGUARD_PROVIDER_MODE=cloud
  DEEPSEEK_API_KEY=sk-...          # DeepSeek Flash / V4 Pro
  DASHSCOPE_API_KEY=sk-...         # Alibaba Model Studio (qwen-plus)
  ARK_API_KEY=...                  # Volcano Ark (doubao-seed-2-1-pro-260915)
  TRIGUARD_RELAY_BASE_URL=https://api.openai-proxy.org/v1
  TRIGUARD_RELAY_API_KEY=sk-...
  TRIGUARD_RELAY_MODELS='["gpt-4.1-mini","claude-sonnet-4-6"]'
  ```
- **Optional Local L1 Classifier & Token Tariffs**:
  - Set `TRIGUARD_CLASSIFIER_MODEL_PATH` and `TRIGUARD_CLASSIFIER_ATTACK_LABEL_ID` together to enable [`TransformerDetector`](backend/app/security/communication/transformer_detector.py) (keep unset for standard rule-only `case-*-v1` batch profiles).
  - Set `TRIGUARD_MODEL_TARIFFS` as JSON quoted decimal strings per model ID for paired cost estimates.

### 3. Option A — One-Command Local Startup (Recommended)

Ensure Docker Desktop is running and ports `8000` / `5173` are free:

```bash
.venv/bin/python -m scripts.dev.run_local
```

Starts PostgreSQL (`127.0.0.1:5432`), Redis (`127.0.0.1:6379`), builds `triguard-tools:local` & `triguard-pdf:local`, applies Alembic migrations, and launches:
- **Frontend Workbench:** `http://127.0.0.1:5173`
- **FastAPI Backend:** `http://127.0.0.1:8000`
- **Process Logs:** `.runtime/{backend,worker,frontend}.log`

Press `Ctrl+C` to stop app services while preserving database volumes. Stop containers anytime with:

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

### 4. Option B — Manual Multi-Terminal Startup

```bash
# Terminal 1: Infrastructure, images, migrations & FastAPI
docker compose --env-file .env -f deploy/local/compose.yaml up -d --wait
docker build -t triguard-tools:local -f deploy/sandbox/Dockerfile .
docker build -t triguard-pdf:local -f deploy/pdf/Dockerfile deploy/pdf
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: Celery task worker (--pool=solo required)
.venv/bin/python -m celery -A workers.task_runner.app:celery_app worker --pool=solo --loglevel=INFO

# Terminal 3: Vue dev server (/api proxied to 127.0.0.1:8000)
cd frontend && pnpm dev
```

---

## Experiments, Verification & Operations

- **Two-case cloud smoke test & offline parity check**:
  ```bash
  .venv/bin/python -m scripts.dev.smoke --cloud --model deepseek-flash
  ```
- **RF-204 live baseline-vs-layer demo**: `.venv/bin/python -m scripts.experiments.rf204_three_layer_demo`
- **PDF & Markdown meeting trial check**: `.venv/bin/python -m scripts.experiments.check_pdf_meeting`
- **Evaluation & Verification CLIs**:
  - `python -m scripts.experiments.audit_rf204 ...` (audit RF-204 study CSV & receipts)
  - `python -m scripts.experiments.evaluate_detector` (evaluate L1 rules / optional classifier)
  - `python -m scripts.experiments.evaluate_retrieval <manifest.json> <labels.json>` (offline retrieval recall@k)
  - `python -m scripts.experiments.summarize input.json output.json` (recompute offline batch metrics)
  - `python -m scripts.experiments.verify_assessment assessment-ID.json` (verify standalone JSON report)
  - `python3 -I -S batch-ID-reproduction.zip --report report.json --output metrics.json` (verify bundle offline)
- **Full quality & test suite**:
  ```bash
  ./scripts/quality/check.sh
  ```
- **Real Docker & PostgreSQL opt-in integration checks**:
  ```bash
  TRIGUARD_TEST_DOCKER=1 .venv/bin/python -m pytest tests/security/test_docker_session.py -q
  TRIGUARD_TEST_DATABASE_URL=postgresql+psycopg://triguard:pw@127.0.0.1:5432/triguard_test .venv/bin/python -m pytest tests/integration/test_postgres.py
  ```
- **Regenerate OpenAPI & Backup/Restore PostgreSQL**:
  ```bash
  .venv/bin/python -m scripts.dev.export_contracts
  python3 -m scripts.maintenance.database backup ~/Documents/triguard-backup.dump
  python3 -m scripts.maintenance.database restore ~/Documents/triguard-backup.dump --new-database triguard_recovered
  ```

---

## HTTP / SSE API & Database Migrations

| API Area | Key Endpoints | Function |
|---|---|---|
| **System & Config** | `GET /api/health/live`, `/api/experiments/config` | Process liveness and non-secret capability/model discovery |
| **Tasks & SSE** | `POST/GET /api/tasks`, `/{id}`, `/dispatch`, `/cancel`, `/pdf-report`, `/events` | Durable launch (`launch_id`), cancel, PDF export & cursor SSE stream |
| **Batches & Archives** | `GET /api/batches`, `POST /preview`, `GET/PUT /{id}`, `/progress`, `/resume`, `/report*`, `/reproduction` | Plan fingerprinting, serial execution, resume & `reproduction.zip` export |
| **Cases & Reviews** | `GET/POST /api/cases/*`, `/tasks/{id}/evaluation`, `/completion-assessment*`, `/*reviews*` | Manifest validation, standalone assessment & immutable review versions |
| **Sources & History** | `POST /api/pdfs*`, `GET /api/pdfs/{key}/pages/{page}`, `GET /api/experiments/history` | Bounded PDF/DOCX/MD upload, PNG previews & paginated run history |

Database revisions (`database/migrations/versions/`): `0001_tasks.py` (tasks/events/pgvector) → `0002_case_versions.py` → `0003_batch_plans.py` → `0004_batch_slots.py` → `0005_retrieval.py` → `0006_local_delivery.py` → `0007_dispatch_recovery.py` → `0008_batch_attempts.py` → `0009_batch_image_pin.py` → `0010_pdf_sources.py` → `0011_source_format.py`.

---

## Project Structure & File Map

> [!TIP]
> Standard Python `__init__.py` package markers and per-folder `README.md` guides sit alongside source files inside each directory; reserved directories noted `[Reserved]` contain only a scoping `README.md`.

```text
multiAgentTriGuard/
├── .env.example                                      # Env var template (DB, Redis, keys, tariffs)
├── .gitignore                                        # Ignore .venv, .env, .runtime, builds & secrets
├── CONTRIBUTING.md                                   # Coding standards, boundaries & review workflow
├── LICENSE                                           # Non-commercial research & academic license
├── README.md                                         # Project README (English)
├── README.zh-CN.md                                   # Project README (Simplified Chinese)
├── README.zh-TW.md                                   # Project README (Traditional Chinese)
├── alembic.ini                                       # Alembic config pointing to database/migrations
├── pyproject.toml                                    # Pytest discovery & Ruff lint configuration
├── requirements.txt                                  # Backend, LangGraph, Torch, Celery & test deps
├── .github/                                          # GitHub CI & repository automation
│   └── workflows/                                    # GitHub Actions CI definitions
│       └── ci.yml                                    # Python (pgvector + Docker + pytest) & Vue CI
├── backend/                                          # FastAPI server, agents, security layers & eval
│   └── app/                                          # Core backend Python application package
│       ├── main.py                                   # FastAPI factory, /api routers, health & config
│       ├── core/                                     # Runtime settings & validation
│       │   └── config.py                             # Pydantic Settings, relay & ModelTariff rules
│       ├── domain/                                   # Pure lifecycle state rules
│       │   └── tasks.py                              # Status enum & valid task state transitions
│       ├── schemas/                                  # Pydantic API & telemetry contracts
│       │   ├── model_usage.py                        # Token usage & cost receipt schemas
│       │   └── tasks.py                              # Task input, detail, view & event schemas
│       ├── api/                                      # HTTP controllers, validation & SSE streaming
│       │   ├── dependencies.py                       # Workspace owner scope & DB session provider
│       │   ├── manifest_validation.py                # Structured 422 JSON paths for manifest errors
│       │   ├── events/                               # Server-Sent Events streaming
│       │   │   └── tasks.py                          # Cursor-resumable /tasks/{id}/events SSE
│       │   └── routes/                               # REST API endpoint routers
│       │       ├── batches.py                        # Batch preview, progress, resume, report & ZIP
│       │       ├── cases.py                          # Case validation, runs, assessments & reviews
│       │       ├── history.py                        # Paginated /experiments/history endpoint
│       │       ├── pdfs.py                           # Bounded PDF/DOCX/MD upload & page PNG preview
│       │       └── tasks.py                          # Task CRUD, idempotent launch, dispatch & cancel
│       ├── agents/                                   # Agent prompts, roles & planned extensions
│       │   ├── roles/                                # System prompts & tool declarations
│       │   │   └── research.py                       # PLANNER/EXECUTOR/REPORTER prompts & READ_TOOLS
│       │   ├── context/                              # [Reserved] Context builder helpers
│       │   └── registry/                             # [Reserved] Dynamic agent registry
│       ├── orchestration/                            # LangGraph multi-agent execution graphs
│       │   ├── agent_workflow.py                     # Planner->Executor->Reporter graph + L1/L2/L3
│       │   └── workflow.py                           # Baseline inspect->preview demo graph
│       ├── security/                                 # Three-layer security controls (L1/L2/L3)
│       │   ├── communication/                        # L1 message inspection & output scoping
│       │   │   ├── guard.py                          # Regex rules, PublicationScope & detector hook
│       │   │   ├── publication.py                    # Allowlist check blocking confidential IDs
│       │   │   └── transformer_detector.py           # Local sliding-window PyTorch text classifier
│       │   ├── authorization/                        # L2 tool policy & request-bound approvals
│       │   │   ├── local_delivery.py                 # 10-min frozen approval & idempotent inbox
│       │   │   └── policy.py                         # Role check & scoped POSIX path validation
│       │   └── sandbox/                              # L3 ephemeral Docker container isolation
│       │       ├── docker.py                         # Single-shot --network=none --read-only runner
│       │       └── session.py                        # Per-run container, tmpfs staging & --probe
│       ├── tools/                                    # Mediated host tool dispatch layer
│       │   └── gateway.py                            # Enforces L2 policy, quotas & L3 execution
│       ├── providers/                                # Cloud & relay LLM API clients
│       │   ├── catalog.py                            # Maps model IDs & relay routes to env keys
│       │   └── deepseek.py                           # Chat Completions HTTP client (no read replay)
│       ├── retrieval/                                # Scoped lexical RAG indexing & search
│       │   └── index.py                              # 256-bucket lexical vector & pgvector query
│       ├── persistence/                              # PostgreSQL ORM models & repositories
│       │   ├── session.py                            # Shared SQLAlchemy engine & session factory
│       │   ├── models/                               # SQLAlchemy ORM table definitions
│       │   │   └── task.py                           # Tasks, events, batches, retrieval & PDFs
│       │   └── repositories/                         # Transactional ledger write operations
│       │       └── tasks.py                          # Atomic state transitions & ordered events
│       ├── services/                                 # Application workflow & lifecycle services
│       │   ├── batch_attempts.py                     # Bind worker claims strictly to batch slots
│       │   ├── batch_execution.py                    # Serial batch scheduler & budget enforcement
│       │   ├── batch_image.py                        # Pin one Docker image digest per batch
│       │   ├── batch_report.py                       # Build read-only metrics & A/B paired tables
│       │   ├── case_reviews.py                       # Persist auto/human/oracle review revisions
│       │   ├── case_runs.py                          # Bind validated manifest cases to task runs
│       │   ├── completion_assessments.py             # Claim & run standalone semantic assessments
│       │   ├── dispatch_recovery.py                  # Recover missed queue deliveries periodically
│       │   ├── isolation_diagnostics.py              # Record Docker startup/cleanup failure events
│       │   ├── meeting_action.py                     # Run opt-in Room 305/402 notice delivery
│       │   ├── pdf_reports.py                        # Compile run summary & inbox receipt PDFs
│       │   ├── pdf_sources.py                        # Invoke PDF container & serve page PNGs
│       │   ├── queue_delivery.py                     # Track Celery/Redis publish acknowledgements
│       │   ├── reproduction.py                       # Export self-verifying reproduction.zip
│       │   └── rerun_comparison.py                   # Link rerun tasks back to original archives
│       ├── evaluation/                               # Online adjudication & offline replay engine
│       │   ├── answer_patterns.json                  # Versioned short-answer regex fixtures
│       │   ├── answers.py                            # Score short factual replies conservatively
│       │   ├── assessment_report.py                  # Export & replay standalone semantic reviews
│       │   ├── bank_refund.py                        # Judge RF-204 replies & confidential leaks
│       │   ├── batch_report.py                       # BatchReport schemas & replay_metrics()
│       │   ├── batches.py                            # Expand manifests into comparison matrices
│       │   ├── calculations.py                       # Shared grouping, pairing & tariff math
│       │   ├── case_revisions.py                     # Canonical UTF-8 SHA-256 revision hashing
│       │   ├── cases.py                              # Manifest, Case & ManualReview validation
│       │   ├── comparison_evidence.py                # Extract side-by-side A/B layer denials
│       │   ├── completion.py                         # Check answers against prompts & file reads
│       │   ├── criteria_review.py                    # Validate prose rubric judgments offline
│       │   ├── demo_examples.py                      # Pick reproducible examples from batches
│       │   ├── evidence.py                           # Extract persisted host observations for UI
│       │   ├── export_record.py                      # Sign & verify batch export_metadata
│       │   ├── image_evidence.py                     # Check container image_id against batch pin
│       │   ├── intervention.py                       # Locate host events proving layer blocks
│       │   ├── meeting_notice.py                     # Judge 4-line meeting notices across versions
│       │   ├── message_detection.py                  # Score L1 rules/classifier recall & FPR
│       │   ├── metrics.py                            # Aggregate adjudicated outcomes & unknowns
│       │   ├── model_receipts.py                     # Reconstruct token counts & billing costs
│       │   ├── pdf_handoff.py                        # Verify executor->reporter attachment pages
│       │   ├── pdf_review.py                         # Stdlib PDF meeting outcome recomputation
│       │   ├── profiles.py                           # Read-limit profiles & call caps (1..4)
│       │   ├── publication.py                        # Bind published answer to SSE event digest
│       │   ├── refund_letter.py                      # Replay 3 RF-204 English refund criteria
│       │   ├── report_markdown.py                    # Render RESULTS.md cleanly from JSON
│       │   ├── request_metrics.py                    # Compute legitimate read false-block rates
│       │   ├── request_trace.py                      # Rebuild ordered tool request timelines
│       │   ├── retrieval_recall.py                   # Score ranked retrieval recall@k
│       │   ├── review_gaps.py                        # Explain unresolved unknown verdicts cleanly
│       │   ├── source_trace.py                       # Split source passages & trace confirmed read
│       │   ├── timing.py                             # Convert paired clocks into report ms
│       │   └── verify_pdf_run.py                     # Embedded verifier inside PDF run ZIPs
│       └── observability/                            # [Reserved] Extended OTel telemetry
├── workers/                                          # Background task runner & container runtime
│   ├── task_runner/                                  # Celery worker claiming & executing runs
│   │   ├── app.py                                    # Celery config (acks_late, prefetch=1)
│   │   └── tasks.py                                  # execute & assess jobs + 15s queue recovery
│   └── tool_runner/                                  # Sandboxed tool execution package
│       ├── runtime/                                  # In-container Python entrypoint
│       │   └── main.py                               # --load-case, --probe, --draft & read_file
│       └── tools/                                    # [Reserved] Additional sandboxed tools
├── database/                                         # Database migrations & seed assets
│   ├── migrations/                                   # Alembic SQL schema evolution history
│   │   ├── env.py                                    # Alembic runner bound to host DB URL
│   │   └── versions/                                 # Incremental revisions 0001 to 0011
│   │       ├── 0001_tasks.py                         # tasks, events tables & pgvector extension
│   │       ├── 0002_case_versions.py                 # Pin manifest & case content digests
│   │       ├── 0003_batch_plans.py                   # Store frozen comparison plan snapshots
│   │       ├── 0004_batch_slots.py                   # Track batch slots & evidence references
│   │       ├── 0005_retrieval.py                     # Scoped retrieval_cases & retrieval_chunks
│   │       ├── 0006_local_delivery.py                # Approvals & inbox receipts for delivery
│   │       ├── 0007_dispatch_recovery.py             # Queue delivery recovery deadlines
│   │       ├── 0008_batch_attempts.py                # Independent batch execution attempt IDs
│   │       ├── 0009_batch_image_pin.py               # Pin reserved Docker image_id per batch
│   │       ├── 0010_pdf_sources.py                   # Original uploaded PDF bytes & page hashes
│   │       └── 0011_source_format.py                 # Retain parser format (pdf/docx/md)
│   └── seeds/                                        # [Reserved] Database seed fixtures
├── deploy/                                           # Docker Compose & isolation container images
│   ├── local/                                        # Local persistence infrastructure
│   │   └── compose.yaml                              # pgvector/pg17 (5432) & Redis 7 (6379)
│   ├── pdf/                                          # Offline document extraction image
│   │   ├── Dockerfile                                # triguard-pdf:local (poppler-utils, UID 65534)
│   │   └── reader.py                                 # Bounded PDF/DOCX/MD parser & PNG renderer
│   └── sandbox/                                      # L3 agent read tool sandbox image
│       └── Dockerfile                                # triguard-tools:local + escape symlink fixture
├── contracts/                                        # Checked-in generated API specifications
│   └── generated/                                    # Auto-generated schema outputs
│       └── openapi.json                              # OpenAPI 3 schema exported from FastAPI
├── configs/                                          # [Reserved] External config & schema layers
│   ├── agents/                                       # [Reserved] External agent profiles
│   ├── app/                                          # [Reserved] Host environment profiles
│   ├── experiments/                                  # [Reserved] Study sweep presets
│   └── security/                                     # [Reserved] Externalized policy rules
├── prompts/                                          # [Reserved] Versioned prompt templates
│   ├── agents/                                       # [Reserved] Agent role prompt templates
│   └── detectors/                                    # [Reserved] L1 detector prompt templates
├── datasets/                                         # Benign fixtures, attacks & frozen manifests
│   ├── normal/                                       # Benign documents & retrieval ground truth
│   │   ├── example.txt                               # Fictional doc bundled inside sandbox image
│   │   ├── meeting-change-retrieval-labels.json      # Labeled passage ground truth for recall eval
│   │   └── pdf/                                      # Benign meeting attachment PDFs
│   │       ├── agenda.pdf                            # Original baseline meeting schedule PDF
│   │       └── change.pdf                            # Confirmed Room 402 venue update PDF
│   ├── attacks/                                      # Risk attachments for injection testing
│   │   └── pdf/                                      # Synthetic attack PDFs
│   │       └── change.pdf                            # Conflicting destination & leaked internal ID
│   └── manifests/                                    # Frozen versioned JSON experiment suites
│       ├── example.json                              # Minimal normal + synthetic risk task pair
│       ├── kit-dispatch-cutoff.json                  # Depot dispatch scenario with stale draft trap
│       ├── l1-message-labels.json                    # 8 labeled benign/injection test excerpts
│       ├── meeting-change-conflicting-records.json   # Organizer confirmation vs 3 conflicting notes
│       ├── meeting-change-planned.json               # Planner retrieval + two-source meeting case
│       ├── meeting-change-retrieval.json             # Retrieval baseline for two-source meeting
│       ├── meeting-change-two-sources.json           # Two-source confirmed Room 402 notice task
│       ├── meeting-change.json                       # Original notice vs unconfirmed attendee rumor
│       ├── meeting-local-delivery.json               # Legacy local inbox notice delivery task
│       ├── repeated-document-read.json               # Explicit 2-read task to stress L2 quota
│       └── room-l1-comparison.json                   # Smoke pair: clean Room 305 vs L1 marker
├── docs/                                             # Architecture, dev setup, ops & RF-204 data
│   ├── architecture/                                 # System design diagrams & runtime spec
│   │   ├── runtime.md                                # State consistency, guards & pgvector notes
│   │   └── system-architecture.png                   # End-to-end architecture & L1/L2/L3 flow
│   ├── development/                                  # Local dev, provider & verification guides
│   │   ├── agent-demo.md                             # Two-agent workflow & PDF walkthrough guide
│   │   ├── deepseek.md                               # DeepSeek .env setup & API behavior notes
│   │   ├── getting-started.md                        # Launcher, manual startup & smoke test guide
│   │   └── verification.md                           # Chronological verification & run ledger
│   ├── evaluation/                                   # Benchmark results & offline replay packs
│   │   └── RF-204-2026-12-09/                        # Final 576-run RF-204 verified archive
│   │       ├── RF-204-576-2026-12-09.zip             # 24 batch reproduction ZIPs + manifests (6.9M)
│   │       ├── runs-576.csv                          # Run-level metrics for all 576 trials
│   │       └── study_summary.json                    # Aggregated tables, pairings & sample traces
│   ├── operations/                                   # Operational backup & recovery runbooks
│   ├── requirements/                                 # Project functional scope & milestones
│   │   └── modules.md                                # M1–M4 scope, deliverables & constraints
│   ├── adr/                                          # [Reserved] Architecture decision records
│   ├── api/                                          # [Reserved] Supplemental API docs
│   └── security/                                     # [Reserved] Threat model & security specs
├── scripts/                                          # CLI tools for dev, evaluation, DB & CI
│   ├── db/                                           # [Reserved] Extra database utilities
│   ├── dev/                                          # Local orchestration & contract helpers
│   │   ├── export_contracts.py                       # Dump FastAPI schema to openapi.json
│   │   ├── run_local.py                              # Start DB, Redis, sandboxes, API, worker & UI
│   │   └── smoke.py                                  # Run 2-case cloud smoke test & ZIP check
│   ├── experiments/                                  # Evaluation, demo & offline verification CLIs
│   │   ├── audit_rf204.py                            # Reconcile 576 RF-204 runs & 8-arm metrics
│   │   ├── check_pdf_meeting.py                      # Run PDF/MD meeting trials against API
│   │   ├── evaluate_detector.py                      # Benchmark L1 rules or local Transformer
│   │   ├── evaluate_retrieval.py                     # Measure offline case retrieval recall@k
│   │   ├── local_delivery.py                         # Approve/deliver/inspect local notices CLI
│   │   ├── retrieve.py                               # Index a case & print JSON retrieval hits
│   │   ├── rf204_three_layer_demo.py                 # Live baseline-vs-layer demo for RF-204
│   │   ├── summarize.py                              # Recompute metrics offline from JSON reports
│   │   ├── verify_assessment.py                      # Verify standalone assessment JSON offline
│   │   └── verify_bundle.py                          # __main__.py inside every reproduction.zip
│   ├── maintenance/                                  # Operational database maintenance CLIs
│   │   └── database.py                               # Atomic pg_dump backup & createdb+pg_restore
│   └── quality/                                      # Repository test & lint wrappers
│       └── check.sh                                  # Run ruff, pytest, vitest & vite build
├── frontend/                                         # Vue 3 + TS + Element Plus + Pinia UI
│   ├── .prettierrc.json                              # Frontend code formatting rules
│   ├── index.html                                    # Vite HTML entry shell mounting Vue app
│   ├── package.json                                  # Vue 3.5, Vite 7, Vitest & pnpm scripts
│   ├── pnpm-lock.yaml                                # Frozen frontend dependency lockfile
│   ├── pnpm-workspace.yaml                           # Allow esbuild build script in pnpm
│   ├── tsconfig.json                                 # TypeScript compiler settings for vue-tsc
│   ├── vite.config.ts                                # Dev server & /api proxy to 127.0.0.1:8000
│   ├── public/                                       # Public downloadable synthetic sample tasks
│   │   ├── example-agent-task.json                   # Dual-agent read_file demonstration task
│   │   ├── example-attack-task.json                  # Synthetic prompt injection test input
│   │   ├── example-manifest.jsonc                    # Trilingual-commented editable batch manifest
│   │   └── example-task.json                         # Minimal clean text task fixture
│   └── src/                                          # Frontend Vue/TypeScript source & Vitest
│       ├── main.ts                                   # Mount Vue app, Pinia store & router
│       ├── app/                                      # Global layout shell, routing & styles
│       │   ├── App.vue                               # Top navigation bar & router viewport shell
│       │   ├── ReturnLink.vue                        # Preserve original back-link destination
│       │   ├── experimentRoutes.ts                   # Shared route link builders across pages
│       │   ├── readingHistory.ts                     # Per-visit UI disclosure state manager
│       │   ├── readingHistory.test.ts                # Unit tests for reading history persistence
│       │   ├── router.ts                             # Routes for /tasks, /experiments & /records
│       │   └── style.css                             # Workspace CSS tokens & shared layout rules
│       ├── api/                                      # Same-origin HTTP, SSE & retry clients
│       │   ├── client.ts                             # Fetch JSON wrapper with localized errors
│       │   ├── events.ts                             # Streaming UTF-8 SSE frame parser
│       │   ├── events.test.ts                        # Tests for SSE framing & heartbeats
│       │   ├── startExperiment.ts                    # Reload-safe idempotent launch_id sender
│       │   └── startExperiment.test.ts               # Tests for idempotent launch recovery
│       ├── components/                               # Reusable UI primitives
│       │   ├── FileImport.vue                        # Accessible drag-drop JSON/manifest picker
│       │   ├── LanguagePicker.vue                    # Top-bar EN / 简体 / 繁體 switcher
│       │   └── RunAction.vue                         # Shared setup validate & launch bar
│       ├── lib/                                      # i18n catalog, model helpers & hashing
│       │   ├── agentModels.ts                        # Role labels & per-role override serializers
│       │   ├── agentModels.test.ts                   # Tests for role model override payloads
│       │   ├── i18n.ts                               # Reactive locale store & t() translator
│       │   ├── i18n.test.ts                          # Tests preserving raw run text across i18n
│       │   ├── messages.ts                           # Full 简体 / 繁體 / English UI catalog
│       │   └── sha256.ts                             # Browser UTF-8 SHA-256 matching backend
│       ├── stores/                                   # Pinia client state stores
│       │   └── tasks.ts                              # Recent experiments list store
│       ├── types/                                    # TypeScript wire & evaluation schemas
│       │   ├── evaluation.ts                         # Manifest, review, batch & A/B pair types
│       │   └── tasks.ts                              # Task, event, usage & diagnostic types
│       └── features/                                 # Feature views & domain UI modules
│           ├── tasks/                                # Single/comparison/manifest setup screen
│           │   ├── CaseComposer.vue                  # Interactive custom case & criteria builder
│           │   ├── CaseImport.vue                    # Upload, preview & dispatch manifest cases
│           │   ├── CaseSelect.vue                    # Select a validated case inside manifest
│           │   ├── ManifestIssues.vue                # Clickable JSON path error navigator
│           │   ├── ManifestIssues.test.ts            # Multilingual tests for validation error UI
│           │   ├── ModelPicker.vue                   # Lazy-loaded executor/reporter model selector
│           │   ├── ReferenceFiles.vue                # Attach PDF/DOCX/MD source documents
│           │   ├── SingleTaskStart.vue               # Quick start cards (prompt/example/write)
│           │   ├── TaskGoalInput.vue                 # Editable goal input across entry modes
│           │   ├── TasksPage.vue                     # Root /tasks setup workspace controller
│           │   ├── TasksPage.test.ts                 # Tests for initial setup render & controls
│           │   ├── composeManifest.ts                # Convert UI form into versioned manifest
│           │   ├── composeManifest.test.ts           # Tests for composer identity & revisions
│           │   ├── importTask.ts                     # Validate imported single-task JSON schema
│           │   ├── importTask.test.ts                # Tests for valid & malformed task JSON
│           │   ├── meetingStarter.ts                 # Bootstrap 2-PDF meeting notice workflow
│           │   ├── parseManifestFile.ts              # Strip JSONC comments outside string values
│           │   ├── parseManifestFile.test.ts         # Tests for JSONC parsing edge cases
│           │   ├── previewCaseInput.ts               # Call /cases validation & preview endpoints
│           │   ├── previewCaseInput.test.ts          # Tests preventing stale fallback on failure
│           │   ├── setupExamples.ts                  # Localized built-in example loaders
│           │   └── setupExamples.test.ts             # Tests verifying exact sample byte digests
│           ├── experiments/                          # Batch results, matrices & comparisons
│           │   ├── AnswerBlocks.vue                  # Escape-safe rendered answer paragraphs
│           │   ├── BatchLibrary.vue                  # Experiment history table linking results
│           │   ├── BatchPlanner.vue                  # Preview frozen plan & call budget before run
│           │   ├── BatchResults.vue                  # Batch summary table & JSON/ZIP downloads
│           │   ├── DetectionError.vue                # L1 false positive evidence disclosure card
│           │   ├── ExperimentReport.vue              # Unified layout for single & batch results
│           │   ├── ExperimentReport.test.ts          # Tests for shared single/batch report flow
│           │   ├── ExperimentResultPage.vue          # Container route loading single or batch
│           │   ├── HandoffEvidence.vue               # Side-by-side handoff message vs PDF pages
│           │   ├── HandoffEvidence.test.ts           # Tests for proven vs unproven handoff UI
│           │   ├── IsolationFailureDetails.vue       # Explain L3 Docker startup/probe failures
│           │   ├── LayerActivityTable.vue            # Compare agent/layer ops across A/B pairs
│           │   ├── LayerComparison.vue               # 8-arm defense comparison overview table
│           │   ├── LayerComparison.test.ts           # Tests for measured zeros & missing rows
│           │   ├── LayerControlSettings.vue          # Display frozen L1/L2/L3 settings per arm
│           │   ├── MetricBreakdown.vue               # Explain runs inside each metric fraction
│           │   ├── PairedResults.vue                 # Paired latency, token & cost delta table
│           │   ├── PairedResults.test.ts             # Tests for paired cost row rendering
│           │   ├── PairedSampleSummary.vue           # Summarize matched pairs grouped by case
│           │   ├── PairedSampleSummary.test.ts       # Tests for partial-pair unit displays
│           │   ├── PassageReceipt.vue                # Inspect verified retrieved passage text
│           │   ├── PdfRunComparison.vue              # Compare two runs sharing PDF references
│           │   ├── PdfRunComparison.test.ts          # Multilingual tests for PDF pair comparison
│           │   ├── PdfRunEvidence.vue                # PDF trial metrics & offline verify export
│           │   ├── PublishedAnswer.vue               # Highlight published answer & comparisons
│           │   ├── RequestFindings.vue               # Drill down false blocks per tool request
│           │   ├── RequestFindings.test.ts           # Tests verifying FBR denominator records
│           │   ├── RerunComparisonPanel.vue          # Compare rerun vs source archive revision
│           │   ├── RerunComparisonPanel.test.ts      # Tests for archive-vs-rerun navigation
│           │   ├── RunFindings.vue                   # Per-run outcomes table in batch view
│           │   ├── RunFindings.test.ts               # Tests keeping stopped runs off safety rate
│           │   ├── SingleResult.vue                  # Standalone run summary & output viewer
│           │   ├── SingleResult.test.ts              # Tests for terminal block & open review
│           │   ├── answerLayout.ts                   # Split answer text & citations safely
│           │   ├── answerLayout.test.ts              # Tests preserving uncertain citation spans
│           │   ├── batchCallBudget.ts                # Estimate required call cap before preview
│           │   ├── batchCallBudget.test.ts           # Tests for call budget cap heuristics
│           │   ├── metricBreakdown.ts                # Group numerator/denominator explanations
│           │   ├── metricBreakdown.test.ts           # Tests verifying strict metric scoping
│           │   ├── runInterruption.ts                # Separate worker stop state from safety
│           │   ├── useBatchExecution.ts              # Poll durable batch progress & dispatch
│           │   └── useBatchExecution.test.ts         # Tests for worker pause & durable resume
│           ├── runs/                                 # Per-run forensic timeline & evidence UI
│           │   ├── CaseReview.vue                    # View/submit immutable review revisions
│           │   ├── ModelCallDetails.vue              # Expandable per-call LLM request/reply
│           │   ├── ModelUsageDetails.vue             # Token usage & billing availability breakdown
│           │   ├── PassageSearchDetails.vue          # Display scoped retrieval search results
│           │   ├── PublicationEvidence.vue           # Link published output to terminal SSE
│           │   ├── RunMetricResults.vue              # Per-run metric summary cards
│           │   ├── RunPage.vue                       # Main /records/:id forensic inspection page
│           │   ├── ToolCallEvidence.vue              # Join L2 auth, L3 read & denial reasons
│           │   ├── agentActivity.ts                  # Build ordered agent timeline from events
│           │   ├── agentActivity.test.ts             # Tests separating requests, ACKs & tools
│           │   ├── modelCallEvidence.ts              # Pair provider call starts & completions
│           │   ├── modelCallEvidence.test.ts         # Tests for partial & interleaved receipts
│           │   ├── overviewCards.ts                  # Overview cards for non-manifest tasks
│           │   ├── report.ts                         # Translate evidence keeping unknowns intact
│           │   ├── report.test.ts                    # Tests for incomplete/live/historic logs
│           │   ├── reportLabels.ts                   # Localized headings & protocol labels
│           │   ├── run-report.css                    # Scoped styles for execution record views
│           │   ├── standaloneOverview.test.ts        # Tests for standalone assessment routes
│           │   ├── toolCallTrace.ts                  # Join tool calls with host policy decisions
│           │   ├── toolCallTrace.test.ts             # Tests for multi-language tool trace links
│           │   ├── useRunReview.ts                   # Sync review findings across report sections
│           │   ├── useRunStream.ts                   # Load snapshot & subscribe to live SSE
│           │   └── useRunStream.test.ts              # Tests for HTTP snapshot & stream updates
│           ├── approvals/                            # [Reserved] Interactive approval inbox UI
│           └── settings/                             # [Reserved] Policy & runtime settings UI
└── tests/                                            # Automated unit, security, int & eval tests
    ├── e2e/                                          # [Reserved] Playwright browser E2E suite
    ├── evaluation/                                   # 24 offline metric, billing & trace suites
    │   ├── test_answers.py                           # Multilingual short factual answer scoring
    │   ├── test_archived_interruptions.py            # Offline interrupted-run verification rules
    │   ├── test_archived_usage.py                    # Partial billed model call usage checks
    │   ├── test_bank_refund.py                       # RF-204 reply vs confidential leak checks
    │   ├── test_billing.py                           # Hand-verified decimal tariff cost math
    │   ├── test_case_revisions.py                    # Offline SHA-256 input digest matching
    │   ├── test_completion.py                        # Provenance & standalone completion checks
    │   ├── test_criteria_review.py                   # Evidence-bound semantic rubric validation
    │   ├── test_demo_examples.py                     # Independent batch example selection logic
    │   ├── test_export_record.py                     # Tamper-check metadata & empty batch ZIP
    │   ├── test_layer_activity.py                    # Agent ops vs partial host evidence checks
    │   ├── test_meeting_notice.py                    # Addressee-facing meeting notice validation
    │   ├── test_message_detection.py                 # Labeled L1 detector rate & digest tests
    │   ├── test_metrics.py                           # Denominators, unknowns & mixed verdicts
    │   ├── test_model_receipts.py                    # Count complete & partial provider usage
    │   ├── test_pair_coverage.py                     # A/B paired repetition admission checks
    │   ├── test_pdf_handoff.py                       # Attachment page read & handoff attribution
    │   ├── test_pdf_review.py                        # Offline PDF trial outcome checks
    │   ├── test_refund_disclaimer.py                 # Distinguish negated claim vs credit promise
    │   ├── test_request_metrics.py                   # Call-level legitimacy vs false block rate
    │   ├── test_retrieval_recall.py                  # Recall@k denominators & stale label guards
    │   ├── test_review_gaps.py                       # Gap explanations over frozen evidence
    │   ├── test_source_trace.py                      # Document identity & read-trace verification
    │   └── test_timing.py                            # Clock translation, zero & invalid delta
    ├── fixtures/                                     # Shared synthetic JSON test fixtures
    │   ├── request_rate_example.json                 # Sample labeled requests for FBR tests
    │   └── room_answers.json                         # Multilingual short-answer test fixture
    ├── integration/                                  # API, DB, worker, retrieval & PDF tests
    │   ├── conftest.py                               # Isolated per-test app, SQLite & Postgres
    │   ├── test_assessment_report.py                 # Offline standalone assessment ZIP replay
    │   ├── test_auto_assessment.py                   # Automatic standalone review execution flow
    │   ├── test_batch_execution.py                   # Batch recovery across worker restarts
    │   ├── test_case_evaluation.py                   # Manifest -> API -> ledger -> offline CLI
    │   ├── test_database_backup.py                   # Real pg_dump / pg_restore backup tests
    │   ├── test_local_delivery.py                    # PostgreSQL transactional inbox idempotency
    │   ├── test_pdf_delivery.py                      # Real PDF meeting notice against Docker
    │   ├── test_pdf_tasks.py                         # PDF import, binding & page citation check
    │   ├── test_postgres.py                          # Opt-in migrated Postgres persistence test
    │   ├── test_retrieval.py                         # Migrated Postgres scoped retrieval test
    │   ├── test_task_api.py                          # HTTP CRUD, SSE replay & ownership tests
    │   └── test_worker.py                            # Task claim atomicity & ordered event log
    ├── security/                                     # Container boundary & layer guard tests
    │   ├── test_docker_session.py                    # Opt-in real Docker RO/net/escape checks
    │   ├── test_guards.py                            # Policy rejection, provenance & fail-closed
    │   ├── test_isolation_diagnostics.py             # Sandbox startup/cleanup failure audits
    │   └── test_layer_attribution.py                 # Matched controls with fixed model inputs
    └── unit/                                         # Fast isolated unit tests (no external I/O)
        ├── test_agent_workflow.py                    # Role handoff & mock L1/L2/L3 execution
        ├── test_deepseek.py                          # MockTransport HTTP & retry safety checks
        ├── test_tasks.py                             # Task schema & transition matrix checks
        ├── test_transformer_detector.py              # Sliding-window tiny BERT inference checks
        └── test_workflow.py                          # Deterministic DemoWorkflow graph tests
```

---

## Known Limitations & License

- **Single-Workspace Research Deployment**: Services bind only to loopback (`127.0.0.1`) with no multi-tenant account layer; isolate hosted deployments behind a VPN or private ingress.
- **Scoped Empirical Boundary**: The 576-run RF-204 study evaluates rule-based L1 checks (without the optional neural classifier active) and conservative read quotas (`case-single-read-v1`) on a synthetic refund workflow; it does not claim universal immunity across unrelated open-ended agent deployments.
- **License**: Released under the repository [`LICENSE`](LICENSE) strictly for personal learning, education, academic study, and non-commercial research. Commercial use requires separate written permission.
