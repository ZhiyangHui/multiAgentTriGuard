#!/usr/bin/env bash
# Run backend checks and the frontend test/build pipeline from a consistent working directory.
set -euo pipefail
cd "$(dirname "$0")/../.."

python -m ruff check backend workers tests database
python -m pytest

(cd frontend && pnpm test && pnpm build)
