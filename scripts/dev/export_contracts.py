# Generate the checked-in OpenAPI contract from the same FastAPI app that serves task requests.
"""Run from the repository root: python -m scripts.dev.export_contracts."""

import json
from pathlib import Path

from backend.app.main import app

if __name__ == "__main__":
    target = Path(__file__).resolve().parents[2] / "contracts/generated/openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n")
