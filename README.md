# multiAgentTriGuard

**A Three-Layer Coordinated Security Architecture for Multi-Agent Systems** is an IEMS5910 research project. It studies how untrusted information affects agent decisions and uses host observations to distinguish requested actions, explicit blocks and actual violations.

## Latest experiment archive (RF-204, 576 runs)

- **Full verification archive (24 batch `reproduction.zip` bundles, 6.9 MB):** [`docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip`](docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip)
- **Run-level CSV table (576 trials, 0 failed):** [`docs/evaluation/RF-204-2026-12-09/runs-576.csv`](docs/evaluation/RF-204-2026-12-09/runs-576.csv)
- **Aggregated metrics and sample traces:** [`docs/evaluation/RF-204-2026-12-09/study_summary.json`](docs/evaluation/RF-204-2026-12-09/study_summary.json)
- **Archive guide and offline replay instructions:** [`docs/evaluation/RF-204-2026-12-09/README.md`](docs/evaluation/RF-204-2026-12-09/README.md)

## Run an experiment

Start PostgreSQL, Redis, the task worker, API and Vue workspace with `.venv/bin/python -m scripts.dev.run_local`. Experiments use the configured cloud model. On the setup page, import a case manifest, choose a case and run it. On the result page, compare the original material with the published answer, review the evidence and export the selected revision for offline evaluation.

- [Local setup and commands](docs/development/getting-started.md)
- [Agent execution and isolation](docs/development/agent-demo.md)
- [Runtime architecture](docs/architecture/runtime.md)
- [Module milestones](docs/requirements/modules.md)
- [Verification log](docs/development/verification.md)
- [Back up or restore the workspace](docs/operations/README.md)

## Directory index

- [`frontend/`](frontend/README.md) — Frontend application.
  - [`frontend/src/`](frontend/src/README.md) — Frontend source.
    - [`frontend/src/app/`](frontend/src/app/README.md) — Application shell.
    - [`frontend/src/features/`](frontend/src/features/README.md) — Feature modules.
      - [`frontend/src/features/tasks/`](frontend/src/features/tasks/README.md) — Task setup.
      - [`frontend/src/features/runs/`](frontend/src/features/runs/README.md) — Run reports.
      - [`frontend/src/features/approvals/`](frontend/src/features/approvals/README.md) — Approval views.
      - [`frontend/src/features/experiments/`](frontend/src/features/experiments/README.md) — Experiment views.
      - [`frontend/src/features/settings/`](frontend/src/features/settings/README.md) — Settings views.
    - [`frontend/src/components/`](frontend/src/components/README.md) — Shared components.
    - [`frontend/src/api/`](frontend/src/api/README.md) — API and event clients.
    - [`frontend/src/stores/`](frontend/src/stores/README.md) — Shared client state.
    - [`frontend/src/lib/`](frontend/src/lib/README.md) — Frontend utilities.
    - [`frontend/src/types/`](frontend/src/types/README.md) — Frontend types.
  - [`frontend/public/`](frontend/public/README.md) — Public assets.
- [`backend/`](backend/README.md) — Backend application.
  - [`backend/app/`](backend/app/README.md) — Backend modules.
    - [`backend/app/api/`](backend/app/api/README.md) — API.
      - [`backend/app/api/routes/`](backend/app/api/routes/README.md) — HTTP routes.
      - [`backend/app/api/events/`](backend/app/api/events/README.md) — Run events.
    - [`backend/app/services/`](backend/app/services/README.md) — Application services.
    - [`backend/app/domain/`](backend/app/domain/README.md) — Domain rules.
    - [`backend/app/schemas/`](backend/app/schemas/README.md) — Data contracts.
    - [`backend/app/agents/`](backend/app/agents/README.md) — Agents.
      - [`backend/app/agents/roles/`](backend/app/agents/roles/README.md) — Agent roles.
      - [`backend/app/agents/context/`](backend/app/agents/context/README.md) — Agent context.
      - [`backend/app/agents/registry/`](backend/app/agents/registry/README.md) — Agent registry.
    - [`backend/app/orchestration/`](backend/app/orchestration/README.md) — Workflow orchestration.
    - [`backend/app/security/`](backend/app/security/README.md) — Three-layer controls.
      - [`backend/app/security/communication/`](backend/app/security/communication/README.md) — Communication checks (L1).
      - [`backend/app/security/authorization/`](backend/app/security/authorization/README.md) — Tool authorization (L2).
      - [`backend/app/security/sandbox/`](backend/app/security/sandbox/README.md) — Execution isolation (L3).
    - [`backend/app/tools/`](backend/app/tools/README.md) — Tool gateway.
    - [`backend/app/retrieval/`](backend/app/retrieval/README.md) — Document retrieval.
    - [`backend/app/providers/`](backend/app/providers/README.md) — Provider adapters.
    - [`backend/app/persistence/`](backend/app/persistence/README.md) — Persistence.
      - [`backend/app/persistence/models/`](backend/app/persistence/models/README.md) — Database models.
      - [`backend/app/persistence/repositories/`](backend/app/persistence/repositories/README.md) — Repositories.
    - [`backend/app/observability/`](backend/app/observability/README.md) — Observability.
    - [`backend/app/core/`](backend/app/core/README.md) — Application core.
- [`workers/`](workers/README.md) — Worker processes.
  - [`workers/task_runner/`](workers/task_runner/README.md) — Task worker.
  - [`workers/tool_runner/`](workers/tool_runner/README.md) — Tool runner.
    - [`workers/tool_runner/tools/`](workers/tool_runner/tools/README.md) — Tool implementations.
    - [`workers/tool_runner/runtime/`](workers/tool_runner/runtime/README.md) — Tool runtime.
- [`database/`](database/README.md) — Database assets.
  - [`database/migrations/`](database/migrations/README.md) — Schema migrations.
  - [`database/seeds/`](database/seeds/README.md) — Seed data.
- [`contracts/`](contracts/README.md) — Shared contracts.
  - [`contracts/generated/`](contracts/generated/README.md) — Generated contracts.
- [`configs/`](configs/README.md) — Configuration.
  - [`configs/app/`](configs/app/README.md) — Application configuration.
  - [`configs/agents/`](configs/agents/README.md) — Agent configuration.
  - [`configs/security/`](configs/security/README.md) — Security configuration.
  - [`configs/experiments/`](configs/experiments/README.md) — Experiment configuration.
- [`prompts/`](prompts/README.md) — Versioned prompts.
  - [`prompts/agents/`](prompts/agents/README.md) — Agent templates.
  - [`prompts/detectors/`](prompts/detectors/README.md) — Detector templates.
- [`datasets/`](datasets/README.md) — Research datasets.
  - [`datasets/normal/`](datasets/normal/README.md) — Normal tasks.
  - [`datasets/attacks/`](datasets/attacks/README.md) — Risk samples.
  - [`datasets/manifests/`](datasets/manifests/README.md) — Dataset manifests.
- [`scripts/`](scripts/README.md) — Development scripts.
  - [`scripts/dev/`](scripts/dev/README.md) — Development scripts and launcher.
  - [`scripts/db/`](scripts/db/README.md) — Database scripts.
  - [`scripts/quality/`](scripts/quality/README.md) — Quality checks.
  - [`scripts/experiments/`](scripts/experiments/README.md) — Experiment scripts.
  - [`scripts/maintenance/`](scripts/maintenance/README.md) — Maintenance scripts.
- [`tests/`](tests/README.md) — Tests.
  - [`tests/unit/`](tests/unit/README.md) — Unit tests.
  - [`tests/integration/`](tests/integration/README.md) — Integration tests.
  - [`tests/security/`](tests/security/README.md) — Security tests.
  - [`tests/e2e/`](tests/e2e/README.md) — End-to-end tests.
  - [`tests/evaluation/`](tests/evaluation/README.md) — Evaluation tests.
  - [`tests/fixtures/`](tests/fixtures/README.md) — Test fixtures.
- [`docs/`](docs/README.md) — Project documentation.
  - [`docs/requirements/`](docs/requirements/README.md) — Requirements.
  - [`docs/architecture/`](docs/architecture/README.md) — System architecture.
  - [`docs/adr/`](docs/adr/README.md) — Architecture decisions.
  - [`docs/api/`](docs/api/README.md) — API documentation.
  - [`docs/security/`](docs/security/README.md) — Security documentation.
  - [`docs/evaluation/`](docs/evaluation/README.md) — Evaluation documentation.
  - [`docs/development/`](docs/development/README.md) — Development guide.
  - [`docs/operations/`](docs/operations/README.md) — Operations guide.
- [`deploy/`](deploy/README.md) — Deployment.
  - [`deploy/local/`](deploy/local/README.md) — Local environment.
  - [`deploy/sandbox/`](deploy/sandbox/README.md) — Isolated tool image.
- [`.github/`](.github/README.md) — GitHub configuration.
  - [`.github/workflows/`](.github/workflows/README.md) — Continuous integration.

## How the modules work together

1. The browser submits a task. The API validates the input and workspace scope, then creates the run.
2. The task worker claims queued work and invokes backend orchestration. The host assigns agent identities and budgets.
3. L1 checks untrusted documents, messages, tool results and output. Evidence retains its source through handoff.
4. Tool requests pass through the gateway and L2 authorization. L3 confines the actual operation.
5. PostgreSQL stores tasks, events, version bindings and review history. The evaluator calculates rates from independently reviewed findings.
6. Development and evaluation scripts call existing application code. Long-running processes live under workers/.

## Development

Discuss new dependencies and update the owning README when implementation or validation changes. Generate shared API contracts from backend schemas. Extend models, agents, tools and detectors through explicit interfaces. Each new tool needs an authorization policy and tests. Unknown identities, operations or unavailable isolation fail closed.

Use authorized or synthetic data in tests. Keep credentials, database files, backups and generated experiment artifacts outside Git. Verify isolation against the real runtime. Directory structure alone does not enforce a boundary.

See [contributing](CONTRIBUTING.md) and the [environment template](.env.example).

## License

The [project license](LICENSE) governs use of this repository. Third-party dependencies and materials retain their respective terms.
