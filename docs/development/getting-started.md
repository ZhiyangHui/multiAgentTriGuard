# Start the local application

Start Docker Desktop, then run the following command from the repository root.

```bash
.venv/bin/python -m scripts.dev.run_local
```

The launcher reads the existing .env, starts PostgreSQL and Redis, applies migrations, and starts the API,
task worker and frontend. Open http://127.0.0.1:5173, import synthetic input and start the run.
DeepSeek mode makes real model requests and may incur charges.

For a demo with no model calls, use:

```bash
.venv/bin/python -m scripts.dev.run_local --demo
```

The demo returns a source preview. Run one mode at a time.
Press Ctrl+C to stop the frontend, backend and worker. PostgreSQL and Redis retain their data and keep running.
Logs are under the ignored .runtime/ directory. The launcher checks ports 8000 and 5173 before startup.
Stop the infrastructure services while retaining their volumes with:

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

## Check the full workflow

Keep the launcher running and use another terminal at the repository root.

```bash
# Use with --demo. No model requests are sent.
.venv/bin/python -m scripts.dev.smoke
# Use with DeepSeek mode. This check makes actual cloud calls.
.venv/bin/python -m scripts.dev.smoke --cloud
```

The smoke check retains two synthetic tasks and checks success, blocking and SSE events.
If an image download times out, check Docker Desktop networking and proxy settings, then retry startup.

## Manual startup

# M1 local development

Use Python 3.12, a Node.js release supported by Vite 7, pnpm and a running Docker Engine.
Run the following from the project root. Bind development services to the local machine.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Set the database password and matching connection string in .env.
Select TRIGUARD_PROVIDER_MODE=demo for a deterministic workflow. The default disabled mode does not run model tasks.
Percent-encode special characters in the password portion of the database URL.

```bash
docker compose --env-file .env -f deploy/local/compose.yaml up -d
python -m alembic upgrade head
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Activate the environment in another terminal and start the worker:

```bash
python -m celery -A workers.task_runner.app:celery_app worker --pool=solo --loglevel=INFO
```

Start the frontend in a separate terminal:

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Import a task and start it. Normal material produces a labeled demo preview.
The baseline rule blocks the synthetic instruction-override example. This is a functional check.

To build the isolated tool image separately from the demo:

```bash
docker build -f deploy/sandbox/Dockerfile -t triguard-tools:local .
```

## Checks

```bash
python -m pytest
python -m ruff check backend workers tests database
cd frontend
pnpm test
pnpm build
```

Classifier tests build a tiny random BERT model locally to exercise PyTorch and Transformers without downloading weights.
Model effectiveness requires separate evaluation. Resolve and lock production dependencies for the target CPU or CUDA environment.

## Known limitations

The shared workspace has no accounts or per-user isolation. The old TRIGUARD_API_TOKEN is unused.
Local services bind to loopback. Restrict hosted access through a private network, VPN or controlled ingress.
SSE retries three times. Reopen the run to reconnect after the retries are exhausted.
See docs/requirements/modules.md for recovery, approvals, retrieval, training and evaluation milestones.
