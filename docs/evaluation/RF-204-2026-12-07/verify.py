"""Verify the distributed files and replay every saved result using only Python."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
    digest, filename = line.split("  ", 1)
    if hashlib.sha256((root / filename).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Checksum mismatch: {filename}")

with tempfile.TemporaryDirectory() as temp:
    for group, batches, runs in [("batches", 18, 432), ("regression", 8, 8)]:
        reports = sorted((root / group).glob("*/report.json"))
        ids = set()
        for report in reports:
            metrics_file = Path(temp) / (report.parent.name + ".json")
            cmd = [sys.executable, "-I", "-S", str(report.with_name("reproduction.zip")),
                   "--report", str(report), "--output", str(metrics_file)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode:
                raise SystemExit(f"Replay failed: {report.parent.name}\n{result.stderr}")
            saved = json.loads(report.read_bytes())
            if json.loads(metrics_file.read_bytes()) != saved["metrics"]:
                raise SystemExit(f"Metrics differ: {report.parent.name}")
            ids.update(row["task_id"] for row in saved["metrics"]["layer_comparison"])
        if len(reports) != batches or len(ids) != runs:
            raise SystemExit(f"Incomplete dataset: {group}")
        print(f"{group}: verified {len(reports)} reports, {len(ids)} unique runs.")
