#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m ruff check backend workers tests database
python -m pytest
(cd frontend && pnpm test && pnpm build)
