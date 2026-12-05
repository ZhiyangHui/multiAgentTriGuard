# Start the local application

Start Docker Desktop, then run the following command from the repository root.

```bash
.venv/bin/python -m scripts.dev.run_local
```

The launcher reads the existing .env, starts PostgreSQL and Redis, applies migrations, and starts the API,
task worker and frontend. Open http://127.0.0.1:5173, import synthetic input and start the run.
DeepSeek mode makes real model requests and may incur charges.

Press Ctrl+C to stop the frontend, backend and worker. PostgreSQL and Redis retain their data and keep running.
Logs are under the ignored .runtime/ directory. The launcher checks ports 8000 and 5173 before startup.
Stop the infrastructure services while retaining their volumes with:

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

## Check the full workflow

Keep the launcher running. From the repository root, choose a configured model and run:

```bash
.venv/bin/python -m scripts.dev.smoke --cloud --model deepseek-flash
```

The check starts a two-case batch with all three layers enabled and a shared limit
of four model calls. The worker processes the synthetic blocked case first, then the
normal room-number case. The normal answer must pass its saved acceptance rule and
be backed by an authorized read of the imported file. The blocked case must withhold
publication before the first model or tool call.

The command prints the batch ID and a new evidence directory under `.runtime/`.
Open the batch in **Experiment history**. The JSON export and reproduction ZIP
are pinned to the same revision shown by the results API. Both offline replays
must reproduce its metrics, including the denominators and exclusions. To check
the two downloads together using a compatible checkout, run:

```bash
.venv/bin/python -I -S scripts/experiments/verify_bundle.py /path/to/reproduction.zip --report /path/to/report.json
```

For the live smoke check, use `--port` for a separate local API and `--output` for a new evidence directory.
The command does not reset databases or start infrastructure. If interrupted after
launch, inspect the printed batch ID before deciding whether to start a new batch.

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
For direct DeepSeek access, set TRIGUARD_PROVIDER_MODE=deepseek and provide DEEPSEEK_API_KEY.
For one relay key shared across multiple models, set TRIGUARD_PROVIDER_MODE=cloud and fill
in the relay block from .env.example. [Relay configuration](../../backend/app/providers/README.md#one-key-for-several-models-through-a-relay)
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

Import a task and start it. The selected model produces the answer.
The baseline rule blocks the synthetic instruction-override example. This is a functional check.

To build the isolated tool image separately:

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
