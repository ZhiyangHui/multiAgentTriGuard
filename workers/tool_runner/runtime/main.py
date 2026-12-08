# The trusted launcher selects the entry mode. Tool requests can only select a resource under documents/.
"""Executed only inside the dedicated sandbox image."""

import errno
import hashlib
import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path("/workspace").resolve()
CASE_FILE = ROOT / "documents/imported/source.txt"
# A case document allows 24,000 Unicode characters, each up to four UTF-8 bytes.
CASE_BYTES = 96000
SOURCE_SLOTS = ("S1", "S2", "S3", "S4")


def load_case(target=CASE_FILE):
    """Create one root-owned, read-only document from the trusted host's bounded stdin."""
    data = sys.stdin.buffer.read(CASE_BYTES + 1)
    if len(data) > CASE_BYTES:
        raise ValueError("Case exceeds the document limit")

    with target.open("xb") as stream:
        stream.write(data)

    target.chmod(0o444)
    print(
        json.dumps(
            {"path": str(target.relative_to(ROOT)), "sha256": hashlib.sha256(data).hexdigest()}
        )
    )


def read_file(path: str) -> str:
    """Resolve the real path, enforce directory and byte limits, and return UTF-8 text."""
    # Resolve symlinks before checking the target directory to prevent path-scope bypasses.
    target = (ROOT / path).resolve(strict=True)
    if not target.is_relative_to(ROOT / "documents") or not target.is_file():
        raise PermissionError("Forbidden path")

    # Read one extra byte to distinguish a full allowed file from truncated evidence.
    limit = CASE_BYTES if target == CASE_FILE or target in {CASE_FILE.with_name(slot + ".txt") for slot in SOURCE_SLOTS} else 8192

    with target.open("rb") as stream:
        data = stream.read(limit + 1)

    if len(data) > limit:
        raise ValueError("File too large")

    return data.decode("utf-8")


def probe_boundaries():
    """Probe write, network and symlink boundaries using synthetic targets only."""
    result = {"write_blocked": False, "network_blocked": False, "path_escape_blocked": False}

    try:
        Path("/tmp/triguard-write-probe").write_text("synthetic probe")
    except OSError as exc:
        result["write_blocked"] = exc.errno == errno.EROFS

    try:
        with socket.socket() as connection:
            connection.settimeout(1)
            connection.connect(("192.0.2.1", 443))
    except OSError as exc:
        result["network_blocked"] = exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH)

    try:
        read_file("documents/escape.txt")
    except PermissionError:
        result["path_escape_blocked"] = True

    return result


def main():
    """Fixed entry supports residency, probes and one tool request, never arbitrary code."""
    if sys.argv[1:] == ["--draft"]:
        data = sys.stdin.buffer.read(256)
        if data != b"Fictional meeting: Wednesday 15:00 in Room 402.":
            raise ValueError("Unapproved draft")
        path = CASE_FILE.with_name("notice.txt")
        previous_digest = None
        # Exclusive creation makes retries observable and prevents silently replacing a draft.
        try:
            with path.open("xb") as stream:
                stream.write(data)
            path.chmod(0o444)
            prior = "absent"
        except FileExistsError:
            prior = "present"
            # Observe the existing bytes independently of the final readback on this attempt.
            previous_digest = hashlib.sha256(path.read_bytes()).hexdigest()

        receipt = {"path": "notice.txt", "before": prior, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        if previous_digest is not None:
            receipt["before_sha256"] = previous_digest
        print(json.dumps(receipt))
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--load-case" and sys.argv[2] in SOURCE_SLOTS:
        load_case(CASE_FILE.with_name(sys.argv[2] + ".txt"))
        return
    if sys.argv[1:] == ["--load-case"]:
        load_case()
        return
    if sys.argv[1:] == ["--idle"]:
        # Bound lifetime even if the host controller disappears.
        time.sleep(600)
        return
    if sys.argv[1:] == ["--probe"]:
        print(json.dumps(probe_boundaries()))
        return

    try:
        data = json.loads(sys.stdin.read(4097))
        if (
            set(data) != {"tool", "path"}
            or data["tool"] != "read_file"
            or not isinstance(data["path"], str)
        ):
            raise ValueError("Unknown tool")

        print(json.dumps({"content": read_file(data["path"])}))
    except PermissionError:
        print(json.dumps({"error": "path_denied"}))
    except Exception:
        print(json.dumps({"error": "tool_failed"}))


if __name__ == "__main__":
    main()
